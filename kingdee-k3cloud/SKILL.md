---
name: kingdee-k3cloud
version: 1.16.0
author: libaoliang, Hermes Agent
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    category: productivity
    tags: [ERP, Kingdee, K3Cloud, 金蝶, Finance, Inventory, MCP]
    homepage: https://github.com/libaoliang34/kingdee-k3cloud-skill
description: '金蝶云星空 ERP (Kingdee K3Cloud) 操作技能, 通过 MCP 工具查询与写入单据. 触发场景: 查销售订单, 采购订单, 库存, 物料, 客户, 供应商, 凭证; 生成经营日报, 周报, 月报; 库存预警, 订单追踪; 销售统计, 净销售, 销售类型, 换货订单排除, 物料四级分类; 导出 CSV/Excel, 透视图分析; 创建, 提交, 审核, 反审核, 删除, 下推单据; 把公司简称或 我司/本公司/母公司/总部/子公司/客户公司 解析成金蝶组织全称; 排查 500, 业务对象不存在, 字段不存在等错误. Keywords: 金蝶, 金蝶云星空, K3Cloud, ERP, 单据, 审核, 提交, 下推, 日报, 客户查询, 库存预警, 简称, 组织全称, 净销售, 销售类型, 换货, 四级分类.'
---

# Kingdee K3Cloud Skill（Hermes Agent 适配版）

Drive Kingdee Cloud Galaxy (金蝶云星空) through the `kingdee-k3cloud-mcp` server's MCP
tools: form metadata discovery, bill queries with paging, and save/submit/audit/push
operations. It documents the API surface and the field-name traps; it does not grant
or bypass the server's own permission model, so every call is still judged by the ERP
user the server authenticates as.

## When to Use

- 查询 销售订单、采购订单、库存、物料、客户、供应商、凭证 等单据。
- 生成 经营日报 / 周报 / 月报、客户查询、库存预警、订单追踪。
- 导出 CSV / Excel，或按 存货类别 / 销售部门 / 业务员 做透视汇总。
- 创建 / 提交 / 审核 / 反审核 / 删除 / 下推（`push_bill`）金蝶单据。
- 排查 500、`业务对象不存在`、字段不存在 这类错误，或验证字段名。
- **用户用公司简称提问**（如“天眼医药”、“爱博烟台”、“德益达美”）—— 先去
  `references/org-structure.md` 把简称换成组织全称，再写过滤条件。
- **用户说“我司”、“本公司”、“我们公司”、“集团”、“母公司”、“总部”、“子公司”、“分公司”** ——
  这些都不是可以直接过滤的字面值，必须先解析成金蝶组织全称：
  我司 / 本公司 / 母公司 / 总部 → 母公司编码 `10`（或当前登录组织）；
  “子公司” → 需要问明是哪家，或按 `10.` 前缀理解为整棵树。
  见 `references/org-structure.md` §六“常见问法 → 该查哪些组织”。
- **用户问“这个主体是全资还是控股”、“属于哪个业务板块”（眼科 / 彩瞳 / 零售 / 骨科 / 海外）**
  —— 股权性质与板块归口**不在单据字段里**，`query_bill_json` 查不到。查
  `references/org-structure.md` §五“持股性质与业务板块”。那里的持股比例是快照，
  只能用来判断业务归口，不能当作当期财务口径。
- **用户说的是客户或供应商的公司简称**（如“××医院”、“××眼镜”）—— 那不是组织，
  要去 `BD_Customer` / `BD_Supplier` 按名称查，**不要**用组织对照表。

不要用于非 ERP 数据，也不要靠猜表单 ID 或字段名 —— `## Procedure` 的顺序之所以存在，
就是因为猜一次要付一轮来回，还常常换来一个 500。

## Prerequisites

An MCP server registered in `mcp_servers` whose tools are exposed as
`mcp__{server}__{tool}` (conventionally `mcp__kingdee__query_bill_json`)。推荐服务端：
[kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp)。
先用一次 `query_bill_json` 探针确认连通，再规划多步工作流。

The server exposes these 15 tools: `query_bill`, `query_bill_json`, `query_bill_all`,
`query_bill_to_file`, `query_bill_range`, `count_bill`, `view_bill`, `query_metadata`,
`save_bill`, `submit_bill`, `audit_bill`, `unaudit_bill`, `delete_bill`,
`execute_operation`, `push_bill`。

Auth is the server's business: a `stdio` server uses its own `.env` integration user;
an HTTP server gates each call by the caller's token roles. When **every** tool returns
`insufficient_role`, that is a credential/role problem — not a field-name problem. See
`references/common-errors.md` before changing anything.

**`insufficient_role` on every call = the token is missing a required role.** The
caller's Keycloak token lacks `client:kingdee-k3cloud-mcp-reader` and/or
`client:kingdee-k3cloud-mcp-writer`. This is a **Keycloak role assignment** issue: an
admin must grant those roles in Keycloak's client scopes/roles.

- Do NOT change field names, form IDs, or retry the same query — it will always fail.
- Do NOT try to bypass the MCP role layer. The role gate is the deployment's access
  control; going around it (direct ERP API calls, other credentials, another transport)
  is a policy violation even when it would technically work. If you believe the gate is
  misconfigured, say so and stop.
- Resolution is exclusively: ask the admin to assign the correct roles, then retry
  after re-authenticating so the token carries the new roles.

## How to Run

There is no CLI — the ERP is reached only through the MCP tools (规则 2：延迟工具必须经
`tool_call` 桥接，不是直接调用)。Read this file, then load
the one reference that matches the task with
`skill_view(name="kingdee-k3cloud", file_path="references/<file>.md")`:

| Task | Reference |
|---|---|
| **任何查询开始前**（条件不清 → 先澄清；**调用前先说明工具与参数**；文件要能交付） | **`references/interaction-rules.md`（必读）** |
| **写报告前**（要一份金蝶多步任务的完整长相？月度分析必填吗？） | **`references/response-format-example.md`（必读）** |
| **销售类口径**（默认已审核 / 用哪个字段 / 净销售怎么算 / 分类怎么筛） | **`references/sales-business-rules.md`（必读）** |
| **过滤条件写了却报「字段不存在」？**（`FilterString` 字符串 vs 数组形式） | **`references/filter-string-forms.md`** |
| First contact with a deployment, custom fields, ID maps | `references/customization-guide.md` |
| Verified / forbidden field names per form | `references/verified-fields.md` |
| **公司简称 → 金蝶组织全称**（用户说“爱博烟台”/“天眼医药”，或说“我司”/“总部”/“子公司”时） | `references/org-structure.md` |
| **组织是全资/控股？属于哪个业务板块（眼科/彩瞳/零售/骨科/海外）？** | `references/org-structure.md` §五 |
| 经营日报 | `references/daily-report-workflow.md` |
| Customer info, birthdays, categories, service specialists, **跨表取客户类别/公司性质做渠道分组** | `references/customer-query-guide.md` |
| 500 errors, 1 MB limit, paging, auth failures | `references/common-errors.md` |
| Sales analysis by customer / salesperson / product | `references/sales-analysis-workflow.md` |
| Inventory overview, warnings, slow-moving stock | `references/inventory-analysis-workflow.md` |
| Order lifecycle tracking, overdue alerts | `references/order-tracking-workflow.md` |
| Weekly / monthly reports, period comparison | `references/periodic-report-workflow.md` |
| Export to CSV/Excel, 透视图 / pivot aggregation | `references/export-and-pivot-workflow.md` |
| **逐单对账**（外部 Excel 单号+金额+数量 vs 金蝶，找不一致单号） | **`references/reconciliation-workflow.md`** |
| **创建 / 提交 / 审核 / 反审核 / 删除 / 下推**（任何写操作之前必读） | `references/write-operations.md` |
| 凭证 / 借贷分录 / 会计期间（`GL_VOUCHER`） | `references/gl-voucher-guide.md` |
| 单据上没有的字段在物料档案上（跨表取值 + 反查，**仅作兜底**） | `references/cross-form-material-lookup.md` |
| 物料编码前缀 → 业务板块归类（按 `FNumber` 分段） | `references/fnum-segment-mapping.md` |
| 本部署私有事实（表单 ID、自定义字段、**四级分类值字典**、导出目录） | `references/deployment-notes.md`（**可选**，本地私有、**不在分发包内**；缺失时跳过，改用 `deployment-notes.example.md` 建立自己的部署笔记） |

Before assuming a field name is absent, grep this skill's reference files for it
(whatever search tool your runtime provides). They contain the field names, mappings and
workflow recipes that the tool schema alone does not.

