---
name: kingdee-k3cloud
version: 1.19.0
author: libaoliang, Hermes Agent
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    category: productivity
    tags: [ERP, Kingdee, K3Cloud, 金蝶, Finance, Inventory, MCP, 销售订单, 采购订单, 库存, 物料, 客户, 供应商, 凭证, 日报, 月报, 库存预警, 订单追踪, 净销售, 换货, 四级分类, 透视, 下推, 审核, 组织简称]
    homepage: https://github.com/libaoliang34/kingdee-k3cloud-skill
description: 通过 MCP 工具查询与写入金蝶云星空 ERP 单据、报表与导出。
---

# Kingdee K3Cloud Skill（Hermes Agent 适配版）

Drive Kingdee Cloud Galaxy (金蝶云星空) through the `kingdee-k3cloud-mcp` server's MCP
tools: form metadata discovery, bill queries with paging, and save/submit/audit/push
operations. It documents the API surface and the field-name traps; it does not grant
or bypass the server's own permission model, so every call is still judged by the ERP
user the server authenticates as.

> **本文件只做三件事：** 路由到正确的参考文件、给出**业务硬规则**、列出**最容易
> 失守的坑**。详细内容一律在 `references/` 里，按职责各归一处，同一判据不写两份。

## When to Use

- 查询 销售订单、采购订单、库存、物料、客户、供应商、凭证 等单据。
- 生成 经营日报 / 周报 / 月报、客户查询、库存预警、订单追踪。
- 导出 CSV / Excel，或按 存货类别 / 销售部门 / 业务员 做透视汇总。
- 创建 / 提交 / 审核 / 反审核 / 删除 / 下推（`push_bill`）金蝶单据。
- 排查 500、`业务对象不存在`、字段不存在 这类错误，或验证字段名。
- **用户用公司简称提问**（如“天眼医药”、“爱博烟台”、“德益达美”）—— 先去
  `references/org-structure.md` 把简称换成组织全称，再写过滤条件。
- **用户说“我司”、“本公司”、“我们公司”、“集团”、“母公司”、“总部”、“子公司”、“分公司”** ——
  这些都不是可以直接过滤的字面值，必须先解析成金蝶组织全称。
  我司 / 本公司 / 母公司 / 总部 → 母公司编码 `10`（或当前登录组织）；
  **“子公司” / “分公司” → 必须先问明是哪一家**（`10.` 树下 200+ 家，前缀 `like`
  会漏掉几十家）。见 `references/org-structure.md` §六。
- **用户问“这个主体是全资还是控股”、“属于哪个业务板块”** —— 股权性质与板块归口
  **不在单据字段里**。查 `references/org-structure.md` §五。那里的持股比例是快照，
  只能用来判断业务归口，不能当作当期财务口径。
- **用户说的是客户或供应商的公司简称**（如“××医院”、“××眼镜”）—— 那不是组织，
  要去 `BD_Customer` / `BD_Supplier` 按名称查（`references/customer-query-guide.md`），
  **不要**用组织对照表。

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
`insufficient_role`, that is a credential/role problem — not a field-name problem.

**`insufficient_role` on every call = the token is missing a required role.** The
caller's Keycloak token lacks the deployment's read and/or write role. This is a
**Keycloak role assignment** issue: an admin must grant those roles.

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

### 路由表

