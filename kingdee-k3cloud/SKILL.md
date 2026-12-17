---
name: kingdee-k3cloud
version: 1.22.0
author: libaoliang, Hermes Agent
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    category: productivity
    tags: [ERP, Kingdee, K3Cloud, 金蝶, Finance, Inventory, MCP, 销售订单, 采购订单, 库存, 物料, 客户, 供应商, 凭证, 日报, 月报, 库存预警, 订单追踪, 净销售, 换货, 四级分类, 透视, 下推, 审核, 组织简称, 对象字典, form_id, 元数据, 字段名, 生产订单, 应收单, 应付单, 费用报销, 固定资产]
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
- **用户用公司简称、或说“我司”/“总部”/“子公司”/“分公司”** —— 这些都不是可直接过滤的
  字面值，先去 `references/rules/org-structure.md` 换成组织全称；“子公司”必须先问明
  是哪一家。**用户说的是客户/供应商简称时不要查组织表**，那是 `BD_Customer` /
  `BD_Supplier` 的事（`references/workflows/customer-query-guide.md`）。
- **问某主体是全资还是控股、属于哪个业务板块** —— 股权与板块归口**不在单据字段里**，
  见 `references/rules/org-structure.md` §五。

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
`skill_view(name="kingdee-k3cloud", file_path="references/<层>/<file>.md")`。

### 参考文件分四层

| 层 | 目录 | 职责 |
|---|---|---|
| **口径** | `references/rules/` | 业务口径的**唯一**来源：状态默认值、字段选型、净销售、分类层级、组织对照 |
| **通用** | `references/shared/` | 跨任务共用的方法与契约：澄清、交付、参数写法、结果契约、字段陷阱、错误归因、元数据模型 |
| **流程** | `references/workflows/` | 一个任务一个文件：日报、分析、库存、追踪、导出、对账、写操作、凭证 |
| **对象** | `references/objects/` | 本账套有哪些对象、`form_id` 候选、日期/状态键（**账套私有，不在分发包内**） |

**判据只有一条：一个文件只负责一类问题。** 字段**是否可用**在 `shared/field-reference.md`，
字段**该不该用**在 `rules/`，字段**在哪张单上叫什么**在本账套的 `objects/`。

### 路由表

| 任务 | 参考文件 |
|---|---|
| **任何查询开始前**（条件不明 → 先澄清） | **`references/shared/clarification-rules.md`（必读）** |
| **执行块/结果块里该写什么**（完整性、失败、文件交付） | **`references/shared/delivery-rules.md`（必读）** |
| **写报告前**（完整交付范例 + 月度分析必填口径） | **`references/workflows/report-example.md`（必读）** |
| **销售类口径**（默认已审核 / 用哪个字段 / 净销售 / 换货） | **`references/rules/sales-business-rules.md`（必读）** |
| **大跨度查询**（选哪个工具 / 分片 / 导出后怎么校验完整性） | **`references/shared/large-query-strategy.md`（必读）** |
| **工具返回值怎么读 / 怎么判完整 / 错误信封** | **`references/shared/mcp-result-contract.md`** |
| **元数据三层结构 / form_id 从哪来 / 日期状态键大小写** | `references/shared/object-model.md` |
| **本账套有哪些对象 / 某单据的日期状态键怎么拼** | `references/objects/<业务域>.md`（账套私有，缺失时直接 `query_metadata`） |
| **只知道中文单据名 → 要 form_id** | `references/objects/index.md`（全账套对象总表） |
| **要写 `field_keys` / 过滤串 → 要这张单的字段（含明细）** | `references/objects/fields/<form_id>.md` |
| **过滤条件写法的两种形式**（字符串 vs 数组） | `references/shared/filter-string-forms.md` |
| 字段是否可用、禁用清单、命名陷阱 | `references/shared/field-reference.md` |
| 分类体系（四级/三级/二级/一级）与探测顺序 | `references/rules/sales-business-rules.md` §六 |
| **公司简称 → 组织全称**；“我司”/“总部”/“子公司” | `references/rules/org-structure.md` |
| 组织是全资/控股？属于哪个业务板块 | `references/rules/org-structure.md` §五 |
| 经营日报 | `references/workflows/daily-report-workflow.md` |
| 销售分析（按客户/业务员/产品） | `references/workflows/sales-analysis-workflow.md` |
| 周期性报表（周报/月报/对比/Top N；**跨年月度趋势 + 同环比 + 经营建议**走 §七） | `references/workflows/periodic-report-workflow.md` |
| 库存总览 / 预警 / 呆滞 / 单物料 | `references/workflows/inventory-analysis-workflow.md` |
| **采购链路**（申请→订单→收料→入库→退料；在途、到货、净入库） | `references/workflows/purchase-to-instock-workflow.md` |
| 订单全生命周期追踪 | `references/workflows/order-tracking-workflow.md` |
| 导出 CSV/Excel、透视分析 | `references/workflows/export-and-pivot-workflow.md` |
| **逐单对账**（外部 Excel vs 金蝶） | `references/workflows/reconciliation-workflow.md` |
| 客户档案查询、生日、客户类别分组 | `references/workflows/customer-query-guide.md` |
| **写操作**（save/submit/audit/unaudit/delete/push/命名操作） | `references/workflows/write-operations.md`（**任何写操作前必读**） |
| 凭证 / 借贷分录 / 会计期间（`GL_VOUCHER`） | `references/workflows/gl-voucher-guide.md` |
| 跨表取物料属性（**仅**在单据未关联分类时兜底） | `references/workflows/material-attribute-join.md` |
| 物料编码前缀 → 产品线归类 | `references/workflows/material-code-segments.md` |
| 报错原文 → 根因 → 下一步 | `references/shared/common-errors.md` |
| 首次接入**新账套**（自定义字段/表单 ID/单号规律怎么探） | `references/shared/account-facts.md`「待记录」章节 + `references/shared/field-reference.md` |
| **本账套事实库**（表单 ID 大小写、分类值字典、基线数字、私有路径） | `references/shared/account-facts.md`（**可选**，本地私有、**不在分发包内**；缺失时跳过，按需新建） |