## 业务硬规则（本技能唯一的业务口径来源）

**回复格式不在这里讲。** `计划块`、`执行块`（`🏃` 行）、`结果块`、最终报告、`MEDIA:`、
消息节律——一律以 `SOUL.md` §2 为准。本文件只规定**金蝶业务口径**与**工具用法**；
与 `SOUL.md` 冲突时格式听 `SOUL.md`，业务口径以本文件为准。

**本技能负责 `SOUL.md` 不覆盖的那一半**：业务口径（`sales-business-rules.md`）、
澄清与交付约束（`references/interaction-rules.md`）、以及**金蝶任务的完整交付范例与
报表分期口径**（`references/response-format-example.md`）。写报告前先看范例那篇，
它把 `SOUL.md` §2.7 的抽象表格落成了金蝶的实际长相。

### 规则 0：一律使用中文

**思考过程、工具调用说明、中间结论、最终回答，全部用中文。**

- 字段名（`FBillNo`）、表单 ID（`SAL_SaleOrder`）、JSON 键名保持原样，**不要翻译**。
- 不要因为系统提示词或工具 schema 是英文就改用英文思考/回答。
- 错误原文可以原样引用，但**解释必须用中文**。
- 本规则约束**你对用户的输出**，不约束本技能文件自身的语言。

**这条最容易失守的地方是「思考过程」**，因为它不可见、没人当场纠正。若改了技能仍是
英文思考，问题不在技能里：思考语言由 `<HERMES_HOME>/SOUL.md`（§1.2）决定。检查该
`SOUL.md` 是否被 `context_file_max_chars` 截断。

### 规则 1：条件不明确，先问，不猜

用户要查任何单据/数据时，只要**时间范围、业务对象、组织部门客户、字段值、口径**
任一项不明确，就**先给选项让用户确认**，再执行。

- 优先用 MCP 工具把**真实候选值**查出来（`ORG_Organizations` / `BD_Department` /
  `BD_Customer` / `query_metadata` 的 `Extends`），而不是空口问"请提供名称"。
- 严禁自行编造或猜测过滤条件、字段值、业务对象。
- 候选为空时如实说查不到，请用户给编码或换关键词。
- 完整规则（判断标准、候选取数方式、展示规则、禁止事项）见
  `references/interaction-rules.md` §一。

### 规则 2：本技能的工具是延迟工具，必须经 `tool_call` 桥接

`mcp__kingdee__*` 这 15 个工具**不在 `tools[]` 里**，只在 `tool_search` 的清单里。
你**以它们的名字发不出 tool_call**——唯一出口是桥接工具 `tool_call`，参数 `calls`
是数组，每项一个 `{name, arguments}`，`arguments` 是 JSON 对象。

**这是本技能异常中断的头号原因。** 正文里写完 `🏃 … mcp__kingdee__count_bill`
之后发现「这个工具名点不出来」，消息就此结束 → 回合终止。**不是做完了，是调用没出口。**

- `🏃` 行里写**业务工具全名**，不是 `tool_call`（它只是运输层）。
- **`🏃` 行数 == `calls` 数组长度。**
- 参数结构不确定时，`tool_describe(names=[…])` 放进**同一批调用**，不要单开一条消息。
- 展示格式（步骤标题怎么排、`🏃` 行怎么包、`结果块` 长什么样）见 `SOUL.md` §2.5–§2.6；
  金蝶的完整范例见 `references/response-format-example.md`。

### 规则 3：文件必须真实可交付

- **路径用工具返回的 `path`，逐字复制，不要自己拼。** 报告里写的文件名必须与返回的
  `path` 完全一致（含大小写与 `_d13` 这类后缀）。
- **报告前核实文件还在。** `MEDIA:` 是给用户点的链接，写之前用一次
  `execute_code` / `terminal` 确认路径存在且大小 > 0：

  ```python
  import pathlib
  for p in ["/…/a1ul_net_q1_2026.csv", "/…/sale_a1ul_2026Q1.ndjson"]:
      f = pathlib.Path(p)
      print(f, f.exists(), f.stat().st_size if f.exists() else 0)
  ```

  **不存在就写「文件已过期，需要重跑导出」**，绝不把失效路径放进 `MEDIA:`。
- **文件写在 MCP server 主机上**；远程部署时如实说明"需运维取回"。
- **落盘目录必须是持久目录。** `KD_EXPORT_DIR` 未配置时服务端会退到
  `/tmp/kingdee-export-*`，该目录**每次重启换名、且可能被系统清理**——交付出去的
  `MEDIA:` 会失效。结果块里要写明实际落盘目录；若在 `/tmp` 下，提醒用户尽快取回。
- 工具只能写 csv / ndjson；要 xlsx 需本地转换并明确告知。
- 文件没生成成功，不许说"已生成"。
- `output_path` **只能是纯文件名**，且同名文件不被覆盖（完整契约见
  `references/interaction-rules.md` §3.1）。
- 交付的**展示格式**（`MEDIA:` 怎么写、放独立行还是表格单元格）见 `SOUL.md` §2.8。
- 交付说明必须带口径（日期字段、状态、组织、是否排除换货）与核实过的行数——
  细节见 `references/interaction-rules.md` §三。

### 规则 4：销售类问题按固定口径执行

| 场景 | 必须遵守 |
|---|---|
| 默认单据状态 | 销售订单 / 退货通知单 / 退货通知单新 = **已审核**（`FDocumentStatus = 'C'`） |
| 日期过滤 | 用**销售日期 `FDate`**，不得用 `FCreateDate` / `FApproveDate` |
| 数量统计 | 用 `FQty` |
| 金额统计 | 用**价税合计（本位币）`FAllAmount_LC`**，不得用 `FAllAmount` / `FAmount` |
| **销售类型** | **统计数量或金额时，在销售单上排除换货：`F_BGP_COMBO <> '2'`**。换货单金额近 0 但数量照算，不过滤会导致销量虚高。**此条件只加在销售单；退货通知单不加 `F_BGP_COMBO` 过滤** |
| 净销售 | 必须查销售订单 + 退货通知单 + 退货通知单新，三者相减；换货只在销售侧排除，两张退货单按 ERP 界面全量取数（用户已确认口径） |
| 产品分类 | 严格按 **四级 → 三级 → 二级 → 一级** 逐级探测；都不命中才回退到**规格型号**、最后**商品名称**，并在结论里声明回退口径 |

> ⚠️ **退货通知单 / 退货通知单新已实测**：表单 ID 分别为 `SAL_RETURNNOTICE` 与
> `BGP_ReturnNotice`，日期 `FDate`、数量 `FQty`、金额 `FAllAmount_LC`、
> 状态 `FDocumentStatus='C'`，金额在 API 中为**正数**（净额需主动相减）。
> 详见 `references/sales-business-rules.md` §五。

### 规则 5：查询口径与分片

0. 🔴 **每个工具的入参名互不相同，传错名字不会报错——参数会被静默丢弃。**
   这是本技能最贵的坑：调用看着成功，实际跑的是全表。

   | 工具 | 日期条件怎么写 | 业务过滤参数名 |
   |---|---|---|
   | `count_bill` | **写进 `filter_string`**，没有 `date_field`/`date_from`/`date_to` | `filter_string` |
   | `query_bill_json` / `query_bill` / `query_bill_all` / `query_bill_to_file` | **写进 `filter_string`** | `filter_string` |
   | `query_bill_range` | `date_field` + `date_from` + `date_to` | **`extra_filter`** |

   **`count_bill` 只接受 `form_id` / `filter_string` / `key_field` 三个参数。**
   传 `extra_filter` 或 `date_from` 给它 → 过滤条件全部消失 → 返回全表行数
   （实测 2026-Q1 全组织全品类 A1UL 查询返回 1,911,748 行，而正确值 14,657）。
   正确写法：

   ```python
   count_bill(form_id="SAL_SaleOrder",
              filter_string="FDocumentStatus = 'C' AND FDate >= '2026-01-01' AND FDate < '2026-04-01' "
                            "AND FSaleOrgId.FNumber IN ('10','10.01') AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1UL' "
                            "AND F_BGP_COMBO <> '2'")
   ```

   **自检：`count_bill` 返回的数字比部署笔记的基线大一个数量级 → 不是数据变了，
   是过滤参数名写错了。** 立刻停下 `tool_describe(names=["count_bill"])` 核对签名，
   不要换着 `date_from` / `extra_filter` 反复重试——每次重试都是同一次全表扫描。

