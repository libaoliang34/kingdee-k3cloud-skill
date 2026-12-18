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

# 探测用的表头字段候选。**不能写死 `FBillNo`** —— 基础资料（客户、供应商、物料）
# 没有单据编号，硬用它会让整批对象报「标识为FBillNo的字段不存在」而被误判成失败。
HEAD_FIELD_CANDIDATES = ("FBillNo", "FNumber", "FName", "FCode")

# 元数据声明的主键**可能不是物理列**（已知 `BD_OPERATORGROUP` 声明
# `FOPERATORGROUPID`，实际没有；`ERX_HOMEPAGECONFIG` 声明 `FID` 但服务端内部
# 报 `列名 'FFORMID' 无效`）。声明的主键排不上时，按这个顺序试替代列。
FALLBACK_HEAD_KEYS = ("FID", "FENTRYID", "FBILLID", "FMASTERID")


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

    # 从该对象实际有的表头字段里挑一个（`FBillNo` / `FNumber` / `FName` …）。
    head_keys = {f["key"] for f in rec["entities"][0]["fields"]} if rec["entities"] else set()
    anchor = next((k for k in HEAD_FIELD_CANDIDATES if k in head_keys), "")
    if not anchor:
        # 表头里没有编号/名称这类通用键（活动、自定义函数、部分配置表都是这样）。
        # 退而取表头里第一个非记账字段 —— 目的只是「让查询返回行」，取哪个都行。
        # **不能退回主键**：`FID` 不在字段清单里，当 `field_keys` 会报「字段不存在」。
        anchor = next(
            (f["key"] for f in rec["entities"][0]["fields"] if not BOILERPLATE.match(f["key"])),
            "",
        )
    if not anchor:
        # 表头实体里连一个非记账字段都没有（`SEC_USER` 的别名只有 `FMemo`）。
        # 这时用**主键本身当 `field_keys`** —— 主键通常不是可投影字段，但个别
        # 对象（`FUSERID`）行得通；不行就让后面的探测自然失败。
        anchor = head_key
    fields = [anchor]
    if rec["entities"][1:]:
        fields += entry_probe_fields(rec)

    def errors_of(field_keys: str, order: str) -> str:
        """返回错误消息原文；空串表示成功。原文比 bool 有用 —— 要区分
        「字段不存在」和「列名不明确」，两者需要的对策相反。"""
        try:
            data = session.call(
                "query_bill_json",
                {
                    "form_id": form_id,
                    "field_keys": field_keys,
                    "order_string": order,
                    "top_count": 1,
                },
            )
        except Exception:  # noqa: BLE001 - 网络抖动按「不可用」处理
            return "network"
        errs = data.get("Result", {}).get("ResponseStatus", {}).get("Errors") or []
        if not errs:
            return ""
        first = errs[0]
        return first.get("Message", "") if isinstance(first, dict) else str(first)

    def works(field_keys: str, order: str) -> bool:
        return errors_of(field_keys, order) == ""

    # 探测用的 `field_keys` 本身可能含该单没有的键 —— 那样无论如何都失败，会把这个
    # 对象误判成「没有行级键」。
    #
    # 更关键的是**能查的字段仍可能互相冲突**：`FBillNo` 单独用时 `FENTRYID` 无效；
    # 加上一个单据体字段后可用；再加一个来自**另一张明细表**的字段就变「不明确」。
    # 所以不能把所有可用字段都塞进去，要**按实体逐个试、取最小可行组合**。
    usable: list[str] = []
    first_err = ""
    for fk in fields:
        err = errors_of(fk, build_order(head_key, None))
        if not err:
            usable.append(fk)
        elif not first_err:
            first_err = err
    if not usable:
        # 区分「模块未购买」与真正的测量失败：前者本账套用不了这张单，
        # 后者才需要补测。
        if "未购买" in first_err:
            return name, "", "unlicensed"
        return name, "", "no usable probe field"

    # 从「只有表头字段」开始，每次只加一个字段，一旦能测出行级键就停 ——
    # 最小组合能测出来，说明这个行级键在该 join 下唯一，用它才有意义。
    best: tuple[str, str] | None = None
    combo: list[str] = []
    for fk in usable:
        candidate = ",".join(combo + [fk])
        if not works(candidate, build_order(head_key, None)):
            continue
        combo.append(fk)
        for row_key in ROW_KEYS:
            order = build_order(head_key, row_key)
            if works(candidate, order):
                best = (candidate, order)
                break
        if best:
            break

    if best:
        # 记录**在哪组 field_keys 下测出来的**。这是必须一起传下去的信息：
        # `FENTRYID` 只在查询 join 到单据体时存在；只取表头字段时它会报
        # `列名 'FENTRYID' 无效`。丢了这层前提，键就会被误用。
        return name, best[1], f"measured|{best[0]}"

    # 声明的主键可能是错的（元数据 PK ≠ 物理列）。换成 FID / FENTRYID 再试一轮 ——
    # 但**替代主键本身也必须验证**，否则会写出 `FENTRYID ASC, FENTRYID ASC` 这种
    # 重复键（服务端接受，但排序等于只有一个键）。
    anchor_field = ",".join(combo) or head_key
    for alt in FALLBACK_HEAD_KEYS:
        if alt == head_key:
            continue
        if errors_of(anchor_field, build_order(alt, None)):
            continue
        for row_key in ROW_KEYS:
            if row_key.lower() == alt.lower():
                continue  # 同名列当二级键没有意义
            order = build_order(alt, row_key)
            if not errors_of(anchor_field, order):
                # 同样带上 probe_field_keys —— 没有它，这条键无法被复验，
                # 也说不清「要不要带单据体字段」。
                return name, order, f"measured|{anchor_field}"
        return name, build_order(alt, None), f"alt head {alt} (head only)"

    head_err = errors_of(",".join(combo), build_order(head_key, None))
    if "未购买" in head_err:
        return name, "", "unlicensed"
    if head_err:
        return name, "", "head key unusable"
    return name, build_order(head_key, None), "no row key"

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

    all_recs = recs  # 别名继承需要全量（同 form_id 的其他中文名）
    if args.only:
        wanted = set(json.loads(args.only.read_text(encoding="utf-8")))
        recs = [r for r in recs if r["name"] in wanted]
        print(f"--only: narrowed to {len(recs)} object(s)", file=sys.stderr)

    # 只对「实测查得到」且有单据体的对象测排序键 —— 查不到的单说排序没意义。
    targets = []
    no_head: list[str] = []
    for rec in recs:
        if builder.VERIFIED_QUERYABLE.get(rec["name"]) == "false":
            continue
        # **用实测验证过的 `form_id`**，不用表名推导值。推导值的大小写经常不对
        # （`AR_MATCK` vs 实际的 `AR_Matck`），会让整批探测报「业务对象不存在」，
        # 被误判成「这单没有行级键」。
        rec["form_id"] = builder.VERIFIED_FORM_ID.get(rec["name"], rec["form_id"])
        head = rec.get("pk") or (rec["entities"][0].get("pk") if rec["entities"] else "")
        if not head:
            # 无主键对象（视图/联表）：本来就给不出 `order_string`，不是测量失败。
            # 单独记进 `no_head_key` 统计，别算进 failed 里污染覆盖率。
            no_head.append(rec["name"])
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
    probe_opts: dict[str, str] = {}
    # 「模块未购买」是第三种状态：`form_id` 存在、`query_metadata` 也成功，但**任何
    # 数据查询都失败**（`名称为"日程管理"的模块/子系统未购买`）。这类不是「没测出
    # 行级键」，而是本账套根本用不了这张单 —— 单独统计，别混进 failed 里当成待补测。
    unlicensed: list[str] = []
    stats = {"row": 0, "head_only": 0, "failed": 0}
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        results = list(pool.map(run, targets))
    for name, order, note in results:
        if order:
            measured[name] = order
            if note.startswith("measured|"):
                probe_opts[name] = note.split("|", 1)[1]
            stats["row" if "," in order else "head_only"] += 1
        elif note == "unlicensed":
            unlicensed.append(name)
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

    # 多个中文名可能共用一个 `form_id`（「坏账损失单 / 坏账收回单 / 应收核销单」都是
    # `AR_MATCK`；三个「预警条件」都是 `PUR_WARNCONDITION`）。这时只要其中任一别名
    # 测出来，其余别名**必然同构** —— 同一个物理对象、同样 8 个实体。直接继承，
    # 不必重复探测（也修掉「探名时回读的中文名与别名不一致」导致的漏测）。
    by_form_id: dict[str, str] = {}
    for name, order in measured.items():
        rec = next((r for r in all_recs if r["name"] == name), None)
        if rec:
            by_form_id.setdefault(rec["form_id"], order)
    inherited = 0
    for rec, _head in targets:
        name = rec["name"]
        if name not in measured and rec["form_id"] in by_form_id:
            measured[name] = by_form_id[rec["form_id"]]
            inherited += 1

    # 覆盖率过低通常意味着认证/网络问题，宁可报错退出也不写坏数据。
    # 但 `--only` 模式下目标是**故意挑出的难测对象**（上次没测出结果的那批），
    # 覆盖率天然偏低，用它当故障信号会误伤 —— 那种情况看 carried 比例更准。
    coverage = len(measured) / len(targets) if targets else 0
    carried_ratio = carried / len(targets) if targets else 0
    if args.only:
        # --only：只要「沿用旧值」的比例没压倒性偏高，就是正常推进。
        threshold_ok = carried_ratio < 0.9
    else:
        threshold_ok = coverage >= 0.5
    if not threshold_ok:
        print(
            f"refusing to write: only {len(measured)}/{len(targets)} objects "
            f"({coverage:.0%}, carried over {carried}) — likely an auth or "
            f"connectivity problem, not a property of the account. "
            f"Existing file left untouched.",
            file=sys.stderr,
        )
        return 2

    # 存成对象：`{"order": "FID ASC, FENTRYID ASC", "needs_entry_field": true}`。
    # 单字符串无法表达「这个键要求 field_keys 里有单据体字段」这个前提，而那正是
    # `FENTRYID` 与 `FROWID` 之外最容易踩的边界。
    payload: dict[str, object] = {}
    for name, order in sorted(measured.items()):
        if "," in order:
            payload[name] = {
                "order": order,
                "needs_entry_field": True,
                "probe_field_keys": probe_opts.get(name, ""),
            }
        else:
            payload[name] = order
    OUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(
        f"head+row: {stats['row']} · head only: {stats['head_only']} · "
        f"failed: {stats['failed']} (carried: {carried}, alias-inherited: "
        f"{inherited}) · "
        f"no head key: {len(no_head)} · module not purchased: "
        f"{len(unlicensed)} -> {OUT.relative_to(ROOT)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
