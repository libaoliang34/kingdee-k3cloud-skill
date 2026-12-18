#!/usr/bin/env python3
"""Build the account object dictionary: form_id → entity → field.

Inputs are the HTML files produced by the ERP's 元数据导出 action (UTF-16LE): one
`<h4><a name='1.2.3'>` heading per form, one `<h4>` per entity, `<h5>字段</h5>` plus a
`<table>` per field list, `<h5>概述</h5>` carrying 表名称 / ORM实体名.

Why precompute this at all when `query_metadata(form_id)` is authoritative for a single
form — because it needs a `form_id` you already have.  The questions this file set
answers instead are the cross-cutting ones:

* 用户说「查一下其他应收单」→ 哪个 `form_id`？哪张物理表？
* 这张单据有哪些字段？**明细字段叫什么？**（单据体往往才是要过滤的那一层）
* 日期键拼 `FDate` 还是 `FDATE`？状态键拼 `FDocumentStatus` 还是 `FDOCUMENTSTATUS`？

The last one is not cosmetic.  In the 2026-12 export 524 objects use
`FDocumentStatus` while 34 use `FDOCUMENTSTATUS`; 149 use `FDate` while 32 use `FDATE`
— and the two axes are independent, so `FDATE` + `FDocumentStatus` (应收单) exists.
Guessing wrong is a 500; guessing wrong with `like` is a silent 0 rows.

Output layout — three levels of detail, because `skill_view` loads a whole file and the
full field list of 558 forms does not fit in one:

    objects/README.md             how to use / what this is NOT / coverage
    objects/index.md              every form → form_id / table / kind / date / status
    objects/<domain>.md           per-domain summary + one-line field lists  (14 files)
    objects/fields/<form_id>.md   every field of one form, grouped by entity

The `fields/` split is what makes 「明细信息」 answerable: each entity (单据头 / 单据体 /
子单据体 / 多行文本表) gets its own table with 标识 / 标题 / 类型, plus a 常用 column
marking the keys a query usually wants.

Usage:
    python3 scripts/build_object_dictionary.py resources/*.html
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

# --- parsing -----------------------------------------------------------------

TAG = re.compile(r"<[^>]+>")


def read_export(path: Path) -> str:
    raw = path.read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8", errors="replace")


def clean(text: str) -> str:
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">")):
        text = text.replace(a, b)
    return re.sub(r"\s+", " ", TAG.sub("", text)).strip()


def rows_of(html: str) -> list[list[str]]:
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if cells:
            out.append([clean(c) for c in cells])
    return out


def parse_export(path: Path) -> list[dict]:
    text = read_export(path)
    anchors = list(re.finditer(r"<h4>\s*<a name='([\d.]+)'>(.*?)</a>\s*</h4>", text, re.S))
    stack: dict[int, str] = {}
    forms = []
    for i, m in enumerate(anchors):
        num = m.group(1)
        title = re.sub(r"^[\d.]+\s*", "", clean(m.group(2)))
        depth = num.count(".")
        stack[depth] = title
        for deeper in [d for d in stack if d > depth]:
            del stack[deeper]
        if depth < 2:
            continue  # 一级/二级标题是模块名，不是对象
        end = anchors[i + 1].start() if i + 1 < len(anchors) else len(text)
        body = text[m.end():end]
        entities = []
        chunks = re.split(r"<h4>(.*?)</h4>", body, flags=re.S)
        for j in range(1, len(chunks), 2):
            ent = _parse_entity(clean(chunks[j]), chunks[j + 1])
            if ent["fields"]:
                entities.append(ent)
        if entities:
            forms.append(
                {
                    "name": title,
                    "module": stack.get(0, ""),
                    "group": stack.get(1, ""),
                    "source": path.name,
                    "entities": entities,
                }
            )
    return forms


def _parse_entity(name: str, body: str) -> dict:
    ent = {"name": name, "table": "", "orm": "", "pk": "", "fields": []}
    blocks = re.split(r"<h5>(.*?)</h5>", body, flags=re.S)
    for j in range(1, len(blocks), 2):
        head, chunk = clean(blocks[j]), blocks[j + 1]
        rows = rows_of(chunk)
        if not rows:
            continue
        if head == "概述":
            for row in rows:
                if len(row) >= 3 and row[0] != "表名称":
                    ent.update(table=row[0], orm=row[2])
        elif head == "主外键":
            # 主键列名是**排序键的唯一可靠来源**：`OrderString` 里写错列名不报错，
            # 而是返回 `{"Result": {"ResponseStatus": ...}}`（列名 'X' 无效），
            # 外层没有 rows —— 只看 rows 的代码会当成「没数据」。
            # 硬编码 FID 在基础资料上必错：BD_MATERIAL 的主键是 FMATERIALID。
            for row in rows[1:]:
                if len(row) >= 3 and row[1] == "PK":
                    ent["pk"] = row[2]
                    break
        elif head == "字段":
            for row in rows[1:]:
                if len(row) >= 5 and not row[0].startswith("标题"):
                    ent["fields"].append(
                        {
                            "title": row[0],
                            "key": row[1],
                            "type": row[4],
                            # index 7 is 允许空值 (是/否); index 9 carries the default
                            # value with 枚举 notes for status-like fields.
                            "nullable": len(row) > 8 and row[8] == "是",
                            "default": row[9] if len(row) > 9 else "",
                        }
                    )
    return ent


# --- classification ----------------------------------------------------------

# `_L` 多语言、`_LK` 关联关系、`_O` 选项扩展、`_P` 引用片段 —— 都不是查询入口。
INTERNAL_SUFFIX = re.compile(r"_(L|LK|O|P)$")

# 每张单都有的系统记账字段。列出来只会淹没真正有用的键，所以在 README 里说明一次。
# 注意 `Id` 后缀：`FCreator` 与 `FCreatorId` 都要命中，`FModifierId` / `FAPPROVERID`
# 大小写也不统一，所以统一用 `(?i)` 不区分大小写匹配整名。
BOILERPLATE = re.compile(
    r"^(?i:F(BillTypeID|BIZTYPE|OBJECTTYPEID|MasterId|ISDRAFT|ISDELETE|ISVALID|"
    r"CONTROLUNITID|PRESET\w*|PrintCount|RowId|RowKey|Version|LocaleId|SysPreset|"
    r"IsSysPreset|DocumentStatus|DOCUMENTSTATUS|"
    r"Creator(Id)?|CreateDate|Modifier(Id)?|ModifyDate|"
    r"Approver(Id)?|ApproveDate|APPROVER(Id)?|APPROVEDATE|"
    r"Auditor(Id)?|AuditDate|Cancell?er(Id)?|CancelDate|CancelStatus|"
    r"Forbider(Id)?|ForbidDate|ForbidStatus))$"
)

# (module, group) -> 输出文件名。未列出的一律进 platform。
DOMAIN = {
    ("生产制造", "生产管理"): "production-mgmt",
    ("生产制造", "计划管理"): "production-plan",
    ("财务会计", "应收款管理"): "finance-ar",
    ("财务会计", "应付款管理"): "finance-ap",
    ("财务会计", "内部往来协同"): "finance-ap",
    ("财务会计", "出纳管理"): "cashier",
    ("财务会计", "资金管理"): "cashier",
    ("财务会计", "网上银行"): "cashier",
    ("财务会计", "总账"): "finance-gl",
    ("财务会计", "报表"): "finance-gl",
    ("财务会计", "合并报表"): "finance-gl",
    ("财务会计", "阿米巴报表"): "finance-gl",
    ("财务会计", "智能会计平台"): "finance-gl",
    ("财务会计", "电子凭证池"): "finance-gl",
    ("财务会计", "财务会计"): "finance-gl",
    ("财务会计", "费用管理"): "expense",
    ("财务会计", "税务管理"): "tax",
    ("税务管理", "纳税申报"): "tax",
    ("税务管理", "发票管理"): "tax",
    ("成本管理", "存货核算"): "cost",
    ("成本管理", "标准成本分析"): "cost",
    ("成本管理", "产品成本核算"): "cost",
    ("成本管理", "成本管理配置"): "cost",
    ("资产管理", "固定资产"): "asset",
    ("资产管理", "租赁资产"): "asset",
    ("资产管理", "人人资产管理"): "asset",
    ("员工服务", "人人报销"): "expense",
    ("客户关系管理", "客户管理"): "crm",
    ("客户关系管理", "市场营销"): "crm",
    ("客户关系管理", "销售过程管理"): "crm",
    ("客户关系管理", "服务管理"): "crm",
    ("客户关系管理", "日程管理"): "crm",
    ("经营分析", "数字大屏"): "crm",
    ("基础管理", "基础资料"): "basedata",
    ("基础管理", "组织管理"): "basedata",
    # 供应链（2026-12 新增导出）。四个域按「查完之后干什么」切，不按 ERP 菜单切：
    # 销售侧要口径、库存侧要余量与批次、采购侧要比价与到货、条码与协同属配置/设备。
    ("供应链", "销售管理"): "scm-sales",
    ("供应链", "信用管理"): "scm-sales",
    ("供应链", "库存管理"): "scm-inventory",
    ("供应链", "供应链基础管理"): "scm-inventory",
    ("供应链", "采购管理"): "scm-purchase",
    ("供应链", "供应商管理"): "scm-purchase",
    ("供应链", "供应商协同平台"): "scm-purchase",
    ("供应链", "组织间结算"): "scm-inventory",
    ("供应链", "条码管理"): "scm-barcode",
}

TITLES = {
    "production-mgmt": "生产管理",
    "production-plan": "计划管理",
    "finance-ar": "应收款管理",
    "finance-ap": "应付款管理",
    "cashier": "出纳 · 资金 · 网银",
    "finance-gl": "总账 · 报表 · 会计平台",
    "expense": "费用与报销",
    "tax": "税务与发票",
    "cost": "成本核算",
    "asset": "资产管理",
    "crm": "客户关系与经营分析",
    "basedata": "基础资料与组织",
    "platform": "平台 · 系统 · BOS",
    "scm-sales": "供应链 · 销售",
    "scm-purchase": "供应链 · 采购",
    "scm-inventory": "供应链 · 库存与结算",
    "scm-barcode": "供应链 · 条码",
}

# 标题命中即视为配置/日志类。这类对象不给字段文件。
#
# ⚠️ 这里刻意**不含**「通知」与「单据」二字：`生产发料通知单`、`发货通知单`、
# `退货通知单` 是真实业务单据，早前版本把它们误判成配置类，导致字段清单缺失。
COLD_TITLE = re.compile(
    r"(日志|记录表|模板|视图|方案|设置|配置|映射|关系表|关系|后台|镜像|运算|队列|"
    r"注册|参数|条件|规则|模型|统计表|分析表|快捷|控件|工具栏|过滤|排序|"
    r"授权|权限|用户|角色|岗位|任务|消息|转换规则|字段|"
    r"预留|快照|缓存|临时|备份|历史|归档|校验|检查|巡检|向导|元素|节点|菜单|"
    r"首页|布局|主页|皮肤|主题|图标|多语言|翻译|字典|枚举|列表|选择|帮助|说明)"
)

# 会被真正查询/展示的业务字段标题。命中者标「常用」，其余仍全部列出、只是不标记。
HOT_TITLE = re.compile(
    r"(编号|日期|状态|名称|编码|简称|规格|型号|类别|分类|分组|类型|方式|"
    r"组织|部门|客户|供应商|往来|物料|商品|仓库|库位|批号|批次|单位|币别|本位币|"
    r"数量|单价|金额|税额|税率|价税|应收|应付|实收|实付|收款|付款|核销|余额|成本|"
    r"负责人|业务员|销售员|采购员|审核人|备注|预计|交期|交货|开工|完工|"
    r"来源|销售|采购|生产|申请|领用|入库|出库|退货|折扣|费用|项目|科目|账户)"
)

# 这几个基础资料即使没有 FBillNo 也要给完整字段：跨模块到处都引用它们。
HOT_MASTERDATA = {"物料", "客户", "供应商", "组织机构", "部门", "员工"}

# 报表型查询对象：没有 `FBillNo`/`FNumber`，但用户天天查，字段必须能一眼看到。
# 判定依据是「它是某个高频问题的唯一数据源」，不是字段形态。
HOT_REPORT_OBJECTS = {
    "即时库存",  # 在手库存的唯一来源，`Qty` 问题的起点
    "库存余额",  # 期末/期初结存
    "收发存汇总表",
    "库存状态转换",
    "批号主档",
    "序列号主档",
    "客户物料对应表",
}

DATE_KEYS = ("FDATE", "FBIZDATE", "FDOCUMENTDATE")
STATUS_KEYS = ("FDOCUMENTSTATUS", "FSTATUS", "FCLOSESTATUS")

# 单表单字段文件里，超过这个宽度就把「标题」列截断 —— 有少数自定义字段标题很长。
MAX_TITLE = 42


def _load_verified() -> dict[str, str]:
    """读取实测覆盖表；缺失或损坏时返回空表（生成器必须能在裸仓库里跑）。

    为什么不放进代码里当字面量：这份表有几百条、随每次元数据导出刷新，写在 .py 里
    会让 diff 变成噪音，也没法被 `probe_form_ids.py` 自动维护。放在 objects/ 下与
    其余生成物同生命周期。
    """
    return _load_json_map("verified_form_ids.json")


def _load_json_map(name: str) -> dict[str, str]:
    path = Path(__file__).resolve().parent.parent / (
        "kingdee-k3cloud/references/objects"
    ) / name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}


def _load_order_map(name: str) -> dict[str, str]:
    """读排序键表，兼容两种格式。

    - 旧格式：`{"销售订单": "FID ASC, FROWID ASC"}`
    - 新格式：`{"销售订单": {"order": "FID ASC, FROWID ASC", "needs_entry_field": true}}`

    只把 `order` 取出来用；`needs_entry_field` 由渲染层另行提示。两级键**要求
    查询的 `field_keys` 至少含一个单据体字段**，否则 `FENTRYID` 会报「列名无效」——
    这不是键错，是用法错，必须在文档里说清楚。
    """
    path = Path(__file__).resolve().parent.parent / (
        "kingdee-k3cloud/references/objects"
    ) / name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    out: dict[str, str] = {}
    for key, val in data.items():
        if not isinstance(key, str):
            continue
        if isinstance(val, str):
            out[key] = val
        elif isinstance(val, dict) and isinstance(val.get("order"), str):
            out[key] = val["order"]
    return out


def kind_of(keys: set[str]) -> str:
    if "FBillNo" in keys:
        return "单据"
    if "FNumber" in keys:
        return "档案"
    return "辅助"


def key_of(keys: set[str], wanted: tuple[str, ...]) -> str:
    upper = {k.upper(): k for k in keys}
    for w in wanted:
        if w in upper:
            return upper[w]
    return ""


# 实测验证过的 `form_id`（中文名 → 真实 ID），2026-12-17 对活账套逐个
# `query_metadata` 探测所得。**只收表名推导错的那些** —— 大小写不同但字面接近的
# 不算错（名称匹配大小写不敏感）。
#
# 为什么必须实测：`form_id` 是 BOS 元数据里的对象标识，与物理表名无函数关系。
# `T_SAL_ORDER` → `SAL_SaleOrder`、`T_PUR_RECEIVE` → `PUR_ReceiveBill`、
# `T_STK_STKTRANSFERIN` → `STK_TransferDirect`… 没有任何规则能算出来。
#
# 数据在 `references/objects/verified_form_ids.json`，由 `scripts/probe_form_ids.py`
# 生成。加载失败（文件不在、JSON 坏）时退化为空表 —— 生成器仍能跑，只是全部用表名
# 推导值，所以这里**不要**让异常冒出去。
VERIFIED_FORM_ID: dict[str, str] = _load_verified()

# 实测「这个对象到底能不能查」。`false` = 元数据里有、但 `query_metadata` 报业务对象
# 不存在 —— 通常是**运行时未见过的插件单据/视图**（没启用、没部署、或被删）。
# 生成器据此标记字段清单不可信，避免 Agent 拿着一张查不到的单据去构造查询。
VERIFIED_QUERYABLE: dict[str, str] = _load_json_map("verified_queryable.json")

# 元数据没声明主键、但实测能排序的对象（中文名 → `order_string`）。
# 大多落在视图上：`V_*` 没有「主外键」段，但物理表往往仍有 `FID` / `FNumber`。
MEASURED_ORDER: dict[str, str] = _load_order_map("measured_order_string.json")


def candidate_form_id(table: str, name: str = "") -> str:
    """表名去掉 `T_` / `V_` / `t_` 前缀，作为 `form_id` 的候选写法。

    **表名推不出 `form_id`。** `form_id` 是 BOS 元数据里的对象标识，与物理表名
    之间只有「大致相关」：`T_SAL_ORDER` → `SAL_SaleOrder`、
    `T_PUR_RECEIVE` → `PUR_ReceiveBill`、`T_STK_STKTRANSFERIN` → `STK_TransferDirect`。
    这些都不是靠规则能算出来的，本文件里的 `VERIFIED_FORM_ID` 记的是**实测**结果。

    所以这里是三级取值的第二级：
    1. `VERIFIED_FORM_ID[中文名]` —— 实测已验证，直接用；
    2. 本函数 —— 表名去前缀，大小写多数情况可用（匹配大小写不敏感）；
    3. 用户现场 `query_metadata` —— 唯一权威。

    另外大小写也不携带信息：`AR_RECEIVABLE` 与 `AR_receivable` 都能查到同一个
    对象，只有返回的 `Id` 才是权威写法，字段文件里都标了「候选」而不是「就是」。
    """
    if name in VERIFIED_FORM_ID:
        return VERIFIED_FORM_ID[name]
    return re.sub(r"^[TtVv]{1,2}_", "", table)


def shape(form: dict) -> dict | None:
    ents = [e for e in form["entities"] if not INTERNAL_SUFFIX.search(e["table"])]
    if not ents:
        return None  # 只有 _L / _LK 这类内部表，没有可查字段
    keys = {f["key"] for e in ents for f in e["fields"]}
    # 导出顺序里第一条实体就是单据头。**不要**按字段数挑：单据体通常更多，
    # 挑错了会把 `T_*ENTRY` 当成主表，日期/状态键也随之取成行级口径。
    head = ents[0]
    head_keys = {f["key"] for f in head["fields"]}
    return {
        "name": form["name"],
        "module": form["module"],
        "group": form["group"],
        "kind": kind_of(keys),
        "table": head["table"],
        "form_id": candidate_form_id(head["table"], form["name"]),
        "form_id_derived": re.sub(r"^[TtVv]{1,2}_", "", head["table"]),
        "orm": head.get("orm", ""),
        "pk": head.get("pk", ""),
        "entry_pk": next((e.get("pk", "") for e in ents[1:] if e.get("pk")), ""),
        "date": key_of(head_keys, DATE_KEYS),
        "status": key_of(head_keys, STATUS_KEYS),
        "entities": ents,
        "nfields": len(keys),
        "nhead": len(head_keys),
    }


def order_string_of(rec: dict) -> str:
    """推荐给 `order_string` 的排序串；无法确定时返回空串。

    **必须是「单据头主键 + 行级键」两级**，不能只有头主键。

    `order_string` 最终变成 SQL `ORDER BY`，`start_row` 变成 `OFFSET`。只要排序键
    在返回的每一行上不唯一，翻页就可能重复一行、同时漏掉另一行 —— **行数还对得上**，
    去重也发现不了。而取明细时一个 `FID` 会返回**多行**（每行一条明细），头主键在
    这些行上是重复的，排序因此不唯一。

    行级键不能写死名字，取决于这张单实际 join 了哪些实体：

    | `field_keys` 的组合 | `FID ASC` | `+ FENTRYID` | `+ FDETAILID` | `+ FROWID` |
    |---|---|---|---|---|
    | 只有表头字段 | 可用 | **无效** | 无效 | 无效 |
    | 表头 + 单据体 | 可用 | 可用 | 无效 | 可用 |
    | 表头 + 单据体 + 单据体_F | 可用 | **不明确** | 无效 | 可用 |
    | 表头 + 税务明细实体 | 可用 | **不明确** | 可用 | 可用 |

    `FENTRYID` 一旦 join 到第二张明细表就报 `列名 'FENTRYID' 不明确`（每张明细表
    都有这一列）；`FROWID` 是每行唯一 GUID，能扛住多表 join，但基础资料/凭证上没有。
    所以只能**逐对象实测**，结果在 `measured_order_string.json`（由
    `scripts/measure_order_string.py` 生成）。

    取值优先级：
    1. `MEASURED_ORDER[中文名]` —— 实测得到的两级键（`<头主键> ASC, <行级键> ASC`）；
    2. 「主外键」段的 `PK` 列名 —— 未实测，退化成头主键一级（**取明细时可能翻页错位**）；
    3. 空串 —— 没有可用排序列。

    注意 `FID ASC` 只对「一单一行」的查询是安全的。取明细一律用第 1 档的值。
    """
    if rec["name"] in MEASURED_ORDER:
        return MEASURED_ORDER[rec["name"]]
    pk = rec.get("pk", "")
    return f"{pk} ASC" if pk else ""


def sort_mark(rec: dict) -> str:
    """排序键的等级标记。比键本身更重要 —— 一眼看出该不该信这一格。

    | 标记 | 含义 | 该怎么做 |
    |---|---|---|
    | `⇅` | 实测的两级键（头 + 行级） | 取明细直接抄 |
    | `⇵` | 只有头主键，且该对象**只有一个实体** | 天然一实体一行，安全 |
    | `❗` | 只有头主键，但**该对象有明细实体** | 取明细前必须补测行级键 |
    | `🚫` | 本账套查不到（模块未购买 / 对象不存在） | 别试，换单或问用户 |
    | 空 | 没有可用的排序列 | 现场实测 |

    `🚫` 要单独标：这类对象的排序键是从元数据推的，**根本没测过**（也测不了）。
    把它们混进 `❗` 会让人以为「补测一下就好」，实际是这功能本账案没有。

    `❗` 才是真缺口：测过、但只测到头主键。
    """
    # 「查不到」要先判 —— 这类对象的 order_string 可能为空（无主键），
    # 若先判空返回，就永远标不出 `🚫`。
    if VERIFIED_QUERYABLE.get(rec["name"]) == "false":
        return "🚫 "
    order = order_string_of(rec)
    if not order:
        return ""
    if "," in order:
        return "⇅ "
    # 只有头主键。要区分两种截然不同的情况：
    #   - 实测跑过、确认没有可用行级键（29 个配置类）→ ❗ 需人工判断
    #   - 根本没测成（`form_id` 不可用，键是从元数据 PK 回退来的）→ 🚫 别试
    # 混在一起会让读者以为后者也能用。
    if rec["name"] not in MEASURED_ORDER:
        return "🚫 "
    has_entry = len(rec["entities"]) >= 2
    return "❗ " if has_entry else "⇵ "


def tier_of(rec: dict) -> str:
    """hot = 给完整字段文件；cold = 只留索引一行；warm = 索引 + 一行字段概览。"""
    if rec["name"] in HOT_MASTERDATA:
        return "hot"
    if rec["kind"] == "单据" and not COLD_TITLE.search(rec["name"]):
        return "hot"
    # 没有 `FBillNo` / `FNumber` 的不一定是配置对象：即时库存、收发存这类**报表型
    # 查询对象**同样是最高频入口，但它们靠 `FID` 标识、字段标题里全是数量金额，
    # 会被 `kind_of` 判成「辅助」。名单在这里补，别去动 `kind_of` 的判据。
    if rec["name"] in HOT_REPORT_OBJECTS:
        return "hot"
    if rec["kind"] == "辅助" or COLD_TITLE.search(rec["name"]):
        return "cold"
    return "warm"


def better(new: dict, cur: dict) -> bool:
    """同名对象去重：先看是不是 `T_*` 主表，再看字段数。"""
    new_t, cur_t = new["table"].startswith("T_"), cur["table"].startswith("T_")
    if new_t != cur_t:
        return new_t
    return new["nfields"] > cur["nfields"]


# --- rendering ---------------------------------------------------------------

def _id_mark(rec: dict) -> str:
    """`form_id` 前缀标记：`✅` 实测可查、`⚠️` 实测**不可查**、空 = 未实测。

    「不可查」不是猜的：`probe_form_ids.py` 对这个 ID 调过 `query_metadata`，服务端
    报了业务对象不存在。这类对象多半是**本账套没部署/没启用的插件单据**，元数据导出
    里有它的表结构，但线上根本查不到。
    """
    q = VERIFIED_QUERYABLE.get(rec["name"])
    if q == "false":
        return "⚠️ "
    if rec["name"] in VERIFIED_FORM_ID:
        return "✅ "
    return ""


FIELD_INTRO = """# 字段清单 · {name}

