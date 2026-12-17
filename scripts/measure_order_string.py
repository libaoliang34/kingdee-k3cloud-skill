#!/usr/bin/env python3
"""Measure the row-level sort key (`order_string`) for every object.

Why this exists
---------------
Sorting by the header primary key alone is not enough. `OrderString` becomes the SQL
`ORDER BY`, and `StartRow` becomes `OFFSET` — so if the sort key is not unique **per
returned row**, paging can repeat a row and skip another, silently.

A query can return one row per **entry line** (that is what `field_keys` referencing
entry fields does). Then the header key repeats across those rows and the ordering is
ambiguous. The fix is a second, row-level key.

The difficulty
--------------
There is **no single column name** that works everywhere, and the working name depends
on which entries the query actually joins:

| `field_keys` used | `FID ASC` | `+ FENTRYID` | `+ FDETAILID` | `+ FROWID` |
|---|---|---|---|---|
| header only | OK | 无效 | 无效 | 无效 |
| header + entry | OK | OK | 无效 | OK |
| header + entry + entry_F | OK | **不明确** | 无效 | OK |
| header + tax entry | OK | **不明确** | OK | OK |

`FENTRYID` becomes `列名 'FENTRYID' 不明确` as soon as two entries are joined, because
every entry table has that column. `FROWID` is a per-row GUID and survives the joins,
but it does not exist on base data / voucher tables. So the only honest answer is to
measure per object, and to try the candidates in the order that keeps the widest
coverage: `FROWID` first (survives joins), then `FENTRYID`, then `FDETAILID`.

Output
------
`kingdee-k3cloud/references/objects/measured_order_string.json` maps Chinese object
name → full `order_string` value, e.g. `"FID ASC, FROWID ASC"`.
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
OUT = OBJECTS / "measured_order_string.json"

# 行级排序列，按「能扛住多张单据体 join」的能力排序。
# `FROWID` 是每行唯一 GUID，即使 join 多张明细表也不重名；`FENTRYID` 一旦 join
# 到第二张明细表就变「不明确」；`FDETAILID` 只在个别单据的税务/序列号明细上存在。
ROW_KEYS = ("FROWID", "FENTRYID", "FDETAILID")

# 实体会被跳过：多语言 / 联查表不是业务单据体。
INTERNAL_SUFFIX = re.compile(r"_(L|LK|O|P)$")

# 系统记账字段：不承载业务语义，不适合当探测用的「典型字段」。
BOILERPLATE = re.compile(
    r"^(FCreator|FModifier|FApprover|FCanceller|FForbid|FDocumentStatus|"
    r"FDOCUMENTSTATUS|FISDRAFT|FISDELETE|FISVALID|FPrintCount|FVersion|"
    r"FLocaleId|FObjectTypeId|FMasterId|FBizType|FRowId|FRowKey)",
    re.I,
)

# 一次查询里同时引用「头 + 单据体 + 单据体的 _F 子表」——这是最难的组合，
# 也是实际取明细时最常见的（数量 + 单价 + 金额）。能在这里活下来的次级键，
# 在更简单的组合里也一定可用。
HARD_HEAD = "FBillNo"
HARD_ENTRY = ("FMaterialId.FNumber", "FTaxPrice")


def load_builder():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "build_object_dictionary", ROOT / "scripts/build_object_dictionary.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def entry_probe_fields(rec: dict) -> list[str]:
    """从单据体实体里挑真实存在的字段，用于撑开 join。

    不能硬编码 `FMaterialId` / `FTaxPrice` —— 大量对象没有物料字段（信用档案、
    资产卡片、CRM）。取每个实体里第一个非记账字段即可，目的只是**让 SQL 真的
    join 到那张表**。
    """
    picked: list[str] = []
    for ent in rec["entities"][1:]:
        if INTERNAL_SUFFIX.search(ent["table"]):
            continue
        for fld in ent["fields"]:
            key = fld["key"]
            if BOILERPLATE.match(key) or key in ("FID", "FENTRYID", "FDetailID"):
                continue
            picked.append(key)
            break
        if len(picked) >= 2:
            break
    return picked


def build_order(head: str, row: str | None) -> str:
    return f"{head} ASC, {row} ASC" if row else f"{head} ASC"


def measure_one(session, rec: dict, head_key: str) -> tuple[str, str, str]:
    """Return `(name, order_string, note)` for one object."""
    name = rec["name"]
    form_id = rec["form_id"]

    fields = [HARD_HEAD]
    if rec["entities"][1:]:
        # 优先用「真实业务字段」撑 join；找不到就退回通用的物料/单价。
        fields += entry_probe_fields(rec)

    def works(order: str) -> bool:
        try:
            data = session.call(
                "query_bill_json",
                {
                    "form_id": form_id,
                    "field_keys": ",".join(fields),
                    "order_string": order,
                    "top_count": 1,
                },
            )
        except Exception:  # noqa: BLE001 - 网络抖动按「不可用」处理，不阻断批量
            return False
        return not data.get("Result", {}).get("ResponseStatus", {}).get("Errors")

    if not works(build_order(head_key, None)):
        # 主键本身不行（视图/无主键对象），交给 measured_order_string 的历史值兜底。
        return name, "", "head key unusable"

    for row_key in ROW_KEYS:
        if works(build_order(head_key, row_key)):
            return name, build_order(head_key, row_key), row_key

    # 没有可用的行级键：保留头主键，并标出来，让文档能提示「翻页需人工核对」。
    return name, build_order(head_key, None), "no row key"


def main(argv: list[str] | None = None) -> int:
    import argparse

    from mcp_probe import Session  # type: ignore[import-not-found]

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--only",
        type=Path,
        help="只测这个 JSON 里的中文名列表（一个数组）。用于补测上次中断的部分。",
    )
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)

    builder = load_builder()
    recs = builder.collect_records(sorted(RESOURCES.glob("*.html")))
    if not recs:
        print(f"no export under {RESOURCES}", file=sys.stderr)
        return 1

    if args.only:
        wanted = set(json.loads(args.only.read_text(encoding="utf-8")))
        recs = [r for r in recs if r["name"] in wanted]
        print(f"--only: narrowed to {len(recs)} object(s)", file=sys.stderr)

    # 只对「实测查得到」且有单据体的对象测排序键 —— 查不到的单说排序没意义。
    targets = []
    for rec in recs:
        if builder.VERIFIED_QUERYABLE.get(rec["name"]) == "false":
            continue
        head = rec.get("pk") or (rec["entities"][0].get("pk") if rec["entities"] else "")
        if not head:
            continue
        targets.append((rec, head))

    print(f"measuring order_string for {len(targets)} objects", file=sys.stderr)

    def run(item):
        rec, head = item
        try:
            return measure_one(Session(), rec, head)
        except Exception as exc:  # noqa: BLE001
            return rec["name"], "", f"error: {exc}"[:60]

    measured: dict[str, str] = {}
    stats = {"row": 0, "head_only": 0, "failed": 0}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        for name, order, note in pool.map(run, targets):
            if order:
                measured[name] = order
                stats["row" if "," in order else "head_only"] += 1
            else:
                stats["failed"] += 1

    # **实测失败不等于没有排序键。** token 过期、网络抖动、服务端限流都会让整批
    # 返回失败；如果直接覆盖，就会把上一次测好的结果全抹掉（本轮真的踩到过：
    # 一次 token 过期让 664 个对象「失败」）。所以失败的对象**保留上一次的值**，
    # 并统计有多少条是沿用的。
    previous: dict[str, str] = {}
    if OUT.exists():
        try:
            previous = json.loads(OUT.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            previous = {}
    carried = 0
    for rec, _head in targets:
        name = rec["name"]
        if name not in measured and name in previous:
            measured[name] = previous[name]
            carried += 1

    # 覆盖率过低基本只可能是认证/网络问题，宁可报错退出也不写坏数据。
    coverage = len(measured) / len(targets) if targets else 0
    if coverage < 0.5:
        print(
            f"refusing to write: only {len(measured)}/{len(targets)} objects "
            f"({coverage:.0%}) — likely an auth or connectivity problem, not a "
            f"property of the account. Existing file left untouched.",
            file=sys.stderr,
        )
        return 2

    OUT.write_text(
        json.dumps(dict(sorted(measured.items())), ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
    )
    print(
        f"head+row: {stats['row']} · head only: {stats['head_only']} · "
        f"failed: {stats['failed']} (carried over: {carried}) -> "
        f"{OUT.relative_to(ROOT)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