### 按业务域找对象

问到本表未覆盖的模块时，**先按域打开对象字典**拿 `form_id` 候选与日期/状态键，再走
标准流程。**这些域没有专属 workflow** —— 只有 `rules/sales-business-rules.md` 有定论的
口径可以套用，其余必须向用户确认（`references/shared/clarification-rules.md`）。

对象字典分三层，**按需要去的深度逐级下钻**：

| 想知道 | 打开 |
|---|---|
| 中文名 → `form_id` / 表 / 日期状态键（全账套） | `references/objects/index.md` |
| 本域有哪些对象、各由哪些实体表组成 | `references/objects/<域>.md` |
| **这张单的全部字段**（含单据体 / 子单据体 = 明细） | `references/objects/fields/<form_id>.md` |

| 域 | 对象字典 | 域 | 对象字典 |
|---|---|---|---|
| 销售订单 / 出库 / 发货 / 退货 / 报价 | `scm-sales.md` | 采购订单 / 入库 / 收料 / 申请 / 合同 | `scm-purchase.md` |
| 即时库存 / 调拨 / 盘点 / 批号 / 库龄 | `scm-inventory.md` | 条码 / 扫码 / 备货 / 分拣 | `scm-barcode.md` |
| 应收 / 应付 / 内部往来 | `finance-ar.md` · `finance-ap.md` | 总账 / 报表 / 合并 / 会计平台 | `finance-gl.md` |
| 收付款 / 结算 / 票据 / 银企 | `cashier.md` | 费用申请 / 报销 / 借款 | `expense.md` |
| 生产订单 / 领料 / 入库 / 退料 | `production-mgmt.md` | 计划订单 / MRP / 预测 / 齐套 | `production-plan.md` |
| 销售发票 / 采购发票 / 纳税申报 | `tax.md` | 存货核算 / 产品成本 / 标准成本 | `cost.md` |
| 固定资产 / 租赁 / 人人资产 | `asset.md` | 客户 / 商机 / 合同 / 服务 | `crm.md` |
| 物料 / 客户 / 供应商 / 部门 / 组织 | `basedata.md` | 系统设置 / 集成平台 / BOS | `platform.md` |

文件名前的路径统一是 `references/objects/`。

> **`references/objects/` 与 `account-facts.md` 都可能不存在**（`.skill` 分发包里就没有，
> 它们是账套私有）。`skill_view` 报「File not found」时不要重试、不要猜路径，
> **直接 `query_metadata(form_id)`** —— 它本来就是唯一权威，字典只是省一次调用的索引。
> 这种情况不算出错，也不必向用户报错。
>
> **`form_id` 列带 `✅` 的是本账套实测验证过的值**，可直接用；无标记的按表名推导，
> 大小写可能有出入（名称匹配大小写不敏感，`STK_INSTOCK` 照样能查到 `STK_InStock`）。
> 两者都与 `query_metadata` 不符时以它返回的 `Id` 为准。