| 任务 | 参考文件 |
|---|---|
| **任何查询开始前**（条件不明 → 先澄清） | **`clarification-rules.md`（必读）** |
| **执行块/结果块里该写什么**（完整性、失败、文件交付） | **`delivery-rules.md`（必读）** |
| **写报告前**（完整交付范例 + 月度分析必填口径） | **`report-example.md`（必读）** |
| **销售类口径**（默认已审核 / 用哪个字段 / 净销售 / 换货） | **`sales-business-rules.md`（必读）** |
| **大跨度查询**（选哪个工具 / 分片 / 导出后怎么校验完整性） | **`large-query-strategy.md`（必读）** |
| **工具返回值怎么读 / 怎么判完整 / 错误信封** | **`mcp-result-contract.md`** |
| **过滤条件写法的两种形式**（字符串 vs 数组） | `filter-string-forms.md` |
| 字段是否可用、禁用清单、命名陷阱 | `field-reference.md` |
| 分类体系（四级/三级/二级/一级）与探测顺序 | `sales-business-rules.md` §六 |
| **公司简称 → 组织全称**；“我司”/“总部”/“子公司” | `org-structure.md` |
| 组织是全资/控股？属于哪个业务板块 | `org-structure.md` §五 |
| 经营日报 | `daily-report-workflow.md` |
| 销售分析（按客户/业务员/产品） | `sales-analysis-workflow.md` |
| 周期性报表（周报/月报/对比/Top N） | `periodic-report-workflow.md` |
| 库存总览 / 预警 / 呆滞 / 单物料 | `inventory-analysis-workflow.md` |
| 订单全生命周期追踪 | `order-tracking-workflow.md` |
| 导出 CSV/Excel、透视分析 | `export-and-pivot-workflow.md` |
| **逐单对账**（外部 Excel vs 金蝶） | `reconciliation-workflow.md` |
| 客户档案查询、生日、客户类别分组 | `customer-query-guide.md` |
| **写操作**（save/submit/audit/unaudit/delete/push/命名操作） | `write-operations.md`（**任何写操作前必读**） |
| 凭证 / 借贷分录 / 会计期间（`GL_VOUCHER`） | `gl-voucher-guide.md` |
| 跨表取物料属性（**仅**在单据未关联分类时兜底） | `material-attribute-join.md` |
| 物料编码前缀 → 产品线归类 | `material-code-segments.md` |
| 报错原文 → 根因 → 下一步 | `common-errors.md` |
| 首次接入**新账套**（自定义字段/表单 ID/单号规律怎么探） | `account-facts.md`「待记录」章节 + `field-reference.md` |
| **本账套事实库**（表单 ID 大小写、分类值字典、基线数字、私有路径） | `account-facts.md`（**可选**，本地私有、**不在分发包内**；缺失时跳过，按需新建） |

Before assuming a field name is absent, grep this skill's reference files for it
(whatever search tool your runtime provides). They contain the field names, mappings and
workflow recipes that the tool schema alone does not.

## 业务硬规则（本技能唯一的业务口径来源）

**回复格式不在这里讲。** `计划块`、`执行块`（`🏃` 行）、`结果块`、最终报告、`MEDIA:`、
消息节律——一律以 `SOUL.md` §2 为准。本文件只规定**金蝶业务口径**与**工具用法**；
与 `SOUL.md` 冲突时格式听 `SOUL.md`，业务口径以本文件与 `sales-business-rules.md` 为准。

### 规则 0：一律使用中文

**思考过程、工具调用说明、中间结论、最终回答，全部用中文。**

- 字段名（`FBillNo`）、表单 ID（`SAL_SaleOrder`）、JSON 键名保持原样，**不要翻译**。
- 错误原文可以原样引用，但**解释必须用中文**。
- 本规则约束**你对用户的输出**，不约束本技能文件自身的语言。

**这条最容易失守的地方是「思考过程」**，因为它不可见、没人当场纠正。若改了技能仍是
英文思考，问题不在技能里：思考语言由 `<HERMES_HOME>/SOUL.md`（§1.2）决定。检查该
`SOUL.md` 是否被 `context_file_max_chars` 截断。

### 规则 1：条件不明确，先问，不猜

用户要查任何单据/数据时，只要**时间范围、业务对象、组织部门客户、字段值、口径**
任一项不明确，就**先给选项让用户确认**，再执行。

- 优先用 MCP 工具把**真实候选值**查出来，而不是空口问"请提供名称"。
- 严禁自行编造或猜测过滤条件、字段值、业务对象。
- 候选为空时如实说查不到，请用户给编码或换关键词。
- 完整规则（判断标准、候选取数方式、展示规则、禁止事项）见
  `references/clarification-rules.md` §一。

