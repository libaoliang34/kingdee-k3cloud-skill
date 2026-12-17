#!/usr/bin/env python3
"""Probe the live account and record each object's real `form_id`.

`build_object_dictionary.py` can only guess `form_id` from the physical table name,
and that guess is **unreliable by construction**: the two are independent BOS metadata
facts. `T_SAL_ORDER` → `SAL_SaleOrder`, `T_PUR_RECEIVE` → `PUR_ReceiveBill`,
`T_STK_STKTRANSFERIN` → `STK_TransferDirect`. No rule derives those.

This script closes the gap: it takes the objects the dictionary knows about, asks the
live server `query_metadata` for each candidate, and writes whatever actually answers
to `kingdee-k3cloud/references/objects/verified_form_ids.json`. The dictionary then
prefers that file over its own guess.

Run it after every metadata export refresh::

    # MCP server must be up and reachable (see kingdee-k3cloud-mcp/.env)
    python3 scripts/probe_form_ids.py
    python3 scripts/build_object_dictionary.py resources/*.html

How a candidate is accepted
---------------------------
A candidate is only recorded when `query_metadata` returns success **and** the object's
Chinese name in the response equals the name we asked about. That single condition
rejects the common false positive where a nearby object answers (asking for
`采购合同变更单` and getting `采购合同` back). Objects with no such match are left out
of the file and keep the table-derived guess.

Refresh cost is roughly one HTTP round-trip per candidate, ~2 per object.
"""

from __future__ import annotations

import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "resources"
OBJECTS = ROOT / "kingdee-k3cloud/references/objects"
OUT = OBJECTS / "verified_form_ids.json"
QUERYABLE = OBJECTS / "verified_queryable.json"
ORDER_OUT = OBJECTS / "measured_order_string.json"

GENERIC_ORM = {"BillHead", "BillEntry", "BaseData", "BillHeadBase"}

# 中文名 → 英文别名。表名和 ORM 名都不携带这层信息（`T_PUR_POORDER` 的 ORM 是
# `POOrder`，真实 form_id 却是 `PUR_PurchaseOrder`），纯靠规则会漏。命中不了不影响
# 正确性 —— 只是该对象保留表名推导值，由现场 `query_metadata` 兜底。
ALIASES = {
    "采购订单": ["PurchaseOrder", "POOrder"],
    "销售订单": ["SaleOrder"],
    "采购申请单": ["Requisition"],
    "收料通知单": ["ReceiveBill"],
    "采购入库单": ["InStock"],
    "销售出库单": ["OutStock"],
    "发货通知单": ["DeliveryNotice"],
    "销售退货单": ["ReturnStock"],
    "直接调拨单": ["TransferDirect"],
}