> `{form_id}` · 类型 {kind} · {nfields} 个字段 / {nents} 个实体。
> 来自本账套元数据导出，**不是**权威字段清单 —— 键是否存在、哪些必填、枚举值是什么，
> 一律以 `query_metadata("{form_id}")` 为准。{meta}
"""


def render_field_file(rec: dict) -> str:
    meta = []
    if VERIFIED_QUERYABLE.get(rec["name"]) == "false":
        # 放在最前面：这张单查不到，下面的字段清单一个也用不上。
        meta.append(
            f"> 🔴 **本账套查不到这个对象。** 实测 `query_metadata(\"{rec['form_id']}\")` "
            f"报「业务对象不存在」—— 多半是没部署/没启用的插件单据。\n"
            f"> 下列字段来自元数据导出的**表结构**，仅作参考；不要拿它构造查询，"
            f"先确认这张单在本账套是否存在（`references/shared/account-facts.md`）。"
        )
    elif rec["name"] in VERIFIED_FORM_ID:
        meta.append(
            f"> ✅ **此 ID 已实测验证**（表名推导出的是 `{rec['form_id_derived']}`）"
        )
    if rec["date"]:
        meta.append(f"> 日期键 `{rec['date']}`")
    if rec["status"]:
        meta.append(f"> 状态键 `{rec['status']}`")
    if rec["kind"] == "单据":
        meta.append("> 单据编号键 `FBillNo`")
    order = order_string_of(rec)
    if order:
        if "," in order:
            meta.append(
                f"> **排序键 `{order}`** —— 单据头 + 行级两级，"
                f"取明细时传给 `order_string`"
            )
        elif len(rec["entities"]) >= 2:
            # 有单据体却只有头主键：取明细时排序不唯一，必须提醒。
            meta.append(
                f"> ⚠️ **排序键 `{order}`（仅单据头）** —— 本对象有明细实体，"
                f"取明细时排序不唯一、翻页可能重行/漏行。用前先补测行级键："
                f"`{order}, FROWID ASC` → 不行换 `FENTRYID` → 再不行 `FDETAILID`"
            )
        else:
            meta.append(f"> **排序键 `{order}`** —— 单实体对象，一实体一行，稳定")
    head = FIELD_INTRO.format(
        name=rec["name"],
        form_id=rec["form_id"],
        kind=rec["kind"],
        nfields=rec["nfields"],
        nents=len(rec["entities"]),
        # 没有日期/状态键时 meta 为空：不能留下一条只有换行的空行（MD012）。
        meta=("".join("\n" + m for m in meta)) if meta else "",
    )
    out = [head]
    for idx, ent in enumerate(rec["entities"], 1):
        usable = [f for f in ent["fields"] if not BOILERPLATE.match(f["key"])]
        skipped = len(ent["fields"]) - len(usable)
        out.append(f"## {idx}. {ent['name']}")
        out.append("")
        pk = ent.get("pk", "")
        out.append(
            f"实体表 `{ent['table']}` · {len(usable)} 个可用字段"
            + (f"（另有 {skipped} 个系统记账字段未列出）" if skipped else "")
            + (f" · 主键 `{pk}`" if pk else "")
        )
        out.append("")
        if not usable:
            out.append("（本实体只有系统记账字段，见 `objects/README.md`。）")
            out.append("")
            continue
        out.append("| 标识 | 标题 | 类型 | 常用 |")
        out.append("|---|---|---|---|")
        for f in usable:
            title = f["title"]
            if len(title) > MAX_TITLE:
                title = title[: MAX_TITLE - 1] + "…"
            mark = "●" if HOT_TITLE.search(f["title"]) else ""
            typ = f["type"] or "—"
            out.append(f"| `{f['key']}` | {title} | {typ} | {mark} |")
        out.append("")
        out.append("`常用` 列标记的是查询/展示里最常出现的键（编号、日期、状态、往来单位、"
                   "物料、数量、金额、税额等）；**没标记的不代表不能用**，只是出现频率低。")
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def entity_line(ent: dict) -> str:
    usable = [f for f in ent["fields"] if not BOILERPLATE.match(f["key"])]
    if not usable:
        return f"- `{ent['table']}` — {ent['name']}（仅系统字段）"
    shown = [f for f in usable if HOT_TITLE.search(f["title"])][:8]
    pick = "、".join(f"`{f['key']}`" for f in shown) if shown else "（无语义字段）"
    return f"- **{ent['name']}** `{ent['table']}` — {len(usable)} 个字段；常用：{pick}"


def render_domain(stem: str, items: list[dict], total: int) -> str:
    hot = [r for r in items if r["tier"] == "hot"]
    warm = [r for r in items if r["tier"] == "warm"]
    cold = [r for r in items if r["tier"] == "cold"]
    out = [
        f"# 对象字典 · {TITLES.get(stem, stem)}",
        "",
        "> **本文件是什么**：本域每个对象的 `form_id` 候选、日期/状态键，以及**字段概览**；",
        "> 常查对象给出实体结构与**完整字段清单的链接**。生成自 ERP 元数据导出，"
        "**不要手工编辑**。",
        ">",
        "> **字段细节不在这里。** 一个对象的全部字段（含单据体/子单据体）在",
        "> `objects/fields/<form_id>.md`；全账套的对象总表在 `objects/index.md`。",
        ">",
        "> **不是权威字段清单** —— 键是否存在、哪些必填、枚举值是什么，一律以",
        "> `query_metadata(form_id)` 为准。口径见 `../rules/`，字段陷阱见",
        "> `../shared/field-reference.md`。",
        ">",
        "> **`form_id` 候选 ≠ `form_id`。** 带 ✅ 的是本账套实测验证过的值；",
        "> 其余按表名去 `T_`/`V_` 前缀推导，**可能偏** —— `T_SAL_ORDER` 会推出",
        "> `SAL_ORDER`（实测不存在），真值是 `SAL_SaleOrder`。两种写法都可能与",
        "> `query_metadata` 返回的 `Id` 不同：名称匹配大小写不敏感，报「业务对象",
        "> 不存在」说明**名字本身**错，换大小写救不回来 —— 现场探名。",
        ">",
        "> **日期/状态键的拼法不统一**（`FDate` 与 `FDATE` 并存、两条独立的轴）。",
        "> 照抄本表的拼法；写错就是 500，而写错的 0 行结果与「确实没数据」长得一样。",
        "",
        f"本域 {len(items)} 个对象：完整字段 {len(hot)} · 概览 {len(warm)} · 仅索引 {len(cold)}。",
        "",
        "## 对象一览",
        "",
        "| 对象 | `form_id` 候选 | 类型 | 日期 | 状态 | 排序键 | 字段数 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in items:
        out.append(
            f"| {r['name']} | {_id_mark(r)}`{r['form_id']}` | {r['kind']} | "
            f"{r['date'] or '—'} | {r['status'] or '—'} | "
            f"{sort_mark(r)}{order_string_of(r) or '—'} | {r['nfields']} |"
        )

    if hot:
        out += ["", "## 常查对象（完整字段清单）", ""]
        for rec in hot:
            out.append(f"### {rec['name']}")
            out.append("")
            meta = [f"`{rec['form_id']}`"]
            if rec["date"]:
                meta.append(f"日期 `{rec['date']}`")
            if rec["status"]:
                meta.append(f"状态 `{rec['status']}`")
            if order_string_of(rec):
                meta.append(f"排序键 `{order_string_of(rec)}`")
            if rec["kind"] == "单据":
                meta.append("编号 `FBillNo`")
            meta.append(f"字段 `objects/fields/{rec['fname']}.md`")
            out.append(" · ".join(meta))
            out.append("")
            for ent in rec["entities"]:
                out.append(entity_line(ent))
            out.append("")
            out.append(f"完整字段见 `objects/fields/{rec['fname']}.md`。")
            out.append("")

    if warm:
        out += ["## 概览对象", ""]
        for rec in warm:
            out.append(f"### {rec['name']}")
            out.append("")
            meta = [f"`{rec['form_id']}`", f"{rec['nfields']} 个字段"]
            if rec["date"]:
                meta.append(f"日期 `{rec['date']}`")
            if rec["status"]:
                meta.append(f"状态 `{rec['status']}`")
            meta.append(f"字段 `objects/fields/{rec['fname']}.md`")
            out.append(" · ".join(meta))
            out.append("")
            for ent in rec["entities"]:
                out.append(entity_line(ent))
            out.append("")

    if cold:
        out += ["## 仅索引（配置 / 日志 / 辅助）", "",
                "字段按需 `query_metadata`。", "",
                "、".join(r["name"] for r in cold), ""]
    return "\n".join(out).rstrip() + "\n"


INDEX_HEAD = """# 对象总表（`form_id` ↔ 中文名）

