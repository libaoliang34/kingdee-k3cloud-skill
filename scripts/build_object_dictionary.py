#!/usr/bin/env python3
"""Build the object dictionary under `kingdee-k3cloud/references/objects/`.

Inputs are the HTML files produced by the ERP's 元数据导出 action (UTF-16LE): one
`<h4><a name='1.2.3'>` heading per form, one `<h4>` per entity, `<h5>字段</h5>` plus a
`<table>` per field list, `<h5>概述</h5>` carrying 表名称 / ORM实体名.

Why generate anything when `query_metadata(form_id)` is authoritative for a single
form — because it needs a `form_id` you already have.  The questions this account
keeps asking instead are cross-cutting:

* 这个业务域到底有哪些对象？（委外申请单、其他应收单…）
* 这张中文名的单据对应哪张物理表 / 哪个 ORM 名？（≈ the form id, in most cases）
* 日期键是 `FDate` 还是 `FDATE`？

That last one is not cosmetic. In the 2026-12 export, 524 objects use
`FDocumentStatus` and 20 use `FDOCUMENTSTATUS`; 120 use `FDate` and 34 use `FDATE`.
应收单 / 应付单 / 收款单 / 付款单 / 增值税发票 are on the all-caps side.  Guessing
wrong is a 500 — and a 0-row result from a wrong guess looks exactly like "no data".

Output layout.  Two levels, because `skill_view` loads a whole file into context:

    objects/README.md         how to use / regenerate; what this is NOT
    objects/forms.md          every form → table → ORM → date/status key (one index)
    objects/<domain>.md       per-domain: only the *hot* forms' business fields

Design rules applied here (keep them if you edit):

* one index, no duplication — table/date/status for **every** object lives only in
  `forms.md`; domain files add the field keys that index does not carry.
* `V_*` views are never preferred over the `T_*` base table of the same name; the
  export contains both (e.g. 销售订单 appears as a 7-field view inside 出纳管理).
* boilerplate (creator/approver/cancel/print…) is dropped, mentioned once in README.
* fields are ranked, not truncated arbitrarily: title keywords first, then a cap.

Usage:
    python3 scripts/build_object_dictionary.py resources/*.html

If two ERP modules collide on a name, the `T_*` table with more fields wins.
"""

from __future__ import annotations

import argparse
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
    ent = {"name": name, "table": "", "orm": "", "fields": []}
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
        elif head == "字段":
            for row in rows[1:]:
                if len(row) >= 5 and not row[0].startswith("标题"):
                    ent["fields"].append({"title": row[0], "key": row[1], "type": row[4]})
    return ent


# --- classification ----------------------------------------------------------

# `_L` 多语言、`_LK` 关联关系、`_O` 选项扩展、`_P` 引用片段 —— 都不是查询入口。
INTERNAL_SUFFIX = re.compile(r"_(L|LK|O|P)$")

# 每张单都有的系统记账字段。逐个列出只会淹没真正有用的键，所以在 README 里说明一次。
BOILERPLATE = re.compile(
    r"^(F(Creator|CreateDate|Modifier|ModifyDate|Approver|ApproveDate|APPROVER|"
    r"APPROVEDATE|Auditor|AuditDate|Cancell?er|CancelDate|CancelStatus|Forbider|"
    r"ForbidDate|ForbidStatus|DocumentStatus|DOCUMENTSTATUS)|FBIZTYPE|"
    r"FOBJECTTYPEID|FMasterId|FISDRAFT|FISDELETE|FISVALID|FCONTROLUNITID|"
    r"FPRESET\w*|FPrintCount|FRowId|FRowKey|FVersion|FLocaleId|FSysPreset|"
    r"FIsSysPreset)$"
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
}

# 标题命中即视为配置/日志类；这类对象日常不查，不进字段清单。
COLD_TITLE = re.compile(
    r"(日志|记录表|模板|视图|方案|设置|配置|映射|关系表|关系|后台|镜像|运算|队列|"
    r"注册|参数|条件|规则|模型|统计表|分析表|快捷|控件|工具栏|过滤|排序|"
    r"授权|权限|用户|角色|岗位|任务|消息|通知|转换规则|字段|"
    r"预留|快照|缓存|临时|备份|历史|归档|校验|检查|巡检|向导|元素|节点|菜单|"
    r"首页|布局|主页|皮肤|主题|图标|多语言|翻译|字典|枚举|列表|选择|帮助|说明)"
)