def load_builder():
    """Import the dictionary builder as a module (it is a sibling script)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "build_object_dictionary", ROOT / "scripts/build_object_dictionary.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def candidate_ids(rec: dict) -> list[str]:
    """Table-derived guess, plus `<prefix>_<ORM entity>` and alias variants."""
    out = [rec["form_id"]]

    def add(value: str) -> None:
        value = value.strip()
        if value and value not in out:
            out.append(value)

    add(rec.get("form_id_derived", ""))
    table = rec["table"]
    prefix = ""
    if table.startswith(("T_", "V_")):
        prefix = table[1:].lstrip("_").split("_")[0]
        for ent in rec["entities"][:1]:
            orm = (ent.get("orm") or "").strip()
            if orm and orm not in GENERIC_ORM:
                add(f"{prefix}_{orm}")
    # BOS 元数据里基础资料的 form_id 常与 ORM 名一字不差（`BD_Supplier` / `Supplier`）。
    for ent in rec["entities"][:1]:
        orm = (ent.get("orm") or "").strip()
        if orm and orm not in GENERIC_ORM and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", orm):
            add(orm)
    for alias in ALIASES.get(rec["name"], []):
        if prefix:
            add(f"{prefix}_{alias}")
        add(alias)
    return out


def main() -> int:
    try:
        import mcp_probe  # noqa: F401  (documented dependency, imported lazily)
    except ImportError:
        pass

    builder = load_builder()
    recs = builder.collect_records(sorted(RESOURCES.glob("*.html")))
    if not recs:
        print(f"no export found under {RESOURCES}", file=sys.stderr)
        return 1

    per_object = {r["name"]: candidate_ids(r) for r in recs}
    every = sorted({c for cs in per_object.values() for c in cs})
    print(f"probing {len(every)} candidates for {len(recs)} objects", file=sys.stderr)

    from mcp_probe import probe_many  # type: ignore[import-not-found]

    answers = probe_many(every, workers=8)

    verified: dict[str, str] = {}
    ambiguous: list[str] = []
    claimed: dict[str, str] = {}
    for name, cands in per_object.items():
        hits = [c for c in cands if answers.get(c, {}).get("ok")]
        named = [c for c in hits if answers[c]["name"] == name]
        # 只有「中文名回读一致」才认；否则宁可不记，让字典保留表名推的候选。
        if not named:
            continue
        real = answers[named[0]]["id"]
        if len({answers[c]["id"] for c in named}) > 1:
            ambiguous.append(f"{name}: {sorted({answers[c]['id'] for c in named})}")
            continue
        if real in claimed and claimed[real] != name:
            ambiguous.append(f"{name} / {claimed[real]} 都指向 {real}")
            continue
        claimed[real] = name
        # **全量记录**，不只记与推导值不同的那些。只记差异会让下一次运行时「推导值
        # 已等于实测值」的对象从文件里消失，覆盖表越跑越小。
        verified[name] = real

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps(dict(sorted(verified.items())), ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(
        f"verified {len(verified)} override(s) -> {OUT.relative_to(ROOT)}", file=sys.stderr
    )

    # 「这个对象到底能不能查」—— 与 ID 是两件事。元数据导出里有表结构、`form_id`
    # 也推对了，但线上可能因为插件没部署而查不到。只记录实测结论，不猜。
    queryable: dict[str, str] = {}
    for name, cands in per_object.items():
        tried = [c for c in cands if c in answers]
        if not tried:
            continue
        queryable[name] = "true" if any(answers[c]["ok"] for c in tried) else "false"
    QUERYABLE.write_text(
        json.dumps(dict(sorted(queryable.items())), ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    n_bad = sum(1 for v in queryable.values() if v == "false")
    print(
        f"queryable: {len(queryable) - n_bad} yes / {n_bad} no -> "
        f"{QUERYABLE.relative_to(ROOT)}",
        file=sys.stderr,
    )
    if ambiguous:
        print(f"{len(ambiguous)} ambiguous, skipped:", file=sys.stderr)
        for line in ambiguous[:20]:
            print(f"  {line}", file=sys.stderr)
    _measure_order(builder, recs, answers)
    return 0


ORDER_COLUMNS = ("FID", "FEntryID", "FBillNo", "FNumber", "FCreateDate", "FDate")


def _measure_order(builder, recs: list[dict], answers: dict[str, dict]) -> None:
    """给「元数据没声明主键、但线上查得到」的对象实测一个排序列。

    视图（`V_*`）在导出里没有「主外键」段，所以生成器给不出 `order_string`。但物理
    表往往仍有 `FID` / `FNumber`。逐个试，第一个不报错的就记下来 —— 不排序的翻页
    会静默错位，比没有排序键更危险。
    """
    from mcp_probe import Session  # type: ignore[import-not-found]

    measured: dict[str, str] = {}
    for rec in recs:
        fid = rec["form_id"]
        if answers.get(fid, {}).get("ok") is False:
            continue  # 查不到就不必谈排序
        if rec.get("pk"):
            continue  # 元数据已给出主键，不需要实测
        for col in ORDER_COLUMNS:
            try:
                data = Session().call(
                    "query_bill_json",
                    {
                        "form_id": fid,
                        "field_keys": col,
                        "order_string": f"{col} ASC",
                        "top_count": 2,
                    },
                )
            except Exception:  # noqa: BLE001 - 网络抖动，继续试下一列
                continue
            if not data.get("Result", {}).get("ResponseStatus", {}).get("Errors"):
                measured[rec["name"]] = f"{col} ASC"
                break
    ORDER_OUT.write_text(
        json.dumps(dict(sorted(measured.items())), ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(
        f"measured {len(measured)} extra sort key(s) -> {ORDER_OUT.relative_to(ROOT)}",
        file=sys.stderr,
    )


if __name__ == "__main__":
    raise SystemExit(main())