### 规则 2：本技能的工具是延迟工具，必须经 `tool_call` 桥接

`mcp__kingdee__*` 这 15 个工具**不在 `tools[]` 里**，只在 `tool_search` 的清单里。
你**以它们的名字发不出 tool_call**——唯一出口是桥接工具 `tool_call`，参数 `calls`
是数组，每项一个 `{name, arguments}`，`arguments` 是 **JSON 对象**。

**这是本技能异常中断的头号原因。** 正文里写完 `🏃 … mcp__kingdee__count_bill`
之后发现「这个工具名点不出来」，消息就此结束 → 回合终止。**不是做完了，是调用没出口。**

- `🏃` 行里写**业务工具全名**，不是 `tool_call`（它只是运输层）。
- **`🏃` 行数 == `calls` 数组长度。**
- **一步内互不依赖的多个调用，全部放进同一次 `tool_call` 的 `calls` 数组并发发出**
  （3 条 `🏃` = 1 次 `tool_call` 带 3 条 `calls`，不要拆成 3 轮）。
- 只有**后一步依赖前一步结果**时才拆成多轮；单批过长（约 >1200 字符或 3 个以上长参数
  调用）时分两批。
- 参数结构不确定时，`tool_describe(names=[…])` 放进**同一批调用**，不要单开一条消息。
- 展示格式（步骤标题怎么排、`🏃` 行怎么包、`结果块` 长什么样）见 `SOUL.md` §2.5–§2.6；
  金蝶的完整范例见 `references/report-example.md`。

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
  `delivery-rules.md` §3.1）。
- 交付的**展示格式**（`MEDIA:` 怎么写、放独立行还是表格单元格）见 `SOUL.md` §2.8。
- 交付说明必须带口径（日期字段、状态、组织、是否排除换货）与核实过的行数。

### 规则 4：销售类问题按固定口径执行

| 场景 | 必须遵守 |
|---|---|
| 默认单据状态 | 销售订单 / 退货通知单 / 退货通知单新 = **已审核**（`FDocumentStatus = 'C'`） |
| 日期过滤 | 用**销售日期 `FDate`**，不得用 `FCreateDate` / `FApproveDate` |
| 数量统计 | 用 `FQty` |
| **金额统计** | **三项一起报，缺一不可**：价税合计 `FAllAmount_LC` + 不含税 `FAmount_LC` + 税额 `FTaxAmount_LC`（均行级·本位币，直接求和）。销售口看价税合计，财务口看不含税，税额兼作校验项 |
| **金额核对** | 🔴 **汇总后必须跑 `mcp-result-contract.md` §3.4 的三项校验**（逐行恒等式 + 汇总恒等式 + 同批行），**全过才能给用户结论**。结果里必须写出核对结果 |
| **销售类型** | **统计数量或金额时，在销售单上排除换货：`F_BGP_COMBO <> '2'`**。换货单金额近 0 但数量照算，不过滤会导致销量虚高。**此条件只加在销售单；退货通知单不加 `F_BGP_COMBO` 过滤** |
| 净销售 | 必须查销售订单 + 退货通知单 + 退货通知单新，三者相减；换货只在销售侧排除，两张退货单按 ERP 界面全量取数（用户已确认口径）。**金额三项各自相减**，减完仍满足 `净价税 = 净不含税 + 净税额` |
| 产品分类 | 严格按 **四级 → 三级 → 二级 → 一级** 逐级探测；都不命中才回退到**规格型号**、最后**商品名称**，并在结论里声明回退口径 |