1. **行数用 `count_bill`，字段 / 表单结构用 `query_metadata`。** 这两个是仅有的、
   允许直接返回结构化结果的工具。
2. **查明细（字段值、金额、数量）首选 `query_bill_range` 分片导出到文件，再用代码读文件统计。**
   `query_bill_range` 按日期分片（chunk=week），片内行序稳定、片间不重叠，无 OFFSET 错位。
   把明细拉回对话会撞响应上限并被静默截断。
3. **导出文件的行数（分片 row_count 之和）必须与 `count_bill` 精确值相等**才允许进入下一步；不一致就停在
   当前步骤改条件重取。
3.1 🔴 **`query_bill_to_file` 因 OFFSET 翻页错位导致"重复"和"漏掉"同时发生，不可用于汇总类查询。**
   部署实测：14,657 行导出文件去重 250 行后，数量合计仍比定案基线少 263 片 / 69,444 元。
   漏掉的行不在文件里，事后去重无法恢复。**汇总类查询（净销售、按物料分组、月度汇总）一律用 `query_bill_range(chunk="week")` 分片导出，分片的 `row_count` 之和等于 `count_bill` 精确值即视为完整。**
3.2 `query_bill_range` 按日期分片，每个片内部行序稳定，片与片之间不重叠，**没有 OFFSET 错位**。
   `chunk="week"` 是经验值（3 月 14,657 行分 13 片均正常）。分片导出的 `row_count` 之和必须与
   `count_bill` 精确值逐一相等，否则视为工具层截断。

> 适用场景：**任何需要行级汇总的场景**——净销售、按物料/客户/部门分组、月度汇总。这些场景
> 行数 ≥5000，且聚合结果直接依赖每行数据的准确性。不要依赖导出后校验去重——实测显示，即使
> 行数与 `count_bill` 相等、去重前后行数差为 0，数量合计仍可能偏离基线数百片（OFFSET
> 错位导致重复与漏掉同时发生，互相抵消行数但破坏数据完整性）。

3.3 若 `query_bill_range` 也超时（单片超过 500K 行），则缩小 `chunk` 至 `day` 或更细。
单片 500K 行的硬性限制是 `query_bill_range` 内部的 `max_rows`，非调用方可控。
4. **`filter_string` 多值用 `IN`：** `FSaleOrgId.FNumber IN ('10','10.01')`。
5. **导出文件名带本轮唯一后缀，绝不复用旧文件。** `query_bill_to_file` 不覆盖已有
   文件；一开始就用带时间戳/序号的名字，不要等第一次调用报「文件已存在」再换名。
   旧文件行数可能相同、口径却不同（分类值、组织范围、是否排除换货都可能变过），
   直接复用等于用一份来源不明的数据出报告。
6. **`count_bill` 一次调用就够，不分时间片。** 它已无行数上限，一个单据 + 一组过滤
   条件 = 一次调用。返回 `is_exact: false` 说明值可能偏小，**唯一的补救是缩小过滤
   条件**，绝不按月份或季度重新分片累加。禁止输出「≥N 行」「约 N 行」这类估算。
7. **`query_bill_to_file` 也不需要按时间切片。** 它在服务端自己翻页、流式落盘。
   只有工具**真的返回超时错误**时才缩小范围重试。
8. **`query_bill_to_file` 没有 `order_string` 参数，不要传**（server 固定下发空排序串）。
   翻页重/漏行的风险靠**导出后校验**兜住：按 `(FBillNo, FMaterialId.FNumber, FQty,
   FAllAmount_LC)` 去重，比对去重前后行数与数量合计（见 3.2）。需要业务排序时用
   `query_bill_json` / `query_bill_all` 取数并在代码里排。

**⚠️ 分片是最常被违反的一条。** 三类单据 = 3 个调用，同一条消息里一次并发发出。
这些写法都是错的：

- ❌ `🏃 销售订单 1月` / `🏃 销售订单 2月` / `🏃 销售订单 3月上半月` —— 按月拆片
- ❌ `🏃 SAL_SaleOrder 1月` / `🏃 SAL_RETURNNOTICE 1月` —— 单据 × 月份双重拆片
- ❌ 计划里写「因 3 月忙月需分片」「批次行数过多，拆上下半月」—— 自造限制

正确：一个单据 + 一个时间范围 = 一次调用，整季、整年都不拆。

## Quick Reference

### 返回值契约（先看这一节，再看别的）

15 个工具的返回值**不是同一种形状**。按返回形状分成三类，混着用会写出取错字段的
代码——这是最容易「看起来成功、其实拿到的是别的东西」的地方：

| 返回形状 | 工具 | 怎么读 |
|---|---|---|
| **信封**：`{"rows": [...], "row_count": N, "truncated": bool, "next_start_row"?, "hint"?}` | `query_bill_json` | `rows` 是**对象数组**，键就是 `field_keys` 里的原样字符串（含点号），如 `rows[0]["FCustId.FName"]`。 |
| **信封**：同上，但 `rows` 是**二维数组** | `query_bill` | 只有值、没有键：`rows[0][0]` 是 `field_keys` 的**第 1 个**字段。要按键取值就用 `query_bill_json`，不要用 `query_bill`。 |
| **信封**：`{"rows": [...], "row_count": N, "exhausted": bool, "next_start_row"?, "hint"?}` | `query_bill_all` | 注意是 `exhausted`，不是 `truncated`。 |
| **信封**：`{"estimated_rows": N, "is_exact": bool, "hint"?}` | `count_bill` | 没有行数据，只有计数。 |
| **信封**：`{"path", "row_count", "bytes", "format", "chunks"?}` | `query_bill_to_file` / `query_bill_range`（带 `output_path`） | 没有行数据，数据在文件的 `path` 里。 |
| **信封**：`{"rows", "row_count", "chunks", "exhausted", "truncated_chunks"?, "hint"?}` | `query_bill_range`（不带 `output_path`） | 内联模式；受 1 MB / 50 000 行闸门约束。`exhausted` 的定义就是 `truncated_chunks == 0`，所以看到 `truncated_chunks > 0` 时数据**不完整**，必须按 `hint` 缩小 `chunk` / 日期范围或改落盘。**没有 `next_start_row`**：到顶不是"翻页"而是"改参数重来"。 |
| `{"error": "...", "row_count"?, "chunks"?}` | 任意工具的**参数校验或闸门中止**（非法 `format`、`page_size<=0`、`max_rows<=0`、非法日期、超出内联闸门等） | 键是 `error` 而不是 `rows`。看到 `error` 就说明这次调用没产生完整数据，改参数再试。 |
| **金蝶原始响应，无信封** | `view_bill`、`query_metadata`、`save_bill`、`submit_bill`、`audit_bill`、`unaudit_bill`、`delete_bill`、`execute_operation`、`push_bill` | 原样透传。失败时是 `{"Result": {"ResponseStatus": {"IsSuccess": false, "Errors": [{"Message": "..."}]}}}`，可从 `Result.ResponseStatus.IsSuccess` / `Errors` 判定。**成功时的具体嵌套结构随接口和部署变化**（`View` 的行数据与 `Save` 的实体回执不在同一层）——先真实调用一次、把返回看一遂，再决定取哪个键，不要照抄别的接口的路径。 |

三条由此推出的规则：

1. **只有 5 个工具返回行数据信封**（`query_bill`、`query_bill_json`、`query_bill_all`、
   `query_bill_to_file`、`query_bill_range`）加上 `count_bill` 的计数信封。其余 9 个
   一律是金蝶原始响应——对它们调 `resp["rows"]` 一定拿到 `undefined` / `KeyError`。
2. **`truncated` 和 `exhausted` 是两个不同的键**：`query_bill` / `query_bill_json` 用
   `truncated` + `next_start_row`；`query_bill_all` / `query_bill_range` 用 `exhausted`。
   不要写一个通用的 `if resp["truncated"]` 去处理所有查询工具。
3. **业务错误不是异常**。字段名写错时工具**正常返回**一个
   `{"Result":{"ResponseStatus":{"ErrorCode":500,"MsgCode":9,"Errors":[...]}}}`，
   `rows` 里不会有数据。所以判定"查到了 0 行"之前，先确认这不是一个错误响应。

### 错误形状速查

除金蝶原始响应外，工具还会返回以下几种**自造信封**。它们的共同特征是顶层有一个
`error` 键：