> **只知道中文单据名、不知道 `form_id` 时从这里查。** 覆盖 {n} 个对象 / {d} 个业务域。
> 逐对象的字段清单在 `fields/<form_id>.md`（仅常查对象有）。
>
> `form_id` 候选，**不是**结论：`form_id` 由 BOS 元数据决定，与物理表名之间
> **没有函数关系**。`✅` 标记 = 本站对活账套逐个 `query_metadata` 实测验证过的值
> （共 {nv} 个），可直接用；无标记的是按表名去 `T_`/`V_` 前缀推的，可能偏 ——
> 典型反例 `T_SAL_ORDER` 推出 `SAL_ORDER`（实测不存在），真值是 `SAL_SaleOrder`。
>
> 无论哪种，**返回的 `Id` 才是权威写法**；报「业务对象不存在」说明名字本身错，
> 换大小写救不回来（名称匹配大小写不敏感）。
>
> **`V_` = 视图。** 视图字段远少于真实表单，且日期/状态键的拼法可能与主表不同。
> 首实体落在 `V_*` 上的对象，本账套的导出里**没有**它的主表结构 —— 要用真实字段
> 得现场 `query_metadata`。
"""


def render_index(recs: list[dict], domains: dict[str, list[dict]]) -> str:
    date_cap = sum(1 for r in recs if r["date"] == "FDATE")
    date_low = sum(1 for r in recs if r["date"] == "FDate")
    st_cap = sum(1 for r in recs if r["status"] == "FDOCUMENTSTATUS")
    st_low = sum(1 for r in recs if r["status"] == "FDocumentStatus")
    out = [INDEX_HEAD.format(n=len(recs), d=len(domains), nv=len(VERIFIED_FORM_ID)).rstrip(), ""]
    # 统计行必须放在表头**之前**：放进表格中间会让整张表在 Markdown 里断开。
    out.append(
        f"日期键：`FDate` {date_low} · `FDATE` {date_cap}；"
        f"状态键：`FDocumentStatus` {st_low} · `FDOCUMENTSTATUS` {st_cap}。"
        "两者是独立的轴，不能从一个推另一个。"
    )
    out.append("")
    n_order = sum(1 for r in recs if order_string_of(r))
    n_two = sum(1 for r in recs if "," in order_string_of(r))
    n_risky = sum(1 for r in recs if sort_mark(r) == "❗ ")
    n_unq = sum(1 for r in recs if sort_mark(r) == "🚫 ")
    out.append(
        f"排序键：{n_order} 个对象有（可直接填 `order_string`），"
        f"{len(recs) - n_order} 个没有（视图或导出未声明主键）。"
        f"其中 **{n_two} 个是「单据头 + 行级」两级键**（标 `⇅`，取明细用它们）；"
        f"{n_risky} 个有明细实体但只测到头主键（标 `❗`，**取明细前须补测**）；"
        f"单实体对象只给头主键即安全（标 `⇵`）；"
        f"{n_unq} 个本账套查不到（标 `🚫`，模块未购买或对象不存在，别试）。"
    )
    out.append("")
    out.append("| 对象 | `form_id` 候选 | 实体表 | 类型 | 日期 | 状态 | 排序键 | 字段数 | 业务域 |")
    out.append("|---|---|---|---|---|---|---|---|---|")
    for r in sorted(recs, key=lambda r: (r["domain"], r["name"])):
        out.append(
            f"| {r['name']} | {_id_mark(r)}`{r['form_id']}` | `{r['table']}` | {r['kind']} | "
            f"{r['date'] or '—'} | {r['status'] or '—'} | "
            f"{sort_mark(r)}{order_string_of(r) or '—'} | {r['nfields']} | "
            f"[{r['domain']}]({r['domain']}.md) |"
        )
    return "\n".join(out) + "\n"


README = """# 对象字典（本账套）