> 两张退货通知单的表单 ID 为 `SAL_RETURNNOTICE` 与 `BGP_ReturnNotice`，日期 `FDate`、
> 数量 `FQty`、三项金额与销售订单**完全同名**、状态 `FDocumentStatus='C'`，金额在 API 中为
> **正数**（净额需主动相减）。完整规则见 `references/sales-business-rules.md`，
> 金额字段矩阵（含原币、表头级两套）见 `references/field-reference.md` §十三。
>
> **三金额适用范围是全部单据，不只是销售类。** 采购订单、采购入库单、发货通知单
> 用**完全相同**的字段名；应收单 `AR_receivable` 用另一套（不带后缀=本位币）；
> 收款单/付款单**没有三金额结构**（不含税与税额恒为 0），只报总额。
> 查任何单据的金额前先看 `field-reference.md` §十三 对应小节。

### 规则 5：查询、分片与完整性

完整策略见 `references/large-query-strategy.md`，返回值与完整性判据见
`references/mcp-result-contract.md`。**必须记住的五条：**

0. 🔴 **每个工具的入参名互不相同，传错名字不会报错——参数会被静默丢弃。**
   这是本技能最贵的坑：调用看着成功，实际跑的是全表。

   | 工具 | 日期条件怎么写 | 业务过滤参数名 |
   |---|---|---|
   | `count_bill` | **写进 `filter_string`**，没有 `date_field`/`date_from`/`date_to` | `filter_string` |
   | `query_bill_json` / `query_bill` / `query_bill_all` / `query_bill_to_file` | **写进 `filter_string`** | `filter_string` |
   | `query_bill_range` | `date_field` + `date_from` + `date_to` | **`extra_filter`** |

   **`count_bill` 只接受 `form_id` / `filter_string` / `key_field` 三个参数。**
   传 `extra_filter` 或 `date_from` 给它 → 过滤条件全部消失 → 返回全表行数
   （实测本部署 2026-Q1 全组织全品类 A1UL 查询返回 1,911,748 行，正确值 14,657）。

   **自检：`count_bill` 返回的数字比 `account-facts.md` 的基线大一个数量级 → 不是数据变了，
   是过滤参数名写错了。** 立刻停下 `tool_describe(names=["count_bill"])` 核对签名，
   不要换着 `date_from` / `extra_filter` 反复重试——每次重试都是同一次全表扫描。

1. **行数用 `count_bill`，字段/表单结构用 `query_metadata`。** 这两个是仅有的、
   允许直接返回结构化结果的工具。
2. **汇总类查询（净销售、按物料/客户/部门分组、月度汇总）一律用
   `query_bill_range(chunk="week")`**，业务条件写进 `extra_filter`。一个单据 + 一个
   时间范围 = 一次调用，整季整年都不拆。
3. **`query_bill_to_file` 只用于"不聚合的明细列表 / 逐单对账 / 必须 csv"**，不用它做
   汇总。两者都没有排序参数，`StartRow` 翻页在**单页放不下时会重复行与漏行同时发生**，
   事后去重无法修复。
4. **导出后必须校验完整性，且判据取决于过滤串是否含表体字段**（见
   `mcp-result-contract.md` §三）。纯表头过滤时「`row_count` == `count_bill`」是
   **错的**判据。
5. **导出文件名带本轮唯一后缀，绝不复用旧文件。** 落盘工具不覆盖已有文件；旧文件
   行数可能相同、口径却不同（分类值、组织范围、是否排除换货都可能变过）。

## Quick Reference

### Core rules

1. **Step the query:** list with `query_bill_json` (few fields) → detail with `view_bill`.
2. **Half-open date ranges:** `FDate >= 'YYYY-MM-DD' AND FDate < 'YYYY-MM-DD+1'`
   （大写 `AND`，用 `>=` / `<`；`ge` / `le` / `#date#` 都会报语法错误）。
3. **`FDate` is the business date; `FCreateDate` is when the record was created.**
   "Opened today" means `FCreateDate`; "dated today" means `FDate`.