| 形状 | 触发 | 依据（服务端代码） |
|---|---|---|
| `{"error": "authentication_failed", "message", "hint", "original"}` | 金蝶凭据/授权错误（原始文案是误导性的「会话信息已丢失」） | `kdsdk.auth_error_envelope` |
| `{"error": "insufficient_role", "tool", "hint", "required_any_of"}` | Keycloak token 缺角色 | `auth.require_roles` |
| `{"error": "kd_username_missing", "tool", "hint"}` | token 缺 `kd_username` claim | `auth.require_kd_username` |
| `{"error": "只读模式：写入操作已禁用"}` | 服务端 `--mode readonly` / `MCP_MODE=readonly` | `runtime.write_guard` |
| `{"error": "..."}` | 参数校验失败（非法 `format` / `page_size` / `max_rows` / 日期 / 超出内联闸门） | `tools.results.error_response` |

> `--mode readonly` **不会**隐藏写工具：它们仍然出现在工具列表里、仍然可以调用，
> 只是返回上面那条错误。所以「工具列表里有 `save_bill`」不代表这个部署允许写入。

### Core rules

1. **Step the query:** list with `query_bill_json` (few fields) → detail with `view_bill`.
2. **Half-open date ranges:** `FDate >= 'YYYY-MM-DD' AND FDate < 'YYYY-MM-DD+1'`
   （大写 `AND`，用 `>=` / `<`；`ge` / `le` / `#date#` 都会报语法错误）。
3. **`FDate` is the business date; `FCreateDate` is when the record was created.**
   "Opened today" means `FCreateDate`; "dated today" means `FDate`.
4. **Document status:** `Z` 暂存, `A` 创建, `B` 审核中, `C` 已审核, `D` 重新审核.
5. **Bound every query:** pass `top_count`, and treat `truncated: true` as "there is more".
6. **An unsure field means `query_metadata`**, never a trial query.

### Form IDs

| Module | Form | ID |
|---|---|---|
| Base | 物料 / 客户 / 供应商 | `BD_MATERIAL` / `BD_Customer` / `BD_Supplier` |
| Base | 部门 / 员工 / 组织 | `BD_Department` / `BD_Empinfo` / `ORG_Organizations` |
| Sales | 销售订单 / 销售出库单 / 发货通知单 | `SAL_SaleOrder` / `SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` |
| Purchase | 采购订单 / 采购申请单 | `PUR_PurchaseOrder` / `PUR_Requisition` |
| Stock | 采购入库 | `STK_InStock` |
| Stock | 其他入库 / 其他出库 | **not verified on any deployment we tested** — probe with `query_metadata` before use |
| Stock | 库存查询 / 调拨单 | `STK_Inventory` / `STK_TransferDirect` |
| Finance | 凭证 / 收款单 / 付款单 / 应收单 | `GL_VOUCHER` / `AR_receiveBill` / `AP_PAYBILL` / `AR_receivable` |

`sales out` is `SAL_OUTSTOCK`, never `STK_OutStock`. `PUR_ReceiveBill` is not a usable
purchase-receipt form (it either does not exist as a business object or returns nothing);
use `STK_InStock` for 采购入库. 其他入库单 / 其他出库单 have no verified ID on any
deployment we tested — `STK_InStock` and `STK_OutStock` are the common guesses and
`STK_OutStock` has been observed to fail outright. Run `query_metadata` on the candidate
ID (or ask the user) instead of substituting a plausible neighbour, which fails the same
way a nonexistent form does.

应收单 capitalisation varies by deployment: some instances only accept `AR_receivable`
(lowercase `r`) and reject `AR_Receivable`. Confirm with `query_metadata` before use.

Form IDs are **case-sensitive per deployment**: some instances spell 客户 `BD_CUSTOMER`
(all caps) and reject `BD_Customer` as "业务对象不存在". Verify with `query_metadata`
on first contact, and record the result in your own deployment notes (see the template
`references/deployment-notes.example.md`).

### Field naming

- Every field starts with `F`, case-sensitive, camel-humped (`FBillNo`, `FCustId`).
- Lookup attributes take a suffix: `FCustId.FName` (name), `FCustId.FNumber` (code).
- Header fields share every entry row in a flat result, so per-bill totals must be
  de-duplicated by `FBillNo`.
- Custom fields start with `F_` or a company prefix; discover them with `query_metadata`.

### Sizing queries

**唯一原则：按跨度选工具，不按跨度拆查询。** 一个单据 + 一个时间范围 = 一次调用。

| Span | Approach |
|---|---|
| One day | `query_bill_all(max_rows=20000)` — auto-pages, `exhausted: true` means complete. (2000 is too small: daily-report bills alone exceed it, silently truncating.) Avoids multi-round pagination that `top_count=200` triggers when line-item expansion blows rows past the 1 MB limit (a day of 200 bills can produce 500–1000+ expanded rows). |
| One week / one month / quarter / year | **`count_bill` → `query_bill_range(chunk="week")`**。汇总类查询（净销售、按物料分组）用 `query_bill_range` 按周分片，无 OFFSET 错位。仅查询明细列表（不聚合）且 <5000 行时用 `query_bill_to_file`。 |
| Unsure | `count_bill` → branch on `estimated_rows` and `is_exact` |
| **Any large export (≥ 5000 rows, especially when aggregating)** | **汇总类查询（净销售、按物料/客户分组、月度汇总）一律用 `query_bill_range(chunk="week")`**，无 OFFSET 错位。仅查询明细列表（不聚合）用 `query_bill_to_file`。 |
| **Get total record count (any form)** | `count_bill(form_id, filter_string, key_field=...)` — pass the form's real PK. `key_field` defaults to `FID` (bill forms); for `BD_MATERIAL` pass `key_field="FMATERIALID"` or it fails with `元数据中标识为FID的字段不存在`. For `BD_Customer` the PK is `FCUSTID`. |
| **Only after a real 300s timeout** | `query_bill_range(chunk=...)` 也返回超时（极少见），缩小 `chunk` 至 `day`。 |

**⚠️ CRITICAL — `max_rows` trap:** The `query_bill_to_file` tool's `max_rows` parameter
defaults to **500,000** (not 50,000). If you pass `max_rows=50000` (a common mistake),
the export stops at 50K rows **and still reports success** — the response has no
"truncated" flag, so totals can come out 200–300% too low with nothing to warn you.
Always omit `max_rows` (accept the 500K default) or set `max_rows=500000` explicitly.

**`max_rows` scoping.** `query_bill_to_file` bounds that one call. `query_bill_range`
**has no `max_rows` parameter at all** — the server hardcodes 500,000 **per date chunk**
and keeps appending chunks until the range is exhausted, so a range export can legitimately
hold far more than 500K rows. Use `row_count` from the response as the file's real size;
a large `row_count` does **not** mean truncation. The one silent cap left: a *single* chunk
(one month) exceeding 500K rows is cut there, so for forms near that monthly volume narrow
`chunk` to `week`.

**What `count_bill` actually counts.** It probes full PK rows with `TopRowCount=0`, i.e. it
counts every matching base row — the "5000-row cap" described in older notes is gone.
`is_exact: true` is the precise number; `is_exact: false` (rare) means the server applied
some cap, so narrow the filter rather than sharding by month. Because entry-level field
keys expand each bill into its line items, the real row count you will pull can be
several times higher than the base-row probe. Plan capacity from the expanded estimate,
not from `estimated_rows`.

**Expanded-row blow-up**: a single-day bill count of ~2000 can produce 5000–6000+
expanded rows (one per line item), easily exceeding the 1 MB inline budget even when
`is_exact: true`. Always check `truncated` on the first page and plan multi-page or
`query_bill_range` from the start for high-volume forms.

A week-or-longer span, or one that includes today, will exceed the 1 MB inline budget and
land in a spillover file. Go straight to `query_bill_range(..., output_path=...)` instead
of paying for a spillover round trip you then have to unwrap.

### Sales-order default fields

When the user asks about 销售订单 without naming fields, answer with the standard grid, not
an arbitrary three-column subset: 单据类型, 单据编号, 销售日期, 单据状态, 客户, 出库状态,
销售组织, 销售部门, 区域, 销售员, 收货方, 销售方式, 销售类型, then the line items 商品编码, 商品名称,
规格型号, 存货类别, 销售单位, 数量, 单价, 含税单价, 税率%, 税额, 金额, 价税合计,
税额（本位币）, 金额（本位币）, 价税合计（本位币）, 分类.

The `field_keys` for all 29 are pinned in `references/verified-fields.md` §销售订单默认
29 列网格, which also marks which columns are deployment-specific custom fields. For
another deployment, resolve every caption through `query_metadata(form_id)` first.