Before assuming a field name is absent, grep this skill's reference files for it
(whatever search tool your runtime provides). They contain the field names, mappings and
workflow recipes that the tool schema alone does not.

## 业务硬规则（本技能唯一的业务口径来源）

**回复格式不在这里讲。** `计划块`、`执行块`（`🏃` 行）、`结果块`、最终报告、`MEDIA:`、
消息节律——一律以 `SOUL.md` §2 为准。本文件只规定**金蝶业务口径**与**工具用法**；
与 `SOUL.md` 冲突时格式听 `SOUL.md`，业务口径以本文件与 `references/rules/sales-business-rules.md` 为准。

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
  `references/shared/clarification-rules.md` §一。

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
  调用）时分两批。**参数里有长 `filter_string` 时，改用「同一条消息里多个独立
  `tool_call`，每个 `calls` 只放 1 项」**——仍然并发执行，且不会被序列化截断成
  `Unterminated string`。
- 参数结构不确定时，`tool_describe(names=[…])` 放进**同一批调用**，不要单开一条消息。
  `tool_describe` **只认全限定名**（`mcp__kingdee__query_bill_range`），传裸名会返回
  `not_found`——那不是工具缺失。
- 展示格式（步骤标题怎么排、`🏃` 行怎么包、`结果块` 长什么样）见 `SOUL.md` §2.5–§2.6；
  金蝶的完整范例见 `references/workflows/report-example.md`。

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
  `references/shared/delivery-rules.md` §3.1）。
- 交付的**展示格式**（`MEDIA:` 怎么写、放独立行还是表格单元格）见 `SOUL.md` §2.8。
- 交付说明必须带口径（日期字段、状态、组织、是否排除换货）与核实过的行数。

### 规则 4：销售类问题按固定口径执行

| 场景 | 必须遵守 |
|---|---|
| 默认单据状态 | 销售订单 / 退货通知单 / 退货通知单新 = **已审核**（`FDocumentStatus = 'C'`） |
| 日期过滤 | 用**销售日期 `FDate`**，不得用 `FCreateDate` / `FApproveDate` |
| 数量统计 | 用 `FQty` |
| **金额统计** | **三项一起报，缺一不可**（均行级·本位币，直接求和）：`FAllAmount_LC` 价税合计 ← 销售口关注；`FAmount_LC` 不含税 ← 财务口关注；`FTaxAmount_LC` 税额 ← 兼作校验。**恒等式 `价税合计 = 不含税 + 税额`（容差 ±0.02）** |
| **金额精度** | 🔴 所有金额保留 **2 位小数**，显示为 `¥123,456.78`（千分位）。禁止取整、禁止 1 位或 4 位 |
| **金额核对** | 🔴 **汇总后必须跑 `references/shared/mcp-result-contract.md` §3.4 的三项校验**（逐行恒等式 + 汇总恒等式 + 同批行），**全过才能给用户结论**，并写出核对结果 |
| **退换货归属** | 🔴 **按退货单的实际 `FDate` 归属到对应月份/季度/年度，严禁平摊。** 三个月各自汇总自己的退货单；当月净销量 = 当月销量 − 当月退货量，金额同理；**退货恒等式同样必须校验**。例：3 月 100 张退货单，80 张在 3 月、15 张在 2 月、5 张在 4 月 → 各归各月 |
| **销售类型** | **统计数量或金额时，在销售单上排除换货：`F_BGP_COMBO <> '2'`**。换货单金额近 0 但数量照算，不过滤会导致销量虚高。**此条件只加在销售单；退货通知单不加 `F_BGP_COMBO` 过滤** |
| 净销售 | 必须查销售订单 + 退货通知单 + 退货通知单新，三者相减；换货只在销售侧排除，两张退货单按 ERP 界面全量取数（用户已确认口径）。**金额三项各自相减**，减完仍满足 `净价税 = 净不含税 + 净税额` |
| 产品分类 | 严格按 **四级 → 三级 → 二级 → 一级** 逐级探测；都不命中才回退到**规格型号**、最后**商品名称**，并在结论里声明回退口径 |

> 两张退货通知单的表单 ID 为 `SAL_RETURNNOTICE` 与 `BGP_ReturnNotice`，日期 `FDate`、
> 数量 `FQty`、三项金额与销售订单**完全同名**、状态 `FDocumentStatus='C'`，金额在 API 中为
> **正数**（净额需主动相减）。完整规则见 `references/rules/sales-business-rules.md`，
> 金额字段矩阵（含原币、表头级两套）见 `references/shared/field-reference.md` §十三。
>
> **三金额适用范围是全部单据，不只是销售类。** 采购订单、采购入库单、发货通知单
> 用**完全相同**的字段名；应收单 `AR_receivable` 用另一套（不带后缀=本位币）；
> 收款单/付款单**没有三金额结构**（不含税与税额恒为 0），只报**表头级**总额
> （收款单 `FRECAMOUNT`、付款单 `FPAYAMOUNT`）。
> 查任何单据的金额前先看 `references/shared/field-reference.md` §十三 对应小节。