4. **Document status:** `Z` 暂存, `A` 创建, `B` 审核中, `C` 已审核, `D` 重新审核.
5. **Bound every query:** pass `top_count`, and treat `truncated: true` as "there is more".
6. **An unsure field means `query_metadata`**, never a trial query.
7. **Three amounts, always together.** Any 金额统计 answers with 价税合计
   `FAllAmount_LC` + 不含税 `FAmount_LC` + 税额 `FTaxAmount_LC` (all 行级·本位币, summed).
   销售口看价税合计，财务口看不含税；税额兼作校验（`价税 = 不含税 + 税额`）。
   字段矩阵与应收单的反方向命名见 `references/field-reference.md` §十三。
8. **Verify the money before you report it.** 汇总完金额后必须过
   `mcp-result-contract.md` §3.4 三道校验（逐行恒等式 + 汇总恒等式 + 同一批行），
   **全过才出结论**，并把核对结果写进「执行情况」。行数对不等于金额对，
   无排序翻页与层次混淆这两种错误都不会报错。

### Form IDs

| Module | Form | ID |
|---|---|---|
| Base | 物料 / 客户 / 供应商 | `BD_MATERIAL` / `BD_Customer` / `BD_Supplier` |
| Base | 部门 / 员工 / 组织 | `BD_Department` / `BD_Empinfo` / `ORG_Organizations` |
| Sales | 销售订单 / 销售出库单 / 发货通知单 | `SAL_SaleOrder` / `SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` |
| Sales | 退货通知单 / 退货通知单新 / 销售退货单 | `SAL_RETURNNOTICE` / `BGP_ReturnNotice` / `SAL_RETURNSTOCK` |
| Purchase | 采购订单 / 采购申请单 | `PUR_PurchaseOrder` / `PUR_Requisition` |
| Stock | 采购入库 | `STK_InStock` |
| Stock | 其他入库 / 其他出库 | **not verified on any deployment we tested** — probe with `query_metadata` before use |
| Stock | 库存查询 / 调拨单 | `STK_Inventory` / `STK_TransferDirect` |
| Finance | 凭证 / 收款单 / 付款单 / 应收单 | `GL_VOUCHER` / `AR_receiveBill` / `AP_PAYBILL` / `AR_receivable` |

`sales out` is `SAL_OUTSTOCK`, never `STK_OutStock`. `PUR_ReceiveBill` is not a usable
purchase-receipt form; use `STK_InStock` for 采购入库. 其他入库单/其他出库单 have no
verified ID on any deployment we tested — run `query_metadata` on the candidate ID (or ask
the user) instead of substituting a plausible neighbour, which fails the same way a
nonexistent form does.

应收单 capitalisation varies by deployment: some instances only accept `AR_receivable`
(lowercase `r`) and reject `AR_Receivable`. Confirm with `query_metadata` before use.

Form IDs are **case-sensitive per deployment**: some instances spell 客户 `BD_CUSTOMER`
(all caps) and reject `BD_Customer` as "业务对象不存在". Verify with `query_metadata`
on first contact, and record it in your own `account-facts.md`.
The template's section list (基本信息 / 表单 ID / 自定义字段 / 分类字典 / ID 映射 /
单号前缀 / 29 列校准 / 踩过的坑) is the recommended shape when you create it.

### Field naming

- Every field starts with `F`, case-sensitive, camel-humped (`FBillNo`, `FCustId`).
- Lookup attributes take a suffix: `FCustId.FName` (name), `FCustId.FNumber` (code).
- Header fields share every entry row in a flat result, so per-bill totals must be
  de-duplicated by `FBillNo`. **行级字段（`FAllAmount_LC`、`FAmount_LC`、`FTaxAmount_LC`、`FQty`）
  直接求和，不要去重。** 两套字段名与层次判据见 `field-reference.md` §十三。
- Custom fields start with `F_` or a company prefix; discover them with `query_metadata`.

### Sales-order default fields

When the user asks about 销售订单 without naming fields, answer with the standard grid, not
an arbitrary three-column subset: 单据类型, 单据编号, 销售日期, 单据状态, 客户, 出库状态,
销售组织, 销售部门, 区域, 销售员, 收货方, 销售方式, 销售类型, then the line items 商品编码, 商品名称,
规格型号, 存货类别, 销售单位, 数量, 单价, 含税单价, 税率%, 税额, 金额, 价税合计,
税额（本位币）, 金额（本位币）, 价税合计（本位币）, 分类.