# 会被真正查询/展示的业务字段标题。没命中的只报个数，不逐条列出。
HOT_TITLE = re.compile(
    r"(编号|日期|状态|名称|编码|简称|规格|型号|类别|分类|分组|类型|方式|"
    r"组织|部门|客户|供应商|往来|物料|商品|仓库|库位|批号|批次|单位|币别|本位币|"
    r"数量|单价|金额|税额|税率|价税|应收|应付|实收|实付|收款|付款|核销|余额|成本|"
    r"负责人|业务员|销售员|采购员|备注|预计|交期|交货|开工|完工|"
    r"来源|销售|采购|生产|申请|领用|入库|出库|退货|折扣|费用|项目|科目|账户)"
)

# 这几个基础资料即使没有 FBillNo 也要给详细字段：跨模块到处都引用它们。
HOT_MASTERDATA = {"物料", "客户", "供应商", "组织机构", "部门", "员工"}

DATE_KEYS = ("FDATE", "FBIZDATE", "FDOCUMENTDATE")
STATUS_KEYS = ("FDOCUMENTSTATUS", "FSTATUS", "FCLOSESTATUS")

# 每个常查对象在域文件里最多列多少个业务字段。超过就只报剩余个数 —— 猜不到
# 的字段名，`query_metadata` 一次就够，不需要在这里穷举。
MAX_HOT_FIELDS = 30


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


def candidate_form_id(table: str) -> str:
    """表名去掉 `T_` / `V_` / `t_` 前缀，作为 `form_id` 的候选写法。

    这是**候选**，不是结论：`form_id` 由 BOS 元数据决定、大小写敏感，而表名不携带
    这个信息（本账套 `T_AR_RECEIVABLE` 对应的 form_id 是 `AR_receivable`，小写 r）。
    用法是先按候选 `query_metadata` 验一次，报「业务对象不存在」时再调大小写。
    """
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
        "form_id": candidate_form_id(head["table"]),
        "orm": head.get("orm", ""),
        "date": key_of(head_keys, DATE_KEYS),
        "status": key_of(head_keys, STATUS_KEYS),
        "entities": ents,
        "nfields": len(keys),
        "nhead": len(head_keys),
    }


def tier_of(rec: dict) -> str:
    if rec["name"] in HOT_MASTERDATA:
        return "hot"
    if rec["kind"] == "单据" and not COLD_TITLE.search(rec["name"]):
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

def rank_fields(ent: dict) -> tuple[list[dict], int]:
    fields = [f for f in ent["fields"] if not BOILERPLATE.match(f["key"])]
    biz = [f for f in fields if HOT_TITLE.search(f["title"])]
    return biz[:MAX_HOT_FIELDS], len(fields) - len(biz[:MAX_HOT_FIELDS])


def render_hot(rec: dict, out: list[str]) -> None:
    out.append(f"### {rec['name']}")
    out.append("")
    meta = [f"`{rec['form_id']}`"]
    if rec["date"]:
        meta.append(f"日期 `{rec['date']}`")
    if rec["status"]:
        meta.append(f"状态 `{rec['status']}`")
    if rec["kind"] == "单据":
        meta.append("编号 `FBillNo`")
    out.append(" · ".join(meta))
    out.append("")
    for ent in rec["entities"][:2]:  # 头 + 第一个单据体足够定位，其余按需查元数据
        picked, rest = rank_fields(ent)
        if not picked:
            continue
        out.append(f"**{ent['name']}** `{ent['table']}`")
        out.append("")
        out.append("| 标识 | 标题 |")
        out.append("|---|---|")
        for f in picked:
            out.append(f"| `{f['key']}` | {f['title']} |")
        if rest:
            out.append("")
            out.append(f"…其余 {rest} 个字段（技术/自定义/配置类）用 `query_metadata` 取。")
        out.append("")


DOMAIN_PREAMBLE = """# 对象字典 · {title}

> **本文件是什么**：本域对象的 `form_id` 候选、日期/状态键、常用字段标识。
> 生成自 ERP 元数据导出，**不要手工编辑**；重新生成见 `objects/README.md`。
>
> **本文件不是权威字段清单。** 键是否存在、枚举值是什么，一律以
> `query_metadata(form_id)` 为准；哪些键会 500、哪些会静默返错数，见
> `../shared/field-reference.md`；该用哪个字段统计，见 `../rules/`。
>
> **`form_id` 候选 ≠ `form_id`。** 候选是表名去掉 `T_`/`V_` 前缀，而 `form_id` 由
> BOS 元数据决定、大小写敏感。先按候选 `query_metadata`，报「业务对象不存在」时
> 再调大小写。
>
> **日期/状态列的拼法在本账套不统一**（`FDate` 与 `FDATE` 并存、按模块分片）。
> 照抄本表的拼法，不要按习惯补全；写错就是 500，而写错的 0 行结果与「确实没数据」
> 长得一模一样。
"""