### 规则 4.5：日期键与状态键照抄，不要按习惯补全

`FDate` / `FDATE`、`FDocumentStatus` / `FDOCUMENTSTATUS` **两种拼法并存**，而且
**日期键与状态键是两条独立的轴** —— 不能从一个推另一个：

| 组合 | 典型对象 |
|---|---|
| `FDATE` + `FDOCUMENTSTATUS` | 应付单、收款单、付款单、付款申请单、收付款退款单、增值税发票 |
| `FDATE` + `FDocumentStatus` | **应收单**、其他应收单、其他应付单、月末发出商品单、现金存取/转账单 |
| `FDate` + `FDOCUMENTSTATUS` | 内部应收清理单、坏账损失单、应收核销单、调汇单 |
| `FDate` + `FDocumentStatus` | 销售、生产、费用、库存、总账凭证（多数） |

- **写错报 500；换成 `like` 猜则静默 0 行**，与「确实没数据」无法区分。
- **两个键分开确认**。最容易踩的是「应收类一律全大写」——应收单日期是 `FDATE`，
  但状态是 `FDocumentStatus`。
- 取值顺序：本次 `query_metadata` > `references/objects/<域>.md` 的「对象一览」>
  `references/shared/account-facts.md`。还有 `FSTatus`、`FDocumentstatus` 这类
  **元数据自身拼错的键**，只能照抄。原理见 `references/shared/object-model.md` §四。

### 规则 5：查询、分片与完整性

完整策略见 `references/shared/large-query-strategy.md`，返回值与完整性判据见
`references/shared/mcp-result-contract.md`。**必须记住的五条：**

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

   **自检：`count_bill` 返回的数字比 `references/shared/account-facts.md` 的基线大一个数量级 → 不是数据变了，
   是过滤参数名写错了。** 立刻停下 `tool_describe(names=["mcp__kingdee__count_bill"])` 核对签名，
   不要换着 `date_from` / `extra_filter` 反复重试——每次重试都是同一次全表扫描。

   **但返回恰好 `estimated_rows: 5000` + `is_exact: false` 是计数封顶，不是参数名错。**
   跨度够大（年以上）必然触顶，工具附带的「按自然月分片查询」hint 是错误补救。此时
   **整个计数环节作废**：直接 `query_bill_range(chunk="week", output_path=…)` 落盘，
   用分片 `row_count` 与 `references/shared/account-facts.md` 基线对账来判完整性。

1. **行数用 `count_bill`，字段/表单结构用 `query_metadata`。** 这两个是仅有的、
   允许直接返回结构化结果的工具。
2. **汇总类查询（净销售、按物料/客户/部门分组、月度汇总）一律用
   `query_bill_range(chunk="week")`**，业务条件写进 `extra_filter`。一个单据 + 一个
   时间范围 = 一次调用，整季整年都不拆。
3. **`query_bill_to_file` 只用于"不聚合的明细列表 / 逐单对账 / 必须 csv"**，
   不用它做汇总。**任何翻页/落盘都要传 `order_string`**（见第 6 条）——
   `StartRow` 翻页在**单页放不下时会重复行与漏行同时发生**，事后去重无法修复。
4. **导出后必须校验完整性，且判据取决于过滤串是否含表体字段**（见
   `references/shared/mcp-result-contract.md` §三）。纯表头过滤时「`row_count` == `count_bill`」是
   **错的**判据。
5. **导出文件名带本轮唯一后缀，绝不复用旧文件。** 落盘工具不覆盖已有文件；旧文件
   行数可能相同、口径却不同（分类值、组织范围、是否排除换货都可能变过）。
   报 `File exists` 的名字若不是本会话写的（同日 `_dMMDD` 后缀被其他会话占用也一样），
   正确处置是加轮次字母重导，而不是拿旧文件当本轮产物。