The `field_keys` for all 29 are pinned in `references/field-reference.md` §销售订单默认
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
> 3. **每一步先写 `执行块`（`N️⃣` 标题 + `🏃` 行）、再发调用、再补一句中文小结** ——
>    展示格式见 `SOUL.md` §2.5–§2.6；金蝶工具是延迟工具，调用必须经 `tool_call`
>    桥接（规则 2）。**不要只写 `Used 2 tools` 这类无信息量的过场。**
>    结果块里的业务信息（行数 / `is_exact` / 完整性）见
>    `references/delivery-rules.md` §一。

0. **Clarify before you query.** Check every condition the answer depends on — 时间范围、
   业务对象（哪张单据）、组织/部门/客户、口径（含税?本位币?扣不扣退货?）。
   任何一项缺失或不确定，**先给用户真实候选项让他选**，不要开工。
   销售类问题同时读 `sales-business-rules.md` 确认默认口径。
   见 `references/clarification-rules.md` §一。
1. **Confirm the form.** Pick the ID from the table above; if the deployment may differ,
   run `query_metadata(form_id)` and read the keys from the result. If
   `account-facts.md` exists (local-only, optional), check it first — verified
   per-deployment facts belong there. **If it is absent, continue normally**; a missing
   file is expected, not an error.
   - **提到任何分类名（`A1-UV`、`AT1BH`、`NOR定制片`、`离焦镜` …）时，先查该文件的
     「分类值字典」。** 本部署的分类值既有编码也有中文名，**不能从字面形态判断**
     ——`A1-UV` 看起来像产品代号，实际是四级分类值
     `手术产品/人工晶状体/非球面晶体/A1-UV`。字典命中就直接用，不要重新推断，
     更不要改成 `FMaterialId.FName like` 去查物料名称。
2. **Decide the shape of the answer.** A list/detail question gets the column grid; a
   汇总/分析/排名/趋势/对比 question gets the computed result and its basis. Do not ship 29
   columns when the question asked for a number.
3. **Estimate.** For spans over a week call `count_bill(form_id, filter_string)`.
   **one form + one date range = one call, no matter how long the span.** Do NOT shard by
   month. `is_exact: false` → narrow the **filter**, never re-shard and sum.
4. **Fetch.** 按 `references/large-query-strategy.md` 的跨度表选工具：
   小结果用 `query_bill_json`；**汇总类用 `query_bill_range(chunk="week")`**；
   不聚合的明细列表才用 `query_bill_to_file`。跨度不是拆查询的理由。
5. **Follow truncation.** `truncated: true` carries `next_start_row` — continue from
   there, or narrow the range. `exhausted: false` on the bulk tools means the same thing.
   判据见 `mcp-result-contract.md` §三。
6. **Drill down.** `view_bill(form_id, number=...)` for one bill's full structure.
7. **Act.** Load `references/write-operations.md` first — the 7 write tools need a
   template from `view_bill` and a status check before you touch them. Then
   `save_bill` → `submit_bill` → `audit_bill`（`numbers` 或 `ids`，均为逗号分隔字符串）；
   `push_bill` 下推；`execute_operation` 跑命名操作（禁用/反禁用）。
8. **Deliver.** Aggregate in code, present the final report exactly as `SOUL.md`
   §2.7 defines it (统计口径 / 执行结果 / 验证情况 / 遗留问题 / 生成文件表格),
   and write anything over ~20 rows to a file instead of dumping it into the
   conversation. **金蝶报表的必填分期口径（跨度 ≥ 2 个月必填月度分析）
   与一份完整范例见 `references/report-example.md`。** Business-side content the
   report must carry:
   - 口径说明（日期字段、状态过滤、统计字段、是否扣退货）—— 规则 4；
   - 每个导出文件的行数、真实 `path`，以及落盘目录（`delivery-rules.md` §三）；
   - `MEDIA:` 只写工具返回的绝对路径，绝不伪造或自行拼接（`SOUL.md` §2.8）。