> **本目录是什么。** 从 ERP「元数据导出」解析出来的**对象 → 实体 → 字段**三层索引：
> 某个中文单据名对应哪个 `form_id`、由哪些实体表组成、每个实体有哪些字段、
> 日期/状态键怎么拼。
>
> **本目录不是什么。** 不是权威字段清单，也不是口径来源。
>
> | 想知道 | 去哪里 |
> |---|---|
> | 某个 `form_id` 有哪些键、哪些必填、枚举值是什么 | 本目录（离线索引）；**权威**仍是 `query_metadata(form_id)` |
> | **哪些键不能用、会 500** | `../shared/field-reference.md` |
> | 引用字段**后缀怎么拼**（`.FName` / `.FNumber` / `.FDataValue`） | `../shared/field-reference.md` §十一 —— **本目录只有裸键名，没有点号路径** |
> | 该用哪个字段统计、扣不扣退货 | `../rules/sales-business-rules.md` |
> | 参数怎么传、分片怎么分 | `../shared/large-query-strategy.md` |
>
> **本目录与 `field-reference.md` 的分工**：这里回答「**有什么**」，那里回答
> 「**能不能用**」。字段表只有 `标识 / 标题 / 类型 / 常用` 四列 —— 没有「行级 /
> 表头级」列，层次靠**实体分节**表达（落在 `订单明细` 节就是行级）。刻意如此：金蝶的
> `_H` / `_D` / `_E` 后缀规律反例太多，按实体分节比按后缀猜可靠。
>
> **为什么还要它。** 用户说「查一下其他应收单的明细」时，从零开始要「猜 form_id →
> 报业务对象不存在 → 再猜 → 查元数据 → 发现字段在单据体里」。本目录把前两步变成
> 一次查表，把后两步变成一次 `skill_view`。
>
> **私有内容。** 由 `scripts/build_object_dictionary.py` 从账套元数据导出生成，
> 已在 `.gitignore` 与 `scripts/package_skill.sh` 排除：里面是本账套的真实表名与
> 二开单据，不进版本库、也不进 `.skill` 分发包。