6. 🔴 **翻页/导出必须传 `order_string`，填「该单据主键 + 空格 + `ASC`」。** 不传时服务端
   不保证跨请求顺序，翻页会重行/漏行，而行数还对得上。**4 个工具收**：
   `query_bill_all` / `query_bill_to_file` / `query_bill_range` / `query_bill_json`；
   `count_bill` 不收。

   | 单据 | `order_string` |
   |---|---|
   | 绝大多数单据（应收/应付/收付款/生产订单…） | `FID ASC` |
   | 物料 / 客户 / 供应商 / 组织 / 部门 | `FMATERIALID ASC` / `FCUSTID ASC` / `FSUPPLIERID ASC` / `FORGID ASC` / `FDEPTID ASC` |
   | 时间序报表 | `"<日期键> ASC, <主键> ASC"` —— 日期键照抄该单据拼法 |

   逐对象的主键见 `references/objects/index.md` 的「排序键」列；完整规则与实测证据见
   `references/shared/large-query-strategy.md` §3.4。

   ⚠️ **写错排序键返回的是 `{"Result": ...列名 'X' 无效...}`，外层没有 `rows`。**
   只看 `rows` 会把它当成"0 行"。**`row_count: 0` 先核排序键**，别先怀疑没数据。

## Quick Reference

### Core rules

1. **Step the query:** list with `query_bill_json` (few fields) → detail with `view_bill`.
2. **Half-open date ranges:** `FDate >= 'YYYY-MM-DD' AND FDate < 'YYYY-MM-DD+1'`
   （大写 `AND`，用 `>=` / `<`；`ge` / `le` / `#date#` 都会报语法错误）。
   **日期键名照抄该单据的拼法** —— 见规则 4.5。
3. **`FDate` is the business date; `FCreateDate` is when the record was created.**
   "Opened today" means `FCreateDate`; "dated today" means `FDate`.
4. **Document status:** `Z` 暂存, `A` 创建, `B` 审核中, `C` 已审核, `D` 随表单变化
   （销售订单「重新审核」、应收单「作废」）。
5. **Bound every query:** pass `top_count`, and treat `truncated: true` as "there is more".
6. **An unsure field means `query_metadata`**, never a trial query.
7. **Three amounts, always together.** Any 金额统计 answers with 价税合计
   `FAllAmount_LC` + 不含税 `FAmount_LC` + 税额 `FTaxAmount_LC` (all 行级·本位币, summed).
   销售口看价税合计，财务口看不含税；税额兼作校验（`价税 = 不含税 + 税额`）。
   字段矩阵与应收单的反方向命名见 `references/shared/field-reference.md` §十三。
8. **Verify the money before you report it.** 汇总完金额后必须过
   `references/shared/mcp-result-contract.md` §3.4 三道校验（逐行恒等式 + 汇总恒等式 + 同一批行），
   **全过才出结论**，并把核对结果写进「执行情况」。行数对不等于金额对，
   无排序翻页与层次混淆这两种错误都不会报错。

### Form IDs

> 这张表是**跨账套常见取值**，不是本账套的验证结论。**本账套实际可用的 ID 记在
> `references/shared/account-facts.md`「表单 ID 核对结果」，全量对象清单在
> `references/objects/<域>.md`。** 两者都没有时用 `query_metadata` 验，不要照抄本表。

| Module | Form | ID |
|---|---|---|
| Base | 物料 / 客户 / 供应商 | `BD_MATERIAL` / `BD_Customer` / `BD_Supplier` |
| Base | 部门 / 员工 / 组织 | `BD_Department` / `BD_Empinfo` / `ORG_Organizations` |
| Sales | 销售订单 / 销售出库 / 发货通知 | `SAL_SaleOrder` / `SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` |
| Sales | 退货通知单 / 退货通知单新 / 销售退货单 | `SAL_RETURNNOTICE` / `BGP_ReturnNotice` / `SAL_RETURNSTOCK` |
| Purchase | 采购订单 / 采购申请单 | `PUR_PurchaseOrder` / `PUR_Requisition` |
| Stock | 采购入库 / 库存查询 / 调拨单 | `STK_InStock` / `STK_Inventory` / `STK_TransferDirect` |
| Stock | 其他入库 / 其他出库 | **not verified on any deployment we tested** — probe with `query_metadata` |
| Finance | 凭证 / 收款 / 付款 / 应收 | `GL_VOUCHER` / `AR_receiveBill` / `AP_PAYBILL` / `AR_receivable` |

`sales out` is `SAL_OUTSTOCK`, never `STK_OutStock`. `PUR_ReceiveBill` 不是可用的采购入库
表单，用 `STK_InStock`。其他入库/其他出库在实测过的部署里都没有验证过的 ID ——
先 `query_metadata` 探（或问用户），不要用一个「看起来像」的邻近名替代，失败方式与
不存在的表单完全相同。