DOMAIN_TAIL = """
## 本域其余对象

不在常查清单（配置 / 日志 / 明细视图 / 联查视图），字段按需 `query_metadata`：

{names}
"""


def render_domain(stem: str, items: list[dict]) -> str:
    hot = [r for r in items if r["tier"] == "hot"]
    rest = [r for r in items if r["tier"] != "hot"]
    out = [DOMAIN_PREAMBLE.format(title=TITLES.get(stem, stem)).rstrip(), ""]
    out.append(f"本域 {len(items)} 个对象：常查 {len(hot)} · 其余 {len(rest)}。")
    out += ["", "## 对象一览", "",
            "| 对象 | `form_id` 候选 | 类型 | 日期 | 状态 |",
            "|---|---|---|---|---|"]
    for r in items:
        out.append(
            f"| {r['name']} | `{r['form_id']}` | {r['kind']} | "
            f"{r['date'] or '—'} | {r['status'] or '—'} |"
        )
    if hot:
        out += ["", "## 常查对象字段速查", ""]
        for rec in hot:
            render_hot(rec, out)
    else:
        out += ["", "（本域没有常查对象。）", ""]
    if rest:
        names = "、".join(r["name"] for r in rest)
        out.append(DOMAIN_TAIL.format(names=names).strip())
        out.append("")
    return "\n".join(out).rstrip() + "\n"