## 三层怎么读

```text
objects/index.md              中文名 → form_id 候选 / 表 / 日期状态键   ← 第一站
        │
        ├── objects/<域>.md   本域对象 + 实体结构 + 常用字段一行概览
        │
        └── objects/fields/<form_id>.md   一个对象的全部字段，按实体分组
```

| 文件 | 内容 | 什么时候打开 |
|---|---|---|
| `index.md` | 全部对象的 中文名 ↔ `form_id` ↔ 表 ↔ 日期/状态键 ↔ **排序键** | **不知道 `form_id` 时** |
| `<domain>.md` | 本域对象；常查对象列出实体表与常用键；字段清单链接 | 知道大概在哪个模块 |
| `fields/<form_id>.md` | 该对象**全部**字段（含单据体、子单据体），逐字段 标识/标题/类型；每个实体标出主键 | **要写 `field_keys` / `filter_string` / `order_string` 时** |

## 排序键（`order_string`）

`StartRow` 翻页等价 SQL `OFFSET`，**不传 `order_string` 时服务端不保证跨请求顺序**，
第 2 页可能与第 1 页重叠、同时另一行被跳过 —— 而行数还对得上，去重也发现不了。
所以 `query_bill_all` / `query_bill_to_file` / `query_bill_range` 都要传。