**Aggregation overrides the grid.** When the request is to 汇总 / 分析 / 排名 / 趋势 / 对比,
return the computed result (totals, group-by rows, the comparison), not the raw 29-column
dump: query only the columns the computation needs, aggregate in code, and state the basis
(date range, status filter, de-duplication) alongside the numbers.

**Export and pivot.** "写入 csv / excel" or "透视图 / 按X分析Y" on 销售订单 is a pinned
recipe, not an improvisation: export directory, `format="csv"`, header rename to the 29
captions, and the Excel-pivot layout (行=存货类别, 列=销售部门, 值=求和:数量, subtotal
rows) all live in `references/export-and-pivot-workflow.md`. Load it before the first
tool call; the MCP tools write csv/ndjson only, never `.xlsx`.

## Procedure

> **贯穿全程的三条**（每一步都要做，不是只在开头做一次）：
>
> 1. **全程中文** —— 思考、说明、结论都用中文（规则 0）。**思考也要中文**，
>    第一句就用中文起头。
> 2. **开工前先给计划块** —— 多步任务先列「几步 / 每步什么工具 / 怎么算」，
>    用户看过再动手（规则 1）；格式与消息节律见 `SOUL.md` §2.3–§2.4。
> 3. **每一步先写 `执行块`（`N️⃣` 标题 + `🏃` 行）、再发调用、再补一句中文小结** —— 展示格式见 `SOUL.md`
>    §2.5–§2.6；金蝶工具是延迟工具，调用必须经 `tool_call` 桥接（规则 2）。
>    **不要只写 `Used 2 tools` / `Reading tool details` 这类无信息量的过场。**
>    结果块里的业务信息（行数 / `is_exact` / 完整性）见
>    `references/interaction-rules.md` §二。

0. **Clarify before you query.** Check every condition the answer depends on — 时间范围、
   业务对象（哪张单据）、组织/部门/客户、口径（含税?本位币?扣不扣退货?）。
   任何一项缺失或不确定，**先给用户真实候选项让他选**，不要开工。
   销售类问题同时读 `references/sales-business-rules.md` 确认默认口径。
   见 `references/interaction-rules.md` §一。
1. **Confirm the form.** Pick the ID from the table above; if the deployment may differ,
   run `query_metadata(form_id)` and read the keys from the result. If
   `references/deployment-notes.md` exists (it is a local-only, optional file), check it
   first — verified per-deployment facts belong there. **If it is absent, continue
   normally**; a missing file is expected, not an error.
   - **提到任何分类名（`A1-UV`、`AT1BH`、`NOR定制片`、`离焦镜` …）时，先查这个文件
     的「四级分类值字典」。** 本部署的分类值既有编码也有中文名，**不能从字面形态
     判断**——`A1-UV` 看起来像产品代号，实际是四级分类值
     `手术产品/人工晶状体/非球面晶体/A1-UV`。字典命中就直接用，不要重新推断，
     更不要改成 `FMaterialId.FName like` 去查物料名称。
2. **Decide the shape of the answer.** A list/detail question gets the column grid; a
   汇总/分析/排名/趋势/对比 question gets the computed result and its basis. Do not ship 29
   columns when the question asked for a number.
3. **Estimate.** For spans over a week call `count_bill(form_id, filter_string)`.
   It now probes with `TopRowCount=0` (no 5000-row cap): **one form + one date range =
   one call, no matter how long the span.** Do NOT shard by month. `is_exact: true`
   means the number is the exact base-row count. `is_exact: false` is rare now; if you
   see it, narrow the *filter* (e.g. an `FDocumentId` range), never re-shard by month and
   sum. Entry-field expansion still makes the exported row count larger than the probe —
   plan capacity from the expanded estimate.
4. **Fetch.** Under 2000 rows and only a handful of fields:
   `query_bill_json` with explicit `field_keys` and `top_count`. Anything larger —
   **汇总类查询（净销售、按物料/客户/部门分组、月度汇总）用 `query_bill_range(chunk="week")`**，
   业务过滤写进 `extra_filter`，日期字段写进 `date_field`/`date_from`/`date_to`。**
   一个单据 + 一个时间范围 = 一次调用**，不分片。`query_bill_range` 按日期分片，
   每个片内部行序稳定、片间不重叠，**没有 OFFSET 错位**。只有查询明细列表（不聚合）
   且 <5000 行时才用 `query_bill_to_file`。**即使 `query_bill_to_file` 不报超时，
   汇总类查询也不要用它**——实测 OFFSET 翻页会导致重复行与漏行同时发生，去重前后
   行数可能一致但数量合计偏离基线（本部署 2026-Q1 A1UL：导出 14,657 行，
   汇总数量 133,607 片，定案基线 133,610 片，差 3 片）。
   如果 `query_bill_range` 超时，缩小 `chunk` 至 `day`。
   如果 `query_bill_range` 也超时（单片超 500K 行），缩小 `chunk` 至更细。
5. **Follow truncation.** `truncated: true` carries `next_start_row` — continue from
   there, or narrow the range. `exhausted: false` on the bulk tools means the same thing.
6. **Drill down.** `view_bill(form_id, number=...)` for one bill's full structure.
7. **Act.** Load `references/write-operations.md` first — the 7 write tools need a
   template from `view_bill` and a status check before you touch them. Then
   `save_bill` → `submit_bill` → `audit_bill`（`numbers` 或 `ids`，均为逗号分隔字符串）；
   `push_bill` 下推；`execute_operation` 跑命名操作（禁用/反禁用）。
8. **Deliver.** Aggregate in code, present the final report exactly as `SOUL.md`
   §2.7 defines it (统计口径 / 执行结果 / 验证情况 / 遗留问题 / 生成文件表格),
   and write anything over ~20 rows to a file instead of dumping it into the
   conversation. **金蝶报表的必填分期口径（跨度 ≥ 2 个月必填月度分析）
   与一份完整范例见 `references/response-format-example.md`。** Business-side content the
   report must carry:
   - 口径说明（日期字段、状态过滤、统计字段、是否扣退货）—— 规则 4；
   - 每个导出文件的行数、真实 `path`，以及落盘目录（`interaction-rules.md` §三）；
   - `MEDIA:` 只写工具返回的绝对路径，绝不伪造或自行拼接（`SOUL.md` §2.8）。

## Pitfalls

- **`tool_call` 报 `'calls' is not valid JSON` 时，是参数形状错，不是桥不可用。**
  Kingdee MCP 工具是延迟工具，**只能**经 `tool_call` 调用（规则 2）；改成"直接列出
  `mcp__kingdee__xxx` 调用"会被 Hermes 拒绝，提示 `is not a known tool name`。
  报错的实际来源是 `calls` 这个数组被写成了非法 JSON——最常见是把
  `arguments.filter_string` 里的单引号或括号手工拼进了字符串、或把中文引号当分隔符。
  正确形状（`arguments` 必须是**对象**，不是字符串）：

  ```text
  tool_call(calls=[
    {"name": "mcp__kingdee__count_bill", "arguments": {"form_id": "SAL_SaleOrder", "filter_string": "..."}},
    {"name": "mcp__kingdee__count_bill", "arguments": {"form_id": "SAL_RETURNNOTICE", "filter_string": "..."}}
  ])
  ```

  **一步内的多个调用必须放进同一次 `tool_call` 的 `calls` 数组并发发出**（`SOUL.md`
  §2.2）——3 条 `🏃` = 1 次 `tool_call` 带 3 条 `calls`，不要拆成 3 轮。