README = """# 对象字典（本账套）

> **本目录是什么。** 从 ERP「元数据导出」解析出来的对象索引：本域有哪些对象、
> 各自的 `form_id` 候选、日期键、状态键、常用字段标识。
>
> **本目录不是什么。** 不是权威字段清单，也不是口径来源。
>
> | 想知道 | 去哪里 |
> |---|---|
> | 某个 `form_id` 有哪些键、哪些必填、枚举值是什么 | `query_metadata(form_id)`（唯一权威） |
> | 哪些键会 500、哪些会静默返错数 | `../shared/field-reference.md` |
> | 该用哪个字段统计、扣不扣退货 | `../rules/sales-business-rules.md` |
> | 参数怎么传、分片怎么分 | `../shared/large-query-strategy.md` |
>
> **为什么还要它。** `query_metadata` 要先有 `form_id` 才问得动。用户说「查一下
> 其他应收单」时，从零开始的成本是「猜 form_id → 报业务对象不存在 → 再猜」。
> 这张表把这一步变成一次查表。
>
> 更要紧的是**日期/状态键的拼法在本账套不统一**，而且日期键与状态键是两条独立的
> 轴 —— 不能从一个推另一个：

| 组合 | 典型对象 |
|---|---|
| `FDATE` + `FDOCUMENTSTATUS` | 应付单、收款单、付款单、付款申请单、收付款退款单、增值税发票 |
| `FDATE` + `FDocumentStatus` | **应收单**、其他应收单、其他应付单、月末发出商品单、现金存取/转账单 |
| `FDate` + `FDOCUMENTSTATUS` | 内部应收清理单、坏账损失单、应收核销单、调汇单 |
| `FDate` + `FDocumentStatus` | 销售、生产、费用、库存、总账凭证（多数） |

> 最常见的错误是以为「应收类一律全大写」：应收单日期是 `FDATE`，但状态是
> `FDocumentStatus`。写错就是 500；而写错导致的 0 行结果，看起来和「确实没数据」
> 一模一样。
>
> **私有内容。** 本目录由 `scripts/build_object_dictionary.py` 从账套元数据导出生成，
> 已在 `.gitignore` 与 `scripts/package_skill.sh` 的排除清单里：里面是本账套的真实
> 表名与自定义单据，不进版本库、也不进 `.skill` 分发包。

## 文件

一个 ERP 二级模块一个文件，**各自独立**（不共享索引表，加载一个文件即可自足）：

| 文件 | 覆盖 |
|---|---|
| `production-mgmt.md` | 生产管理：生产订单、领料、入库、汇报、退料、补料、齐套 |
| `production-plan.md` | 计划管理：计划订单、MRP、预测、组织间需求 |
| `finance-ar.md` | 应收款管理：应收单、其他应收单、坏账、核销、对账 |
| `finance-ap.md` | 应付款管理 + 内部往来协同：应付单、暂估、付款申请 |
| `cashier.md` | 出纳 / 资金 / 网银：收付款单、结算、票据、银企直连 |
| `finance-gl.md` | 总账 / 报表 / 合并报表 / 会计平台 / 电子凭证池 |
| `expense.md` | 费用管理 + 人人报销：报销单、申请单、借款单 |
| `tax.md` | 税务管理 / 发票管理 / 纳税申报 |
| `cost.md` | 存货核算 / 产品成本核算 / 标准成本分析 |
| `asset.md` | 固定资产 / 租赁资产 / 人人资产 |
| `crm.md` | 客户 / 商机 / 合同 / 服务 + 经营分析 |
| `basedata.md` | 基础资料 / 组织管理：物料、客户、供应商、部门、组织 |
| `platform.md` | 系统管理 / 集成平台 / BOS / 移动与消息平台 |

## 怎么用

```text
用户：查一下这个月其他应收单
 1. 不知道 form_id → 打开 objects/finance-ar.md，在「对象一览」里找到「其他应收单」
    → form_id 候选 AR_OTHERRECABLE · 日期 FDATE · 状态 FDocumentStatus
 2. 把大小写照抄下来（最容易跳过、也最贵的一步）
 3. query_metadata(<候选>) 确认键真实存在；报「业务对象不存在」时再调大小写
 4. 再写 filter_string
```

**`form_id` 候选 ≠ `form_id`。** 候选是「表名去掉 `T_`/`V_` 前缀」，而 `form_id` 由
BOS 元数据决定、大小写敏感。本账套已知的反例：`T_AR_RECEIVABLE` 对应
`AR_receivable`（小写 `r`），大写写法报业务对象不存在。

**不要**把本目录的字段清单当成「已验证可用」。它是元数据声明，物理表可能缺列
（见 `../shared/field-reference.md` §十二）；第一次用某张单据时仍要 `query_metadata`。

**字段没列全是有意的。** 每个常查对象只列业务含义明确的约 30 个字段；剩余的自定义
字段（`F_BGP_*` / `F_KDF_*` / `F_PAEZ_*` 这类前缀）各账套不同，只能现场发现。
系统记账字段（创建人、审核人、作废状态、打印次数、预设字段…）在每个对象上都有、
几乎从不用于过滤，已统一从清单里剔除：

```text
FCreatorId FCreateDate FModifierId FModifyDate FApproverId FApproveDate
FCancellerId FCancelDate FCancelStatus FForbiderId FForbidDate FForbidStatus
FDocumentStatus FDOCUMENTSTATUS FBIZTYPE FOBJECTTYPEID FMasterId
FISDRAFT FISDELETE FISVALID FCONTROLUNITID FPRESET* FPrintCount FRowId FRowKey
FVersion FLocaleId FSysPreset FIsSysPreset
```

## 重新生成

```bash
# 1. ERP 里做「元数据导出」，把 HTML 放回 resources/
python3 scripts/build_object_dictionary.py resources/*.html
```

导出是 UTF-16LE，脚本自动识别。业务域归属在脚本的 `DOMAIN` 字典里 —— 新增 ERP 模块
时在那里加一行，否则会落到 `platform.md`。
"""


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("exports", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("kingdee-k3cloud/references/objects"))
    args = ap.parse_args(argv)

    forms: list[dict] = []
    for path in args.exports:
        forms.extend(parse_export(path))
    recs = [r for r in (shape(f) for f in forms) if r]
    print(f"parsed {len(forms)} forms, {len(recs)} with queryable tables", file=sys.stderr)

    # 同名对象在导出里会出现多次：`V_*` 是联查视图（字段数是真实表单的一小部分），
    # 出纳模块还会带上别的模块的引用视图。全局按名称去重，优先 `T_*` 主表。
    best: dict[str, dict] = {}
    for r in recs:
        cur = best.get(r["name"])
        if cur is None or better(r, cur):
            best[r["name"]] = r
    recs = list(best.values())
    for r in recs:
        r["domain"] = DOMAIN.get((r["module"], r["group"]), "platform")
        r["tier"] = tier_of(r)

    by_domain: dict[str, list[dict]] = defaultdict(list)
    for r in recs:
        by_domain[r["domain"]].append(r)

    args.out.mkdir(parents=True, exist_ok=True)
    written = []
    for domain in sorted(by_domain):
        items = sorted(
            by_domain[domain],
            key=lambda r: (0 if r["tier"] == "hot" else 1, r["module"], r["group"], r["name"]),
        )
        text = render_domain(domain, items)
        (args.out / f"{domain}.md").write_text(text, encoding="utf-8")
        written.append((f"{domain}.md", len(items), len(text)))

    (args.out / "README.md").write_text(README, encoding="utf-8")
    written.append(("README.md", 0, len(README)))

    total = 0
    for name, n, size in sorted(written, key=lambda x: -x[2]):
        total += size
        print(f"  {name:22s} objects={n:5d} chars={size:7d}", file=sys.stderr)
    print(f"total chars {total}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