**填法：该单据主键 + 空格 + `ASC`。** 主键来自元数据「主外键」段的 `PK` 列：

| 对象 | `order_string` |
|---|---|
| 绝大多数单据（应收/应付/收付款/生产订单…） | `FID ASC` |
| 物料 `BD_MATERIAL` | `FMATERIALID ASC` |
| 客户 `BD_Customer` / 供应商 `BD_Supplier` | `FCUSTID ASC` / `FSUPPLIERID ASC` |
| 组织 `ORG_Organizations` / 部门 `BD_Department` | `FORGID ASC` / `FDEPTID ASC` |
| 凭证 `GL_VOUCHER` / 资产卡片 `FA_Card` | `FVOUCHERID ASC` / `FALTERID ASC` |

其余对象查 `index.md` 的「排序键」列 —— **不要一律套 `FID`**：基础资料的主键各不相同。

> 🔴 **写错排序键不报「排序键错」，而是整条查询失败**：返回
> `{"Result": {"ResponseStatus": {"Errors": [{"Message": "列名 'X' 无效。"}]}}}`，
> **外层没有 `rows`**。只看 `rows` 的判断会把它当成「0 行」。
> `row_count: 0` 时先核排序键，再怀疑没数据。
>
> **主键是元数据声明，不等于物理列。** 实测 30 个随机对象，16/17 的排序键直接可用，
> 但 `BD_OPERATORGROUP` 的元数据 `PK`（`FOPERATORGROUPID`）在实际列里不存在。
> 第一次在某张单上用排序键时先 `top_count=1` 探一次；报「列名无效」就换 `FID` 再试，
> 并把结论记进 `../shared/account-facts.md`。