- **`query_bill_to_file` 静默失败：`row_count: 0` 且「查询中途遇到错误」= 某个 `field_keys` 中的自定义字段不存在。** 自定义字段（如 `FEntrySelfBGP*`）不在元数据中可见，写进 `field_keys` 后服务端查询出错但写入 0 行。**不要换文件名重试——直接去掉自定义字段，改用 `query_bill_all(max_rows=5000)` 兜底。** 标准恢复流程：① `query_bill_to_file` 返回 `row_count: 0` + 错误 → 检查 `field_keys` 是否含自定义字段；② 去掉所有非标准字段（只保留 `FBillNo, FDate, FQty, FAllAmount_LC, FMaterialId.FNumber, FMaterialId.FName` 等基础字段）；③ 用 `query_bill_all` 重新查询；④ 超出 1 MB 内联预算时保存为 spillover，用 `read_mcp_result.py` 或自写解析代码处理。这比反复换 `output_path` 重试高效得多。
- **`execute_code` 的 Python 环境只有 stdlib，没有 `pandas`/`numpy`。** `execute_code` 使用 Hermes 内置的独立 interpreter，不加载项目 venv。导入 `import pandas` 或 `import numpy` 一律报 `ModuleNotFoundError`。**替代方案：**
  1. 聚合/汇总用 stdlib：`json` + `csv` + `collections.defaultdict` 手写 group-by（见下方代码模板）。
  2. 需要 `pandas` 时，用 `terminal()` 命令运行脚本（`python <script.py>`），它使用项目 venv 的 Python，有完整的三方库。
  3. `read_mcp_result.py` 是 **CLI 脚本**，不是可导入的模块。用 `terminal('python scripts/read_mcp_result.py <file>')` 调用，不要用 `from ... import read_mcp_result`。

  ```python
  # ✅ execute_code 内使用 stdlib 做 group-by
  from collections import defaultdict
  totals = defaultdict(lambda: {'qty': 0, 'amount': 0.0})
  for row in rows:
      key = row['FMaterialId.FNumber']
      totals[key]['qty'] += row['FQty']
      totals[key]['amount'] += row['FAllAmount_LC']
  ```

- **`count_bill` 必须传对主键。** 默认 `key_field="FID"`，只有单据类表单成立。基础资料
  的主键不同：`BD_MATERIAL` 是 `FMATERIALID`、`BD_Customer` 是 `FCUSTID`，不传就报
  `元数据中标识为FID的字段不存在`（Error 500）。**正确写法：**
  `count_bill(form_id="BD_MATERIAL", filter_string="…", key_field="FMATERIALID")`。
- **公司简称不是组织全称。** 用户说公司简称时，金蝶里存的是**工商登记全称**（括号
  常为全角）。拿简称直接去 `FSaleOrgId.FName = '<简称>'` 过滤会返回 **0 行且不报错**，
  与“这个月真没数据”无法区分。先查 `references/org-structure.md` 对照表换成全称，
  再写 `=` 精确匹配；表里没有的主体，先用 `query_bill_json` 在
  `ORG_Organizations` 上搜一次。同名前缀多主体（某品牌开 20+ 家同名分公司）时
  **必须问清城市**，不要拿前缀去 `like`。
- **`FSOURCESYSTEM` ≠ 单据类型。** 来源系统（枚举值）和单据类型是两个独立维度：
  同一来源系统下可能混着多种单据类型（例如主单和它的退款单），按来源系统过滤出的
  集合不等于用户说的"某类单据"。要匹配 UI 的「单据类型 = X」时，先查 `BOS_BillType`
  的 `FName` 拿到 `FNumber`，再用 `FBillTypeID.FNumber = '<number>'` 过滤。
- **业务日期用 `FDate`，不是 `FApproveDate`。** 用户说"11月1号以后"指的是业务日期 `FDate`；
  `FApproveDate` 是审核日期，`FCreateDate` 是创建日期。三个字段语义不同、数值不同，混用
 会导致结果偏差（差几条甚至更多）。
- **字段名/引用/弹性字段类坑一律看 `references/verified-fields.md` §十一、§十二。**
  本节不再重组一遍，避免两处漂移。那里涵盖：`元数据中标识为X的字段不存在`、
  元数据声明与实际表不一致、辅助资料 `.FDataValue`、`FMaterialId.FCategoryID` 直接
  返回显示名、弹性字段 `FAuxPropId.FF100001.FName`、`FUnitID` 大小写、`null` ≠ 键错、
  可用量不可信、`STK_Inventory` 无 `FNumber`、跨表单客户字段差异、物料 ID 区间不可靠。
  字段不确定 → `query_metadata`，不要猜。
- **`view_bill` / `query_metadata` return the raw Kingdee response, not an envelope.**
  There is no `rows` key, and no `truncated` / `row_count`. The payload sits under
  `Result` — but **its exact nesting differs between `View` and `QueryBusinessInfo`, and
  between deployments**. Read one real response before indexing into it; do not assume
  a path copied from another tool. Failure always carries
  `Result.ResponseStatus.IsSuccess: false` plus `Errors[].Message`, which is the reliable
  signal at any nesting depth.
- **`order_string` 只存在于 `query_bill` / `query_bill_json` / `query_bill_all`。**
  `query_bill_to_file` 与 `query_bill_range` 的签名里**都没有这个参数**（server 固定
  下发空排序串），传了会被忽略或报参数错。因此落盘导出无法控制行序，唯一可靠的判据
  是导出后按 `(FBillNo, FMaterialId.FNumber, FQty, FAllAmount_LC)` 去重再比对行数与
  数量合计（规则 5 第 3.2 条）。主键名因表单而异：`SAL_SaleOrder` 是 `FID`，
  `BD_MATERIAL` 是 `FMATERIALID`，写错直接 500。
- **销售金额一律用 `FAllAmount_LC`（本位币、行级），数量用 `FQty`，日期用 `FDate`；
  口径与符号规则见 `references/sales-business-rules.md` §一–§四。** 金额按行级直接
  求和，只有表头级字段才按 `FBillNo` 去重。
- **`FilterString` 有字符串和数组两种形式，能力不同。** 数组形式
  （`[{FieldName,Compare,Value,Logic}]`）**不展开自定义引用属性**：`FMaterialId.FName`、
  `FMaterialId.FCategoryID`、`FMaterialId.F_BGP_TEXT_BCN*` 全部报
  `参数FilterString，第N行字段X不存在!`（MsgCode=11）。字符串形式
  （`"A = 'x' AND B = 'y'"`）没有这个缺口。**按分类过滤时一律用字符串形式**；
  MCP 的 `filter_string` 参数本身就是字符串，天然走这条。判据与完整对照见
  `references/filter-string-forms.md`。
- **四级分类在单据明细上直接可用，不必先查物料档案。** 写
  `FMaterialId.F_BGP_TEXT_BCN` / `_BCN2` / `_BCN3` / `_BCN4` 既能取值也能过滤，已在
  `SAL_SaleOrder` / `SAL_RETURNNOTICE` / `BGP_ReturnNotice` / `SAL_OUTSTOCK` 实测通过。
  两阶段（先导物料编号再交集）只在 ERP 端尚未关联该单据时才需要。
- **一级/二级/三级/四级分类，一律使用 `FMaterialId.` 前缀，禁止使用裸名。**
  裸名（`F_BGP_TEXT_BCN*` 不带前缀）**不是短写法**，它走另一条解析路径（单据表 →
  隐式关联进来的 `BD_MATERIAL` 物理列），能否成功取决于 `FieldKeys` 里是否出现
  `FMaterialId.*`。实测：`FieldKeys` 含 `FMaterialId.*` 时裸 `BCN2`/`BCN4` 能用，
  去掉后全部报「列名无效」；而三级分类在两条路径下名字不同（裸名要
  `F_BGP_TEXT_BCN_S0H3`，前缀要 `F_BGP_TEXT_BCN3`），**混写必然踩坑**。
  统一写 `FMaterialId.F_BGP_TEXT_BCN`/`_BCN2`/`_BCN3`/`_BCN4`，四级同名、无需记例外。
  完整实测见 `references/filter-string-forms.md` §五。
- **不要用 `F_<PRE>_BaseProperty_xxx` 这类「基础资料属性」物理列过滤分类。**
  它们后缀随机、按单据不同、不能跨单据复用，且 `QueryBusinessInfo` 与 `View` 都
  不返回，只能从 BOS 设计器或单据列表页 F12 才能看到。分类只需要
  `FMaterialId.F_BGP_TEXT_BCN*` 一种写法。
- **统计销量/金额必须在销售单上排除换货订单（`F_BGP_COMBO <> '2'`）。** 换货订单金额近 0
  但数量照常计入。本部署 2026-11 实测：换货单贡献 9,374 件数量、仅 19,542.50 金额
  （5,079 行里 5,031 行金额为 0）。**不要**改用 `FAllAmount_LC = 0` 来排除——那会
  连带剔除 4,966 行正常订单。
  **排除仅限销售单**：退货通知单（`SAL_RETURNNOTICE` / `BGP_ReturnNotice`）不要加
  `F_BGP_COMBO` 条件——换货/备货退货行同样是真实退货入库，ERP 界面退货合计包含它们；
  退货侧过滤会比界面少行、被用户指「数对不上」（实测少 11 行换货退货 = 18 片、金额 0）。