**表单 ID 大小写不敏感**：`BD_Customer` / `BD_CUSTOMER`、`AR_receivable` /
`AR_RECEIVABLE` 都能查到同一对象（2026-12 实测）。报「业务对象不存在」是名字本身
错，换大小写救不回来 —— 该 `query_metadata` 重新探名（或 `references/objects/index.md`
搜中文名拿候选）。查到后把返回的 `Id` 记进自己的
`references/shared/account-facts.md`，别记自己输进去的写法。该文件建议的章节：基本信息 / 表单 ID /
自定义字段 / 分类字典 / ID 映射 / 单号前缀 / 踩过的坑。

### Field naming

- Every field starts with `F`, case-sensitive, camel-humped (`FBillNo`, `FCustId`).
- Lookup attributes take a suffix: `FCustId.FName` (name), `FCustId.FNumber` (code).
- Header fields share every entry row in a flat result, so per-bill totals must be
  de-duplicated by `FBillNo`. **行级字段（`FAllAmount_LC`、`FAmount_LC`、`FTaxAmount_LC`、`FQty`）
  直接求和，不要去重。** 两套字段名与层次判据见 `references/shared/field-reference.md` §十三。
- Custom fields start with `F_` or a company prefix; discover them with `query_metadata`.

### Sales-order default fields

When the user asks about 销售订单 without naming fields, answer with the standard grid, not
an arbitrary three-column subset: 单据类型, 单据编号, 销售日期, 单据状态, 客户, 出库状态,
销售组织, 销售部门, 区域, 销售员, 收货方, 销售方式, 销售类型, then the line items 商品编码, 商品名称,
规格型号, 存货类别, 销售单位, 数量, 单价, 含税单价, 税率%, 税额, 金额, 价税合计,
税额（本位币）, 金额（本位币）, 价税合计（本位币）, 分类.

The `field_keys` for all 29 are pinned in `references/shared/field-reference.md` §销售订单默认
29 列网格, which also marks which columns are deployment-specific custom fields. For
another deployment, resolve every caption through `query_metadata(form_id)` first.

**Aggregation overrides the grid.** When the request is to 汇总 / 分析 / 排名 / 趋势 / 对比,
return the computed result (totals, group-by rows, the comparison), not the raw 29-column
dump: query only the columns the computation needs, aggregate in code, and state the basis
(date range, status filter, de-duplication) alongside the numbers.

**Export and pivot.** "写入 csv / excel" or "透视图 / 按X分析Y" on 销售订单 is a pinned
recipe, not an improvisation: export directory, `format="csv"`, header rename to the 29
captions, and the Excel-pivot layout (行=存货类别, 列=销售部门, 值=求和:数量, subtotal
rows) all live in `references/workflows/export-and-pivot-workflow.md`. Load it before the first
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
>    `references/shared/delivery-rules.md` §一。

0. **Clarify before you query.** Check every condition the answer depends on — 时间范围、
   业务对象（哪张单据）、组织/部门/客户、口径（含税?本位币?扣不扣退货?）。
   任何一项缺失或不确定，**先给用户真实候选项让他选**，不要开工。
   销售类问题同时读 `references/rules/sales-business-rules.md` 确认默认口径。
   见 `references/shared/clarification-rules.md` §一。
1. **Confirm the form.** 三处查 ID，按可靠性排序，**命中即停**：
   1. `references/shared/account-facts.md`「表单 ID 核对结果」—— 本账套已验证过的；
   2. `references/objects/index.md` —— 本账套全量对象总表（1342 个），按中文名搜；
   3. 上面的 Form IDs 表 —— 跨账套常见值，**必须**再用一次 `query_metadata` 确认。
   同时从同一行抄下**日期键与状态键的拼法**（规则 4.5）。
   这些文件都可缺失：`account-facts.md` 是本地私有，`objects/` 是账套私有导出。
   **缺失时就地 `query_metadata`，不要报错，也不要凭 Form IDs 表硬上。**
   - **要写 `field_keys` 或过滤串时，先开该单的字段文件**：
     `references/objects/fields/<form_id>.md`。它按实体分节 —— 第 1 节是单据头，
     之后是单据体 / 子单据体（**明细字段在这里**）。组织、客户、日期在单据头；
     物料、数量、单价、金额、税额在单据体。**不要用别的单据的字段名套**，
     跨表单同名不同义、甚至不存在，都用 500 或 0 行结账。
   - **提到任何分类名（`A1-UV`、`AT1BH`、`NOR定制片`、`离焦镜` …）时，先查
     `references/shared/account-facts.md` 的「分类值字典」。** 本账套的分类值既有编码也有中文名，
     **不能从字面形态判断** ——`A1-UV` 看起来像产品代号，实际是四级分类值
     `手术产品/人工晶状体/非球面晶体/A1-UV`。字典命中就直接用，不要重新推断，
     更不要改成 `FMaterialId.FName like` 去查物料名称。
   - **报「业务对象不存在」时不要连猜三个名字。** 去 `references/objects/index.md` 按
     中文名搜候选，再 `query_metadata` 取返回的 `Id`。**换大小写救不回来** —— 名称匹配
     是大小写不敏感的，报错说明名字本身错（本账套 `T_AR_RECEIVABLE` 的权威值是
     `AR_receivable`，与表名候选不同，但大写写法同样能查到）。