## Pitfalls

> 只列**最贵且最常复发**的十条。完整字段级陷阱在 `field-reference.md` §十一、§十二，
> 错误归因在 `common-errors.md`，查询策略在 `large-query-strategy.md`。

- **`tool_call` 报 `'calls' is not valid JSON` 时，是参数形状错，不是桥不可用。**
  报错来源是 `calls` 数组被写成了非法 JSON——最常见是把 `arguments.filter_string`
  里的单引号或括号手工拼进了字符串、或把中文引号当分隔符。正确形状（`arguments`
  必须是**对象**，不是字符串）：

  ```text
  tool_call(calls=[
    {"name": "mcp__kingdee__count_bill", "arguments": {"form_id": "SAL_SaleOrder", "filter_string": "..."}},
    {"name": "mcp__kingdee__count_bill", "arguments": {"form_id": "SAL_RETURNNOTICE", "filter_string": "..."}}
  ])
  ```

- **`row_count: 0` 要先排除字段名问题。** 空结果和被丢弃的结果在响应里长得一样；
  先回头核 `field_keys` 是否写了本表单不存在的键，再下"确实没数据"的结论。
  自定义字段（如 `FEntrySelfBGP*`）不在元数据中可见，写进 `field_keys` 会让
  `query_bill_to_file` 返回 `row_count: 0` + 「查询中途遇到错误」——**不要换文件名
  重试**，去掉非标准字段后重取。
- **`count_bill` 必须传对主键。** 默认 `key_field="FID"` 只对单据类表单成立；
  `BD_MATERIAL` 是 `FMATERIALID`、`BD_Customer` 是 `FCUSTID`，不传就报
  `元数据中标识为FID的字段不存在`（Error 500）。
- **公司简称不是组织全称。** 拿简称直接 `FSaleOrgId.FName = '<简称>'` 过滤会返回
  **0 行且不报错**，与"这个月真没数据"无法区分。先换成全称（`org-structure.md`），
  再写 `=` 精确匹配。
- **`FSOURCESYSTEM` ≠ 单据类型。** 来源系统（枚举值）和单据类型是两个独立维度：
  要匹配 UI 的「单据类型 = X」时，先查 `BOS_BillType` 的 `FName` 拿到 `FNumber`，
  再用 `FBillTypeID.FNumber = '<number>'` 过滤。
- **业务日期用 `FDate`，不是 `FApproveDate` / `FCreateDate`。** 三者语义不同、
  数值不同，混用会让区间边界上的单据多算或漏算。
- **四级分类在单据明细上直接可用，不必先查物料档案**，但**必须带 `FMaterialId.`
  前缀**。裸名（`F_BGP_TEXT_BCN*`）走另一条解析路径，取决于 `FieldKeys` 里是否出现
  `FMaterialId.*`，且三级分类在两条路径下名字不同（`F_BGP_TEXT_BCN_S0H3` vs
  `F_BGP_TEXT_BCN3`）。原理见 `filter-string-forms.md` §五。
- **`FilterString` 有字符串和数组两种形式，能力不同。** 数组形式不支持自定义引用
  属性，`FMaterialId.FName` / `FMaterialId.FCategoryID` / `FMaterialId.F_BGP_TEXT_BCN*`
  全部报 `参数FilterString，第N行字段X不存在!`（MsgCode=11）。**按分类过滤时一律用
  字符串形式。** 见 `filter-string-forms.md`。
- **内联结果过大会变成 spillover 文件，而且可能不可解析。** 格式：第 1 行就是 payload
  本体，空行之后是 `<mcp-result-metadata>` 块；整文件不是合法 JSON。用
  `terminal('python scripts/read_mcp_result.py <file> --pretty')` 解包，不要手写。
  **首选还是避开内联**：用落盘，或缩小过滤。