- **分类名按 四级 → 三级 → 二级 → 一级 逐级探测，别跳级。** 只有四级都没命中
  才回退到 `FSpecification like`（规格型号）、最后 `FName like`（商品名称），且
  必须声明回退口径。实测 `A1-UV`：四级分类 471 个物料，规格型号 703 个（**含包装袋、
  标签盒**），商品名称 200 个 —— 混用会得到差好几倍的答案。
  另外 8 个值跨级同名（`医用冷敷贴`=二/三/四级、`动物晶体`=三/四级 等），
  遇到时要取各级命中的并集，不要只取最高优先级那级。
- **分类字段的 `=` 与 `like` 大小写不敏感，不用手工转换。** `a1-uv` / `A1-Uv`
  都等同 `A1-UV`；但**首尾空格会失败**，用户输入先 `strip()`。
- **按存货类别查销售：两阶段模式。** 类别下物料可能成千上万，无法用 `IN (...)` 传物料ID列表。正确做法：① 用 `query_bill_to_file` 导出该 `FCategoryID` 下的 `FMATERIALID` 列表（`field_keys="FMATERIALID"`，`max_rows` 用默认值）；② 导出销售订单明细文件；③ 在 Python 中用 `set` 交集交叉，汇总 `FQty` 和 `FAllAmount_LC`。不要尝试一次性 `IN` 几千个 ID — Kingdee API 会截断或超时。实现细节见 `cross-form-material-lookup.md`。
- **不要靠猜字段名或表单 ID 开局。** 不确定就 `query_metadata`；具体字段级陷阱
  （哪些键会 500、哪些字段名因表单而异）见 `references/verified-fields.md` §十一。
- **导出前未检查文件名已存在 → 浪费数轮 MCP 往返。** `query_bill_to_file` 不允许覆盖已有文件，传入已存在的文件名直接返回 `File exists` 错误并终止。**对策：** 在发起导出调用前，先用 `ls` 检查导出目录；若文件名已存在，一开始就加上日期/时间戳后缀（如 `_20261213`）。不要等 MCP 返回报错后再换名重试——每次换名重试都是一次完整的 MCP 往返（最长 300s），直接带新文件名发送即可省下数轮来回。
- **`SAL_SaleOrder` queries with entry-level fields return expanded line items.**
  Querying with `FMaterialId`, `FTaxPrice`, `FQty` on the header form `SAL_SaleOrder`
  works — it returns one row per line item, not one per order. No separate `query_bill`
  on an entry form is needed.
- **`output_path` 只能是纯文件名**（无目录、无盘符、无通配符），落点由服务端 `KD_EXPORT_DIR`
  或实例私有临时目录决定，同名不覆盖。完整契约（为何不能传路径、文件在 server 主机上、
  未配置 `KD_EXPORT_DIR` 时去哪找）见 §规则 3 与 `interaction-rules.md` §三。
- **`query_bill_range` 的过滤参数叫 `extra_filter`，不是 `filter_string`。** 传错名字
  不会报错——多出来的 `filter_string` 被忽略，工具只按日期分片取数，于是分类/组织/
  状态条件全部**静默失效**，返回该日期范围内的全量数据。**应对：汇总类查询用 `query_bill_range(chunk="week")`，业务条件写进 `extra_filter`**（服务端以
  `(extra_filter) AND <日期条件>` 拼接），并用一次小样本反向对照确认它真的生效
  （见 `filter-string-forms.md` §六）。仅不聚合的明细列表查询可用 `query_bill_to_file`，但汇总类查询不要用。
- **`max_rows` 默认 500,000，不要传 `50000`。** 传 `50000` 会在 5 万行截断且**仍报告
  成功**，总额低 200–300% 却没任何标记。完整解释与 `query_bill_range` 的差异见
  §Sizing queries 的 `max_rows` 两段。
- **`query_bill_to_file` 的 MCP 调用超时 ≠ 导出失败。** 大查询报
  `MCP call timed out after 300.0s` 时，服务端很可能已把文件完整写入导出目录。
  先 `ls -la` 导出目录核对目标文件的 mtime 与行数，完整就直接读文件，
  不要盲目重跑（全表级导出重跑一次又是几分钟）。
- **内联结果过 800KB 会变成 spillover 文件，而且可能不可解析。** 格式：第 1 行就是
  payload 本体，空行之后是 `<mcp-result-metadata>` 块（`structuredContent.result`
  把 payload 重复成一个 JSON **字符串**）；整文件不是合法 JSON。用
  `python scripts/read_mcp_result.py <file> --pretty` 解包，不要手写。
  **当文件 > 800KB 且截断点恰好落在一个引号上时，这个脚本和 `raw_decode()` 都会
  失败** —— 此时改用括号计数（从 `"rows"` 起扫 `[` / `]` 深度、跳过字符串内部）
  截出边界再解析。库存类查询（如 `STK_Inventory FBaseQty < 50`）很容易碰到；**首选
  还是避开内联**：用 `query_bill_to_file` 落盘，或缩小过滤（`FBaseQty = 0`）。
- **`query_bill_range` has no `format` argument.** `output_path` output is always ndjson
  (one JSON object per line, no outer array); only `query_bill_to_file` accepts
  `format="csv"`. Chunks are date-disjoint, so no cross-chunk de-duplication is needed.
- **`row_count: 0` 要先排除字段名问题。** 空结果和被丢弃的结果在响应里长得一样；
  先回头核 `field_keys` 是否写了本表单不存在的键（→ `verified-fields.md`），再下
  “确实没数据”的结论。
- **`insufficient_role` on every call is auth, not schema** — the token is missing a
  Keycloak role. Do not start rewriting field names, and do not try to bypass the role
  gate. See `references/common-errors.md` → 错误3 / 错误8.
- **Client- and transport-layer failures are a different diagnosis.** Tool-name-not-found,
  "Server returned an error response", 401 from `/mcp`, and missing-env-var crashes all
  mean the call never reached the ERP. They are catalogued in
  `references/common-errors.md` §错误9 — do not respond to them by changing form IDs or
  field names.

## Verification

Before reporting success:

- **全程中文**：思考、工具说明、结论都是中文；字段名/表单 ID 保持原文不翻译。
- **每次调用前都说过**：本次每个 MCP 调用，都在调用**之前**用中文说明了这一步
  做什么、为什么做，而不是只留一句 `Used N tools`。工具名与参数不写进正文。
- **每次调用后都小结过**：每个工具调用后都有一句中文结果反馈
  （"✅ 查到 N 行" / "⚠️ truncated=true，还有数据"），没有"跑完不说话"的步骤。
- **多步任务先给过计划**：开工前列出了「几步 / 每步什么工具 / 怎么算」；
  中途换方案时写明了"计划调整"。
- **条件都有来源**：时间范围、业务对象、组织/部门/客户，每一项要么是用户给的，
  要么是用户从候选项里选的 —— 没有任何一项是我猜的。
- **调用都有留痕**：本次用到的每个 MCP 工具，都能在回答里找到它的入参和关键返回。
- **字段都经确认**：每个用到的字段，要么在 `verified-fields.md` 标为已实测，要么本次
  用 `query_metadata` 确认过。⚠️ 标记为"需验证"的字段不得直接使用。
- **口径都写明了**：日期字段、状态过滤、统计字段、是否扣退货、是否排除换货。
- **销售金额用对了字段**：统计金额用的是 `FAllAmount_LC`（本位币），不是
  `FAllAmount` / `FAmount`；数量用 `FQty`；日期用 `FDate`。
- **行级/表头级没搞混**：金额字段是行级就直加，表头级才去重 —— 见
  `sales-business-rules.md` §2.4。
- **净销售走了三个源**：给"净销售额"时必须真的查两张退货单
  （`SAL_RETURNNOTICE` + `BGP_ReturnNotice`），金额为正数需主动相减。
- **分类层级已确认**：按分类过滤前，已确认它是存货类别 / 业务分类 / 四级分类 / 名称
  关键词中的哪一种。**用户报的分类值先查 `deployment-notes.md` 的分类值字典**，
  不得因其“看起来像产品代号”就当成物料名称。
- **销售侧换货已排除**：销售类单据过滤串里有 `F_BGP_COMBO <> '2'`；两张退货通知单取全量、
  不带该条件（用户按 ERP 界面退货合计对账）。
- **分类探测按顺序走了**：四级 → 三级 → 二级 → 一级；若降级到了规格型号或
  商品名称，回答里已声明“不是分类口径”。
- **分类字段带了前缀**：单据上的分类字段一律 `FMaterialId.F_BGP_TEXT_BCN*`，
  没有使用裸名。