2. **Decide the shape of the answer.** A list/detail question gets the column grid; a
   汇总/分析/排名/趋势/对比 question gets the computed result and its basis. Do not ship 29
   columns when the question asked for a number.
3. **Estimate.** For spans over a week call `count_bill(form_id, filter_string)`.
   **one form + one date range = one call, no matter how long the span.** Do NOT shard by
   month. `is_exact: false` → narrow the **filter**, never re-shard and sum.
   例外：`estimated_rows` 恰好等于 5000 是封顶而非真实量级（大跨度必然如此），
   此时不要拆月累加、也不要反复重试，直接进第 4 步落盘，事后用基线对账。
4. **Fetch.** 按 `references/shared/large-query-strategy.md` 的跨度表选工具：
   小结果用 `query_bill_json`；**汇总类用 `query_bill_range(chunk="week")`**；
   不聚合的明细列表才用 `query_bill_to_file`。跨度不是拆查询的理由。
   **同时传 `order_string`（规则 5 第 6 条）** —— 主键从
   `references/objects/index.md` 的「排序键」列抄，常见单据就是 `FID ASC`。
   漏传时翻页会重行/漏行且不报错。
5. **Follow truncation.** `truncated: true` carries `next_start_row` — continue from
   there, or narrow the range. `exhausted: false` on the bulk tools means the same thing.
   判据见 `references/shared/mcp-result-contract.md` §三。
   **`row_count: 0` 先核 `order_string`**：写错的排序键返回 `{"Result": ...列名无效...}`，
   外层没有 `rows`，会被误当成"确实没数据"。
6. **Drill down.** `view_bill(form_id, number=...)` for one bill's full structure.
7. **Act.** Load `references/workflows/write-operations.md` first — the 7 write tools need a
   template from `view_bill` and a status check before you touch them. Then
   `save_bill` → `submit_bill` → `audit_bill`（`numbers` 或 `ids`，均为逗号分隔字符串）；
   `push_bill` 下推；`execute_operation` 跑命名操作（禁用/反禁用）。
8. **Deliver.** Aggregate in code, present the final report exactly as `SOUL.md`
   §2.7 defines it (统计口径 / 执行结果 / 验证情况 / 遗留问题 / 生成文件表格),
   and write anything over ~20 rows to a file instead of dumping it into the
   conversation. **金蝶报表的必填分期口径（跨度 ≥ 2 个月必填月度分析）
   与一份完整范例见 `references/workflows/report-example.md`。** 报告必须带：
   口径说明（日期字段、状态过滤、统计字段、是否扣退货 —— 规则 4）；每个导出文件的
   行数、真实 `path` 与落盘目录（`references/shared/delivery-rules.md` §三）；
   `MEDIA:` 只写工具返回的绝对路径，绝不伪造（`SOUL.md` §2.8）。

## Pitfalls

> 只列**最贵且最常复发**的十条。完整字段级陷阱在 `references/shared/field-reference.md` §十一、§十二，
> 错误归因在 `references/shared/common-errors.md`，查询策略在 `references/shared/large-query-strategy.md`。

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
  **0 行且不报错**，与"这个月真没数据"无法区分。先换成全称（`references/rules/org-structure.md`），
  再写 `=` 精确匹配。
- **`FSOURCESYSTEM` ≠ 单据类型。** 来源系统（枚举值）和单据类型是两个独立维度：
  要匹配 UI 的「单据类型 = X」时，先查 `BOS_BillType` 的 `FName` 拿到 `FNumber`，
  再用 `FBillTypeID.FNumber = '<number>'` 过滤。
- **业务日期用 `FDate`，不是 `FApproveDate` / `FCreateDate`。** 三者语义不同、
  数值不同，混用会让区间边界上的单据多算或漏算。**键名拼法照抄单据自己的**（规则 4.5）。