- **`insufficient_role` / `authentication_failed` / 工具名不存在是三件不同的事。**
  前者是 Keycloak 角色、中者是 .env 凭据、后者是连接层。见 `common-errors.md`
  错误3 / 错误8 / 错误9，不要用改字段名的办法处理任何一种。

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
  要么是用户从候选项里选的 —— 没有任何一项是猜的。
- **字段都经确认**：每个用到的字段，要么在本次 `query_metadata` 确认过，要么在
  **本账套的** `account-facts.md` 里有记录。`field-reference.md` 是多账套样本
  汇编，**不能单独作为"本实例已验证"的依据**（见该文件开头的来源分节表）。
- **口径都写明了**：日期字段、状态过滤、统计字段、是否扣退货、是否排除换货。
- **销售金额用对了字段**：金额三项齐全 —— 价税合计 `FAllAmount_LC`、不含税 `FAmount_LC`、
  税额 `FTaxAmount_LC`（均本位币·行级）；数量用 `FQty`；日期用 `FDate`。
  没拿 `FAllAmount` / `FAmount` / `FEntryTaxAmount`（原币）替代本位币。
- **汇总金额核对过了**：`mcp-result-contract.md` §3.4 的三道校验全过 —— 逐行
  `价税 = 不含税 + 税额`、汇总 `Σ价税 = Σ不含税 + Σ税额`、三项在同一批行上求和；
  核对结果已写进「执行情况」。**没做这一步就不许给出金额结论。**
- **金额恒等式成立**：`价税合计 = 不含税 + 税额`（容差 ±0.02）。不成立就是取错字段或
  混了层次（把表头级字段 `FBill*` 当行级累加）。
- **行级/表头级没搞混**：用的是行级字段直接相加，没把表头级 `FBillAllAmount_LC` /
  `FBillAmount_LC` / `FBillTaxAmount_LC` 逐行累加（那会按行数倍算）。
- **不适用恒等式的单据已说明**：查收款单/付款单这类无三金额结构的单据时，只报总额
  并明确说明不适用校验，没有为了凑三列而输出两个恒为 0 的字段。
- **净销售走了三个源**：给"净销售额"时必需真的查两张退货单
  （`SAL_RETURNNOTICE` + `BGP_ReturnNotice`），金额为正数需主动相减；
  **三项金额各自相减**，减完仍满足 `净价税合计 = 净不含税 + 净税额`。
- **分类层级已确认**：按分类过滤前，已确认它是存货类别 / 业务分类 / 四级分类 / 名称
  关键词中的哪一种；用户报的分类值先查 `account-facts.md` 的分类值字典。
- **销售侧换货已排除**：销售类单据过滤串里有 `F_BGP_COMBO <> '2'`；两张退货通知单取
  全量、不带该条件。
- **分类探测按顺序走了**：四级 → 三级 → 二级 → 一级；若降级到了规格型号或
  商品名称，回答里已声明"不是分类口径"。
- **完整性判据选对了**：按 `mcp-result-contract.md` §三，过滤串含表体字段时用
  `row_count` 对 `count_bill`；纯表头过滤时用去重 `FBillNo` 数对 `count_bill` 之和。
- **汇总类查询用 `query_bill_range`**，且每片行数未超过 `page_size`（月量大时降到
  `chunk="day"`）；或已与该部署基线逐项对账。
- **文件是真实的**：路径来自工具返回，行数来自 `row_count`，没有伪造链接。
- Row counts reconcile: header distinct `FBillNo` count versus the entry-row aggregation,
  and any shortfall is stated rather than silently dropped.
- Money totals use the correct level (entry-level rows summed, header-level values
  de-duplicated by `FBillNo`), and 已审核 filters (`FDocumentStatus = 'C'`) are applied
  where the question implies them.
- Any partial result (truncated chunk, expired token mid-pagination) is labelled partial,
  with what is missing and how to fetch it.