- **汇总查询用 `query_bill_range` 而非 `query_bill_to_file`**：`
   `query_bill_to_file` 无排序参数，OFFSET 翻页会同时产生重复行和漏行，导致聚合结果偏差。
   即使导出行数与 `count_bill` 一致、去重前后行数差为 0，数量合计仍可能偏离基线。
   汇总场景一律用 `query_bill_range(chunk="week")`，日期分片间无重叠。
   - **文件是真实的**：路径来自工具返回，行数来自 `row_count`，没有伪造链接。
- Row counts reconcile: header distinct `FBillNo` count versus the entry-row aggregation,
  and any shortfall is stated rather than silently dropped.
- Money totals use the correct level (entry-level rows summed, header-level values
  de-duplicated by `FBillNo`), and 已审核 filters (`FDocumentStatus = 'C'`) are applied
  where the question implies them.
- Any partial result (truncated chunk, expired token mid-pagination) is labelled partial,
  with what is missing and how to fetch it.

## 大数据量查询流程（跨周/跨月/跨年）

> 🔴 **汇总类查询首选 `query_bill_range`。** 一个单据 + 一个时间范围 = 一次调用。
> `query_bill_range(chunk="week")` 按周分片，片内行序稳定、片间不重叠，无 OFFSET 错位。
> `query_bill_to_file` 因 OFFSET 翻页错位导致"重复"和"漏掉"同时发生，**不可用于汇总类查询**。
> 仅查询明细列表（不聚合）且 <5000 行时用 `query_bill_to_file`。

### 首选：`query_bill_range` 分片导出（汇总类查询）

```python
# 汇总类查询（净销售、按物料分组）：按周分片，一个时间范围一次调用
result = query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FSaleOrgId.FNumber,FMaterialId.FNumber,FMaterialId.FName,FQty,FAllAmount_LC",
    date_field="FDate",
    date_from="2026-01-01",
    date_to="2026-04-01",
    chunk="week",
    extra_filter="FDocumentStatus = 'C' AND FSaleOrgId.FNumber IN ('10','10.01') AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1UL' AND F_BGP_COMBO <> '2'",
    output_path="sale_a1ul_2026Q1.ndjson"
)
# 返回 chunks=13 即 13 个周片，row_count 之和 = count_bill 精确值
```

> ⚠️ **注意**：`query_bill_range` 的业务过滤条件写在 `extra_filter`（不是 `filter_string`），
> 服务端以 `(extra_filter) AND <日期条件>` 拼接。`output_path` 只填文件名，不传路径。

### 兜底：`query_bill_to_file`（仅不聚合的明细列表查询）

> ⚠️ **仅用于不聚合的明细列表查询**，如导出原始明细给用户下载。
> `query_bill_to_file` 有 OFFSET 翻页错位风险（见 SKILL.md 规则 5），**汇总类查询不要用它**。

```python
# 仅用于明细列表（不聚合）：<5000 行时可用
result = query_bill_to_file(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FCustId.FName,FAllAmount",
    filter_string="FDocumentStatus = 'C' AND FDate >= '2026-01-01' AND FDate < '2026-04-01'",
    output_path="sale_list_2026Q1.ndjson"
)
```

#### 跨季度（≤ 9 个月）— 单次 `query_bill_range`

落盘约定自 **MCP 1.4.2** 起收紧（1.4.1 及更早版本允许传绝对路径）：
`output_path` 只填**文件名**，不接受目录，也不覆盖已有文件；重名时换一个文件名。
服务保存到管理员配置的 `KD_EXPORT_DIR`，未配置时使用本实例的独立系统临时目录。
始终读取返回的绝对 `path`，不要自行拼接保存路径；远程部署的路径属于服务器。
从 MCP 1.4.1 及更早版本升级时，把原路径的目录配置为 `KD_EXPORT_DIR`，调用只保留
文件名。

```python
import json

# 跨季度查询：单次 query_bill_range 即可，chunk="week"
result = json.loads(query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FSaleOrgId.FNumber,FMaterialId.FNumber,FQty,FAllAmount_LC",
    date_field="FDate",
    date_from="2025-01-01",
    date_to="2026-01-01",
    chunk="week",
    extra_filter="FDocumentStatus = 'C' AND FSaleOrgId.FNumber IN ('10','10.01') AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1UL'",
    output_path="sales_2025.ndjson"
))
if "error" in result:
    raise RuntimeError(result["error"])
# 用工具返回的 path，不要自己拼路径（它在服务端主机上）
```

> `output_path` is a **plain filename** (`sales_2025.ndjson`) — a path containing `/` is
> rejected as `导出参数非法`, and an existing file is never overwritten. The server decides
> where it lands: `KD_EXPORT_DIR` when configured, otherwise this instance's private temp
> dir. Export is never disabled by a missing `KD_EXPORT_DIR`. The file lives on the
> **server host** — read the returned `path`, never reconstruct it yourself.

#### 跨年 / 全年 — 按季度分批并行（每次 3-4 个月）

```python
# 跨年查询：按季度分批，每批 3-4 个月并行
quarters = [
    ("2025-01-01", "2025-04-01", "sales_2025_q1.ndjson"),
    ("2025-04-01", "2025-07-01", "sales_2025_q2.ndjson"),
    ("2025-07-01", "2025-10-01", "sales_2025_q3.ndjson"),
    ("2025-10-01", "2026-01-01", "sales_2025_q4.ndjson"),
]
# 用 tool_call 一次桥接，每批 3-4 个 query_bill_range，chunk="week"
```

### 兜底翻页（仅在 bulk 工具不可用时）

`query_bill_all` / `query_bill_to_file` / `query_bill_range` 在服务端 ≥ 1.2.0 均可用，
正常情况下不需要手写翻页。只有当它们是单次调用也拿不完的场合（例如必须人工分页探针），
才用下面这段：

```python
start = 0
while True:
    result = query_bill_json(form_id, field_keys,
                              filter_string="FDate >= '2025-03-01' AND FDate < '2025-04-01'",
                              top_count=2000, start_row=start)
    # result["rows"] → 本页数据
    if not result["truncated"]:
        break
    start = result["next_start_row"]
```

> 跨度与工具选择见上方英文 `### Sizing queries` 表（唯一口径）。本文不再重复维护
> 一份跨度表，以免两处分叉。

## 常用操作速查

### 查询元数据（验证字段名）
```
query_metadata(form_id="SAL_SaleOrder")
```
从返回结果中提取：`Key` = 可用字段名，`MustInput=1` = 必填字段，`IsViewVisible=false` = 已废弃/隐藏字段，`Extends` = 枚举合法值。

### 查询列表
```
query_bill_json(form_id="SAL_SaleOrder", field_keys="FBillNo,FDate,FCustId.FName,FDocumentStatus", filter_string="FDate >= '2026-03-01' AND FDate < '2026-03-02'", top_count=50)
```

### 查看单据详情
```
view_bill(form_id="SAL_SaleOrder", number="XSDD2602000001")  # 替换为实际单号
```
也可以按内码查：`view_bill(form_id="SAL_SaleOrder", bill_id="100001")`。
参数名是 `bill_id`，不是 `id`。

### 写操作：先用 view_bill 拿模板，再写

7 个写工具的完整骨架（含只读模式、部分失败、payload 构造、回查验证）见
`references/write-operations.md`。**写任何单据之前先读它**。这里只留三条不能忘的：

1. **必填字段来自 `query_metadata` 的 `MustInput=1`**，不是记忆里的字段名；
   构造 payload 的模板来自 `view_bill` 看一张现有单据。
2. **全局只读开关不会隐藏写工具**：`--mode readonly` 下写工具照样能调用，只会返回
   `{"error": "只读模式：写入操作已禁用"}`。
3. **写入成功必须回查**：`view_bill` 确认单据存在、状态正确、关键金额没被静默丢弃。

```
save_bill(form_id="SAL_SaleOrder", model_data='{"FBillTypeID":{"FNumber":"..."}, ...}')
submit_bill(form_id="SAL_SaleOrder", numbers="XSDD001,XSDD002")
audit_bill(form_id="SAL_SaleOrder", numbers="XSDD001,XSDD002")
```

## 换部署前的首次探索

通用事实在本技能里；**每个部署自己的**单号前缀、仓库名、自定义字段、内部客户排除
规则、分类值字典，一律走 `references/customization-guide.md` 的探索流程，然后写进
自己的 `references/deployment-notes.md`（模板见 `deployment-notes.example.md`）。

不要让这个文件重新长出一份"部署配置清单"——两份必然漂移，而且初学者会照抄作者环境
的字段名。