- **四级分类在单据明细上直接可用，不必先查物料档案**，但**必须带 `FMaterialId.`
  前缀**。裸名（`F_BGP_TEXT_BCN*`）走另一条解析路径，取决于 `FieldKeys` 里是否出现
  `FMaterialId.*`，且三级分类在两条路径下名字不同（`F_BGP_TEXT_BCN_S0H3` vs
  `F_BGP_TEXT_BCN3`）。原理见 `references/shared/filter-string-forms.md` §五。
- **`FilterString` 有字符串和数组两种形式，能力不同。** 数组形式不支持自定义引用
  属性，`FMaterialId.FName` / `FMaterialId.FCategoryID` / `FMaterialId.F_BGP_TEXT_BCN*`
  全部报 `参数FilterString，第N行字段X不存在!`（MsgCode=11）。**按分类过滤时一律用
  字符串形式。** 见 `references/shared/filter-string-forms.md`。
- **内联结果过大会变成 spillover 文件，而且可能不可解析。** 格式：第 1 行就是 payload
  本体，空行之后是 `<mcp-result-metadata>` 块；整文件不是合法 JSON。用
  `terminal('python scripts/read_mcp_result.py <file> --pretty')` 解包，不要手写。
  **首选还是避开内联**：用落盘，或缩小过滤。
- **`insufficient_role` / `authentication_failed` / 工具名不存在是三件不同的事。**
  前者是 Keycloak 角色、中者是 .env 凭据、后者是连接层。见 `references/shared/common-errors.md`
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
  **本账套的** `references/shared/account-facts.md` 里有记录。`references/shared/field-reference.md` 是多账套样本
  汇编，**不能单独作为"本实例已验证"的依据**（见该文件开头的来源分节表）。
- **日期/状态键与对象对得上**：用的是该单据自己的拼法（规则 4.5），不是从别的模块
  抄来的。核对来源：本次 `query_metadata` 或 `references/objects/<域>.md`。
- **`form_id` 不是猜的**：来自 `account-facts.md` / `references/objects/index.md` /
  本次 `query_metadata` / 用户，四条来源之一；没有从「表名看着像」直接拼。
- **字段是从这张单自己的字段文件来的**：`references/objects/fields/<form_id>.md` 或本次
  `query_metadata` —— 没有从别的单据搬字段名。**明细字段（物料/数量/单价/金额/税额）在
  单据体实体，组织/客户/日期在单据头**，层次没错位。
- **口径都写明了**：日期字段、状态过滤、统计字段、是否扣退货、是否排除换货。
- **销售金额用对了字段**：金额三项齐全 —— 价税合计 `FAllAmount_LC`、不含税 `FAmount_LC`、
  税额 `FTaxAmount_LC`（均本位币·行级）；数量用 `FQty`；日期用 `FDate`。
  没拿 `FAllAmount` / `FAmount` / `FEntryTaxAmount`（原币）替代本位币。
- **汇总金额核对过了**：`references/shared/mcp-result-contract.md` §3.4 的三道校验全过 —— 逐行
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
  关键词中的哪一种；用户报的分类值先查 `references/shared/account-facts.md` 的分类值字典。
- **销售侧换货已排除**：销售类单据过滤串里有 `F_BGP_COMBO <> '2'`；两张退货通知单取
  全量、不带该条件。
- **分类探测按顺序走了**：四级 → 三级 → 二级 → 一级；若降级到了规格型号或
  商品名称，回答里已声明"不是分类口径"。
- **完整性判据选对了**：按 `references/shared/mcp-result-contract.md` §三，过滤串含表体字段时用
  `row_count` 对 `count_bill`；纯表头过滤时用去重 `FBillNo` 数对 `count_bill` 之和。
- **翻页/导出都传了 `order_string`**：填的是该单据自己的主键 + 空格 + `ASC`（不是一律 `FID`）。
  物料/客户/供应商/组织/部门的主键各不相同，写错会返回 `Result` 错误并被误读成 0 行。
  验证方法：同一条件连查两页，行键集合不相交。
- **汇总类查询用 `query_bill_range`**，且每片行数未超过 `page_size`（月量大时降到
  `chunk="day"`）；或已与该部署基线逐项对账。
- **文件是真实的**：路径来自工具返回，行数来自 `row_count`，没有伪造链接。
- **行数与金额都核过**：表头去重 `FBillNo` 数与行级汇总对得上，差额写明而不是静默丢弃；
  金额用的是正确层次（行级直接求和、表头级先按 `FBillNo` 去重），该加已审核
  （`FDocumentStatus = 'C'`）的地方加了。
- **部分结果标了部分**：`truncated` 分片、翻页中途 token 过期，都要写明缺什么、怎么补。