完整规则（多键排序、方向、表体级排序、验证方法）见
`../shared/large-query-strategy.md` §3.4。

**明细信息在单据体实体里。** 单据头是第 1 个实体，之后每个实体是一张表：
单据体（明细行）、子单据体、多行文本表……过滤条件用单据统计时通常要打到单据体
的键上（`FQty`、`FMaterialId`、`FPrice`…），而组织/客户/日期在单据头。字段文件里
按实体分节，就是为了这件事一眼可见。

## 怎么用

```text
用户：查一下这个月其他应收单的明细
 1. 不知道 form_id → objects/index.md 搜「其他应收单」
    → form_id 候选 AR_OTHERRECABLE · 日期 FDATE · 状态 FDocumentStatus
 2. 打开 objects/fields/AR_OTHERRECABLE.md
    → 看到 `## 1. 表单头` / `## 2. 单据体` 两节，明细字段（物料、数量、金额）在第 2 节
 3. 大小写照抄，query_metadata 再确认一次，然后写 filter_string
```

**不要**把本目录当成「已验证可用」。它是元数据声明，物理表可能缺列
（见 `../shared/field-reference.md` §十二）；第一次用某张单据时仍要 `query_metadata`。

## 覆盖范围

本账套的元数据导出覆盖 **10 个 ERP 模块**，2026-12 补齐了供应链：

| 模块 | 本目录里的域文件 |
|---|---|
| 供应链（销售 / 采购 / 库存 / 条码 / 协同 / 结算） | `scm-sales.md` · `scm-purchase.md` · `scm-inventory.md` · `scm-barcode.md` |
| 生产制造 | `production-mgmt.md` · `production-plan.md` |
| 财务会计 | `finance-ar.md` · `finance-ap.md` · `finance-gl.md` · `cashier.md` · `expense.md` |
| 税务管理 | `tax.md` |
| 成本管理 | `cost.md` |
| 资产管理 | `asset.md` |
| 客户关系管理 / 经营分析 | `crm.md` |
| 基础管理（基础资料 / 组织） | `basedata.md` |
| 系统管理 / BOS | `platform.md` |

供应链的具体实体表可能与财务侧的**引用视图**重名而字段更全（`V_AP_SALOUTSTOCK`
11 个字段 vs `T_SAL_OUTSTOCK` 380 个）。生成器按「`T_*` 主表优先、字段多者胜」
去重，所以同名对象保留的是真实表单。

## `form_id` 为什么带 ✅

`form_id` 是 BOS 元数据里的对象标识，**与物理表名没有函数关系**。按表名去前缀只能
得到一个候选，而且会错：

| 中文名 | 物理表 | 按表名推 | 实际 `form_id` |
|---|---|---|---|
| 销售订单 | `T_SAL_ORDER` | `SAL_ORDER` ✗ | `SAL_SaleOrder` ✅ |
| 收料通知单 | `T_PUR_RECEIVE` | `PUR_RECEIVE` ✗ | `PUR_ReceiveBill` ✅ |
| 采购订单 | `T_PUR_POORDER` | `PUR_POORDER` ✗ | `PUR_PurchaseOrder` ✅ |
| 直接调拨单 | `T_STK_STKTRANSFERIN` | `STK_STKTRANSFERIN` ✗ | `STK_TransferDirect` ✅ |

所以本目录维护一份**实测覆盖表** `verified_form_ids.json`：对活账套逐个
`query_metadata` 探过、且返回的中文名与对象名一致的值。表里带 `✅` 的就是它们。

刷新办法：

```bash
# 1. 起 MCP server（见 kingdee-k3cloud-mcp）
python3 scripts/probe_form_ids.py                      # 探名，写 verified_form_ids.json
python3 scripts/build_object_dictionary.py resources/*.html
```

没被验证到的对象**保留表名推导值，可以照用**（名称匹配大小写不敏感，例如
`STK_INSTOCK` 能查到 `STK_InStock`），但探不到就该现场 `query_metadata`。

## 系统记账字段没有列出

下列字段在每个对象上都存在、几乎从不用于过滤，已统一从字段清单里剔除
（它们仍在 `query_metadata` 里）：

```text
FCreatorId FCreateDate FModifierId FModifyDate FApproverId FApproveDate
FCancellerId FCancelDate FCancelStatus FForbiderId FForbidDate FForbidStatus
FDocumentStatus FDOCUMENTSTATUS FBIZTYPE FOBJECTTYPEID FMasterId
FISDRAFT FISDELETE FISVALID FCONTROLUNITID FPRESET* FPrintCount FRowId FRowKey
FVersion FLocaleId FSysPreset FIsSysPreset
```

> 注意 `FDocumentStatus` / `FDOCUMENTSTATUS` 也在这个清单里 —— 它们作为**状态键**
> 单独写在每个对象的表头元信息（`日期键` / `状态键`）与 `index.md` 的列上，不在字段
> 明细里重复。

## 重新生成

```bash
# 1. ERP 里做「元数据导出」，把 HTML 放回 resources/
# 2. 探名 + 可查性（需要 MCP server 在跑）→ verified_form_ids / verified_queryable
python3 scripts/probe_form_ids.py
# 3. 实测排序键（需要 MCP server 在跑）→ measured_order_string
python3 scripts/measure_order_string.py
# 4. 生成
python3 scripts/build_object_dictionary.py resources/*.html
```

导出是 UTF-16LE，脚本自动识别。业务域归属在脚本的 `DOMAIN` 字典里 —— 新增 ERP 模块
时在那里加一行，否则会落到 `platform.md`。

### 排序键为什么必须实测

`order_string` 的第二个键（行级键）**没有统一列名**，取决于这张单实际 join 了哪些
实体：`FENTRYID` 一旦 join 到第二张明细表就报 `列名 'FENTRYID' 不明确`，`FROWID`
能扛 join 但基础资料上没有，`FDETAILID` 只在个别单据上存在。所以 `measure_order_string.py`
逐个对象试 `FROWID` → `FENTRYID` → `FDETAILID`，第一个不报错的记下来。

`order_pending.json` 列出**还没测出行级键**的对象（有明细实体、但只拿到头主键）。
补测：

```bash
python3 scripts/measure_order_string.py --only kingdee-k3cloud/references/objects/order_pending.json
python3 scripts/build_object_dictionary.py resources/*.html
```

测不到行级键的对象在 `index.md` 里标 `❗`，字段文件顶部也会警告 —— 标 `⇵` 会误导
读者以为取明细安全。
"""


def _safe_filename(stem: str) -> str:
    """`form_id` 里可能有 `(` / `/` 之类；落盘时换成下划线。"""
    return re.sub(r"[^A-Za-z0-9_.-]", "_", stem)


def collect_records(paths: list[Path]) -> list[dict]:
    """把若干份导出解析成「每个对象一条」的记录表（已按中文名去重）。

    抽成函数是为了让 `probe_form_ids.py` 拿到与生成时**完全相同**的对象集合与候选
    `form_id` —— 探测脚本和生成器各写一套解析逻辑，迟早会漂移。
    """
    forms: list[dict] = []
    for path in paths:
        forms.extend(parse_export(path))
    recs = [r for r in (shape(f) for f in forms) if r]

    # 同名对象在导出里会出现多次：`V_*` 是联查视图（字段数是真实表单的一小部分），
    # 出纳模块还会带上别的模块的引用视图。全局按名称去重，优先 `T_*` 主表。
    best: dict[str, dict] = {}
    for r in recs:
        cur = best.get(r["name"])
        if cur is None or better(r, cur):
            best[r["name"]] = r
    return list(best.values())


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("exports", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("kingdee-k3cloud/references/objects"))
    args = ap.parse_args(argv)

    n_forms = sum(len(parse_export(p)) for p in args.exports)
    recs = collect_records(list(args.exports))
    print(f"parsed {n_forms} forms, {len(recs)} objects", file=sys.stderr)
    for r in recs:
        r["domain"] = DOMAIN.get((r["module"], r["group"]), "platform")
        r["tier"] = tier_of(r)
        r["fname"] = _safe_filename(r["form_id"])

    # fields/<form_id>.md 的文件名在理论上可能撞（同 form_id 不同对象）。
    # 撞了就把业务域拼进去，并在日志里点名 —— 静默覆盖等于丢字段。
    # 注意：拼域之后**仍可能撞**（`KDS_RPT` 有 10 个对象、`ORG_ORGANIZATIONS` 有 4 个
    # 都落在同一域），所以必须循环加序号直到唯一，不能用一次 if。
    seen: set[str] = set()
    collisions = []
    for r in recs:
        if r["tier"] == "cold":
            continue
        base = r["fname"]
        if base in seen:
            base = _safe_filename(f"{r['form_id']}__{r['domain']}")
            n = 2
            while base in seen:
                base = _safe_filename(f"{r['form_id']}__{r['domain']}__{n}")
                n += 1
            collisions.append((r["fname"], r["name"], base))
            r["fname"] = base
        seen.add(r["fname"])
    for stem, name, new in collisions:
        print(f"  field-file collision on {stem}: {name} -> {new}", file=sys.stderr)

    by_domain: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        by_domain[r["domain"]].append(r)

    args.out.mkdir(parents=True, exist_ok=True)
    fields_dir = args.out / "fields"
    fields_dir.mkdir(exist_ok=True)

    written = []
    for domain in sorted(by_domain):
        items = sorted(
            by_domain[domain],
            key=lambda r: (0 if r["tier"] == "hot" else 1 if r["tier"] == "warm" else 2,
                           r["module"], r["group"], r["name"]),
        )
        text = render_domain(domain, items, len(recs))
        (args.out / f"{domain}.md").write_text(text, encoding="utf-8")
        written.append((f"{domain}.md", len(items), len(text)))

    field_files = 0
    field_chars = 0
    for r in recs:
        if r["tier"] == "cold":
            continue
        # 一律用 `fname`（已过防冲突重命名），不要用裸 form_id —— 同名对象会让后写的
        # 那份静默覆盖前一份，索引里的链接就指向了错的单据。
        target = fields_dir / f"{r['fname']}.md"
        r["field_file"] = f"fields/{target.stem}.md"
        text = render_field_file(r)
        target.write_text(text, encoding="utf-8")
        field_files += 1
        field_chars += len(text)

    # 清理上一轮残留：对象改名/降级后旧字段文件会留下来，索引里却已经找不到，
    # 读到就是过期信息。只删本脚本产出的 .md，不碰别的。
    live = {Path(r["field_file"]).name for r in recs if r["tier"] != "cold"}
    for stale in fields_dir.glob("*.md"):
        if stale.name not in live:
            stale.unlink()

    index = render_index(recs, by_domain)
    (args.out / "index.md").write_text(index, encoding="utf-8")
    written.append(("index.md", len(recs), len(index)))
    (args.out / "README.md").write_text(README, encoding="utf-8")
    written.append(("README.md", 0, len(README)))

    total = 0
    for name, n, size in sorted(written, key=lambda x: -x[2]):
        total += size
        print(f"  {name:22s} objects={n:5d} chars={size:7d}", file=sys.stderr)
    print(f"  fields/*.md            files={field_files:5d} chars={field_chars:7d}", file=sys.stderr)
    print(f"total chars {total + field_chars}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
