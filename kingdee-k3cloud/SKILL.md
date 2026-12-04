---
name: kingdee-k3cloud
version: 1.7.0
author: libaoliang, Hermes Agent
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    category: productivity
    tags: [ERP, Kingdee, K3Cloud, 金蝶, Finance, Inventory, MCP]
    homepage: https://github.com/libaoliang34/kingdee-k3cloud-skill
description: '金蝶云星空 ERP (Kingdee K3Cloud) 操作技能, 通过 MCP 工具查询与写入单据. 触发场景: 查销售订单, 采购订单, 库存, 物料, 客户, 供应商, 凭证; 生成经营日报, 周报, 月报; 库存预警, 订单追踪; 导出 CSV/Excel, 透视图分析; 创建, 提交, 审核, 反审核, 删除, 下推单据; 把公司简称或 我司/本公司/母公司/总部/子公司/客户公司 解析成金蝶组织全称; 排查 500, 业务对象不存在, 字段不存在等错误. Keywords: 金蝶, 金蝶云星空, K3Cloud, ERP, 单据, 审核, 提交, 下推, 日报, 客户查询, 库存预警, 简称, 组织全称.'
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

Call the MCP tools directly; there is no CLI to shell out to. Read this file, then load
the one reference that matches the task with
`skill_view(name="kingdee-k3cloud", file_path="references/<file>.md")`:

| Task | Reference |
|---|---|
| First contact with a deployment, custom fields, ID maps | `references/customization-guide.md` |
| Verified / forbidden field names per form | `references/verified-fields.md` |
| **公司简称 → 金蝶组织全称**（用户说“爱博烟台”/“天眼医药”，或说“我司”/“总部”/“子公司”时） | `references/org-structure.md` |
| **组织是全资/控股？属于哪个业务板块（眼科/彩瞳/零售/骨科/海外）？** | `references/org-structure.md` §五 |
| 经营日报 | `references/daily-report-workflow.md` |
| Customer info, birthdays, categories, service specialists | `references/customer-query-guide.md` |
| 500 errors, 1 MB limit, paging, auth failures | `references/common-errors.md` |
| Sales analysis by customer / salesperson / product | `references/sales-analysis-workflow.md` |
| Inventory overview, warnings, slow-moving stock | `references/inventory-analysis-workflow.md` |
| Order lifecycle tracking, overdue alerts | `references/order-tracking-workflow.md` |
| Weekly / monthly reports, period comparison | `references/periodic-report-workflow.md` |
| Export to CSV/Excel, 透视图 / pivot aggregation | `references/export-and-pivot-workflow.md` |
| **创建 / 提交 / 审核 / 反审核 / 删除 / 下推**（任何写操作之前必读） | `references/write-operations.md` |
| 凭证 / 借贷分录 / 会计期间（`GL_VOUCHER`） | `references/gl-voucher-guide.md` |
| 单据上没有的字段在物料档案上（跨表取值 + 反查） | `references/cross-form-material-lookup.md` |
| 物料编码前缀 → 业务板块归类（按 `FNumber` 分段） | `references/fnum-segment-mapping.md` |
| 本部署私有事实（表单 ID、自定义字段、导出目录） | `references/this-deployment.md`（**可选**，本地私有、**不在分发包内**；缺失时跳过，改用 `this-deployment.example.md` 建立自己的部署笔记） |

Before assuming a field name is absent, grep this skill's reference files for it
(whatever search tool your runtime provides). They contain the field names, mappings and
workflow recipes that the tool schema alone does not.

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
`references/this-deployment.example.md`).

### Field naming

- Every field starts with `F`, case-sensitive, camel-humped (`FBillNo`, `FCustId`).
- Lookup attributes take a suffix: `FCustId.FName` (name), `FCustId.FNumber` (code).
- Header fields share every entry row in a flat result, so per-bill totals must be
  de-duplicated by `FBillNo`.
- Custom fields start with `F_` or a company prefix; discover them with `query_metadata`.

### Sizing queries

| Span | Approach |
|---|---|
| One day | `query_bill_all(max_rows=2000)` — auto-pages, `exhausted: true` means complete. Avoids multi-round pagination that `top_count=200` triggers when line-item expansion blows rows past the 1 MB limit (a day of 200 bills can produce 500–1000+ expanded rows). |
| One week | `count_bill` first. `is_exact: true` → `query_bill_all(max_rows=5000)`. `is_exact: false` → `query_bill_range(chunk="day", output_path=...)`. |
| One month | `count_bill` first. At `is_exact: false` → `query_bill_range(chunk="week", output_path=...)`; below that, `query_bill_all(max_rows=5000)`. |
| Quarter or more | `query_bill_range(chunk="month", output_path=...)` |
| Unsure | `count_bill` → branch on `estimated_rows` and `is_exact` |
| **Any large export (≥ 5000 rows, especially when aggregating)** | **ALWAYS use `query_bill_to_file` with `max_rows=500000` (the tool default — NEVER hardcode `50000` which causes severe undercounting). Or omit `max_rows` entirely so it defaults to 500000.** |
| **Get total record count (any form)** | **`query_bill_to_file`** with just the PK field (`FMATERIALID` for BD_MATERIAL, `FID` for most others), `max_rows=1000000`, `output_path=...`. The `row_count` in the tool response IS the total — no need to read the file. For BD_MATERIAL, use `FMATERIALID` as the field key; `count_bill` and `FID` both fail. |

**⚠️ CRITICAL — `max_rows` trap:** The `query_bill_to_file` tool's `max_rows` parameter
defaults to **500,000** (not 50,000). If you pass `max_rows=50000` (a common mistake),
the export stops at 50K rows **and still reports success** — the response has no
"truncated" flag, so totals can come out 200–300% too low with nothing to warn you.
Always omit `max_rows` (accept the 500K default) or set `max_rows=500000` explicitly.

**`max_rows` is per call, not per dataset.** In `query_bill_to_file` it bounds that one
call. In `query_bill_range(output_path=...)` it bounds **each date chunk** (the server
passes it into every chunk's inner stream), and the loop keeps appending chunks until the
date range is exhausted — so the file can legitimately hold far more than `max_rows` rows
in total. Consequence: use `row_count` in the response as the file's real size, and do not
assume a large `row_count` implies truncation. Conversely, if a *single* chunk (a month)
exceeds 500K rows, that chunk is silently cut at 500K — so for forms whose monthly volume
approaches that, narrow `chunk` to `week`.

**What `count_bill` actually counts.** It probes `FID` rows with `TopRowCount=5000`;
`is_exact: false` therefore means "at least 5000 **base rows**, exact count unknown" —
not "at least 5000 expanded rows". Because entry-level field keys expand each bill into
its line items, the real row count you will pull can be several times higher than the
probe. Plan capacity from the expanded estimate, not from `estimated_rows`.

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
销售组织, 销售部门, 区域, 销售员, 收货方, 销售方式, then the line items 商品编码, 商品名称,
规格型号, 存货类别, 销售单位, 数量, 单价, 含税单价, 税率%, 税额, 金额, 价税合计,
税额（本位币）, 金额（本位币）, 价税合计（本位币）, 分类.

The `field_keys` for all 28 are pinned in `references/verified-fields.md` §销售订单默认
28 列网格, which also marks which columns are deployment-specific custom fields. For
another deployment, resolve every caption through `query_metadata(form_id)` first.

**Aggregation overrides the grid.** When the request is to 汇总 / 分析 / 排名 / 趋势 / 对比,
return the computed result (totals, group-by rows, the comparison), not the raw 28-column
dump: query only the columns the computation needs, aggregate in code, and state the basis
(date range, status filter, de-duplication) alongside the numbers.

**Export and pivot.** "写入 csv / excel" or "透视图 / 按X分析Y" on 销售订单 is a pinned
recipe, not an improvisation: export directory, `format="csv"`, header rename to the 28
captions, and the Excel-pivot layout (行=存货类别, 列=销售部门, 值=求和:数量, subtotal
rows) all live in `references/export-and-pivot-workflow.md`. Load it before the first
tool call; the MCP tools write csv/ndjson only, never `.xlsx`.

## Procedure

1. **Confirm the form.** Pick the ID from the table above; if the deployment may differ,
   run `query_metadata(form_id)` and read the keys from the result. If
   `references/this-deployment.md` exists (it is a local-only, optional file), check it
   first — verified per-deployment facts belong there. **If it is absent, continue
   normally**; a missing file is expected, not an error.
2. **Decide the shape of the answer.** A list/detail question gets the column grid; a
   汇总/分析/排名/趋势/对比 question gets the computed result and its basis. Do not ship 28
   columns when the question asked for a number.
3. **Estimate.** For spans over a week call `count_bill(form_id, filter_string)`.
   `is_exact: false` means "≥ 5000 base rows, exact count unknown" — shard by
   month/week rather than paging a single query, and remember the entry-field expansion
   makes the real row count larger than the probe.
4. **Fetch.** Under 2000 rows: `query_bill_json` with explicit `field_keys` and
   `top_count`. Over that: `query_bill_all` (auto-paging, bounded by `max_rows`) or
   `query_bill_range` (date-sharded, inline or to `output_path`).
5. **Follow truncation.** `truncated: true` carries `next_start_row` — continue from
   there, or narrow the range. `exhausted: false` on the bulk tools means the same thing.
6. **Drill down.** `view_bill(form_id, number=...)` for one bill's full structure.
7. **Act.** Load `references/write-operations.md` first — the 7 write tools need a
   template from `view_bill` and a status check before you touch them. Then
   `save_bill` → `submit_bill` → `audit_bill`（`numbers` 或 `ids`，均为逗号分隔字符串）；
   `push_bill` 下推；`execute_operation` 跑命名操作（禁用/反禁用）。
8. **Deliver.** Aggregate in code, present a table with a totals row, and write anything
   over ~20 rows to a file instead of dumping it into the conversation.

## Pitfalls

- **`count_bill` 对 BD_MATERIAL 无效。** `count_bill` 内部要求表单标识字段为 `FID`，而 `BD_MATERIAL` 的主键是 `FMATERIALID`，直接调用会报 `"元数据中标识为FID的字段不存在"`（Error 500）。**替代方案：** 用 `query_bill_to_file` 传入 `field_keys="FMATERIALID"`，设置 `max_rows=1000000`，从返回的 `row_count` 直接获取总数，无需读取文件内容。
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
- **Never invent field names.** `FNumber` does not exist on `SAL_SaleOrder`;
  `FEntryMaterialId` is `FMaterialId`; `FEntryFQty` is `FQty`. A 500 with
  "元数据中标识为X的字段不存在" is exactly this.
- **Metadata declares fields that don't actually exist in the table.** Running
  `query_metadata` and blindly using all returned `FieldNames` can fail: some keys
  (typically `FIMAGE`-style system columns and custom `<PREFIX>_*` text fields) appear in
  metadata but return "元数据中标识为X的字段不存在" (Error 500). **Always probe with
  `top_count=5` first, filter out any 500s, then retry with the full set.** Don't trust
  metadata completeness.
- **`FAllAmount` is entry-level.** Summing it across rows double-counts multi-line bills.
- **`view_bill` / `query_metadata` return the raw Kingdee response, not an envelope.**
  There is no `rows` key, and no `truncated` / `row_count`. The payload sits under
  `Result` — but **its exact nesting differs between `View` and `QueryBusinessInfo`, and
  between deployments**. Read one real response before indexing into it; do not assume
  a path copied from another tool. Failure always carries
  `Result.ResponseStatus.IsSuccess: false` plus `Errors[].Message`, which is the reliable
  signal at any nesting depth.
- **`query_bill_to_file` has no `order_string` parameter.** Its rows come back in
  whatever order Kingdee returns them; it also hard-codes `OrderString: ""`. If output
  order matters, sort locally after export, or page with `query_bill_json` which does
  accept `order_string`.
- **`FCustomerID` / `FCustomerId` do not exist on `SAL_SaleOrder`** — use `FCustId.FName`.
  Other forms are the opposite: `SAL_OUTSTOCK` and `SAL_DELIVERYNOTICE` use
  `FCustomerID.FName`, and `FCustId.FName` fails there. Never carry a customer field name
  across forms; confirm it with `query_metadata` on the target form.
- **Available quantity is deployment-specific.** `FAvailableQty` / `FAuxQty` do not exist.
  `FAVBQty` is the metadata's "可用量(主单位)" but on some deployments it returns 0 rather
  than the UI value. Treat available qty as **unverified** until you compare one row
  against the K3Cloud UI; prefer `FQty` / `FBaseQty` for on-hand quantity, and confirm
  the real available-qty field through `query_metadata` before relying on it.
- **辅助资料 (assistant-data) fields take `.FDataValue`, not `.FName`.** Assistant-data
  lookups (`BOS_ASSISTANTDATA_SELECT`) expose their text as `.FDataValue`; writing
  `.FName` returns "字段上的引用字段FName不存在". Ordinary lookups (type 127: `FCustId`,
  `FSalerId`, `FMaterialId`, `FUnitID`) keep `.FName`. The rule is decided by the field's
  ElementType / `LookUpObject`, never by the suffix looking plausible.
- **`FMaterialId.FCategoryID` already returns the 存货类别 display name.** Do not append
  `.FName` — `FMaterialId.FCategoryID.FName` is rejected as a two-level lookup. 存货类别
  (`FCategoryID`) and 分类 (a business-class custom field such as `<PREFIX>_BigClass.FName`)
  are different columns; ask the user which one they mean, and confirm the custom key with
  `query_metadata`.
- **按存货类别查销售：两阶段模式。** 类别下物料可能成千上万，无法用 `IN (...)` 传物料ID列表。正确做法：① 用 `query_bill_to_file` 导出该 `FCategoryID` 下的 `FMATERIALID` 列表（`field_keys="FMATERIALID"`, `max_rows` 省略或用 500000）；② 导出销售订单明细文件；③ 在 Python 中用 `set` 交集交叉，汇总 `FQty` 和 `FAllAmount`。不要尝试一次性 `IN` 几千个 ID — Kingdee API 会截断或超时。
- **The unit reference is `FUnitID`, not `FUnitId`.** Case matters in `field_keys`.
- **A null column is data, not a bad key.** A 500 means the key is wrong; null means the
  bill left it blank.
- **`SAL_OUTSTOCK` customer field is neither `FCustId.FName` nor universal.**
  `FCustId.FName` does not exist there. The verified field name for this deployment is
  `FCustomerID.FName` (see `references/verified-fields.md` §三), but **the name varies by
  deployment** — confirm with `query_metadata("SAL_OUTSTOCK")` before writing the filter.
  If the customer is not needed, filtering by `FCreatorId` / `FStockId` / date avoids the
  question entirely.
- **`STK_Inventory` has no `FNumber`, `FAvailableQty`, or `FAuxQty`.** Material code is
  `FMaterialId.FNumber`. Quantity columns are `FQty` (主单位) and `FBaseQty` (基本单位) —
  pick per the user's caption instead of assuming they are equal.
- **Flexible (弹性) fields cannot be queried by their metadata key**
  (`FAUXPROPID__FF100001`) — expand to `FAuxPropId.FF100001.FName`, and never query the
  bare parent key.
- **Never match materials by ID range** — material IDs across product families
  interleave badly inside a single filter. Always filter by a name/spec prefix
  (`FSpecification like 'PREFIX%'` or `FNumber like '4.001%'`) to isolate a product line,
  and build the mapping in code by extracting the prefix. See
  `references/fnum-segment-mapping.md` for the segment-to-business-line approach.
- **`SAL_SaleOrder` queries with entry-level fields return expanded line items.**
  Querying with `FMaterialId`, `FTaxPrice`, `FQty` on the header form `SAL_SaleOrder`
  works — it returns one row per line item, not one per order. No separate `query_bill`
  on an entry form is needed.
- **`output_path` is a plain filename only** (e.g. `sep_w1.ndjson`) — no directory, no
  absolute path, no drive letter, no wildcard characters, and it must not overwrite an
  existing file. `query_bill_to_file` / `query_bill_range` resolve it against the
  server-side export directory, which the caller cannot choose:
  - `KD_EXPORT_DIR` if the operator configured it;
  - otherwise this server instance's private temp directory (`kingdee-export-*`).

  Writing is **always available** — an unset `KD_EXPORT_DIR` switches the location, it
  does not disable export. The resulting `path` is on the **MCP server host**, so when
  the server is remote the agent cannot read it locally; ask the operator for the
  directory or have them fetch the file. Passing `/tmp/foo.ndjson` or
  `exports/foo.ndjson` returns `导出参数非法`; use just `foo.ndjson`.
- **`query_bill_range` also has a 50,000-row inline ceiling.** When chunks aggregate past
  this limit the tool returns "累计行数已达内联上限 50000，数据不完整". For full-month or
  larger queries that exceed this, use `query_bill_to_file` per chunk (week/day) with
  distinct plain filenames, then aggregate in code.
- **`query_bill_to_file` `max_rows` defaults to 500,000 — NEVER set `max_rows=50000`.**
  Passing `50000` stops the export at 50K rows and **still reports success**, producing
  totals 200–300% too low with nothing to flag it. Always omit `max_rows` (use the 500K
  default) or explicitly set `500000`.
  Note `max_rows` is **per call**: with `query_bill_range(output_path=...)` it applies to
  each date chunk, so total rows in the file are not capped at it.
- **Spillover > 800KB at quote boundary is unparseable by `read_mcp_result.py`.** The
  bracket-tracking fallback is fragile; for large datasets always prefer `query_bill_to_file`
  over spillover inspection.
- **`query_bill_range` has no `format` argument.** `output_path` output is always ndjson
  (one JSON object per line, no outer array); only `query_bill_to_file` accepts
  `format="csv"`. Chunks are date-disjoint, so no cross-chunk de-duplication is needed.
- **`row_count: 0` needs a field-key check before you accept it.** An empty result and a
  discarded one look identical from the response; re-read the `field_keys` string against
  the verified mapping before concluding the filter matched nothing.
- **Nested-lookup `like` filters can return 0 rows without an error.**
  `FCustId.Name like '%…%'` and `FMaterialId.FName like '%…%'` are unreliable — fetch the
  date range unfiltered and match the returned name in code instead of trying variants.
- **`like '%关键字%'` on department or organization names over-matches.**
  `FSaleDeptId.FName like '%<关键词>%'` matches every department whose name contains
  that string, including ones you did not intend. Enumerate the exact names first
  (`query_bill_json` on `BD_Department` / `ORG_Organizations`, or the deployment's own
  mapping file) and filter with `IN ('name1', 'name2', ...)` instead of a broad `like`.
- **Reference forms use separate ID spaces.** `FID=<lookup id>` on `BD_Saler` /
  `BD_Department` either errors or returns the wrong record; page the reference form and
  match on `FNumber` instead.
- **Large results arrive as a spillover file, not inline.** Line 1 is the payload text
  itself; below a blank line sits an `<mcp-result-metadata>` block whose
  `structuredContent.result` repeats the payload as a JSON **string**. The file as a whole
  is not valid JSON. Run
  `python scripts/read_mcp_result.py <spillover-file> --pretty` from this skill's installed
  directory rather than hand-rolling the unwrap.
- **Spillover > 800KB with embedded quotes at the 800,000-char boundary.** The Hermes
  runtime truncates inline content at ~800,000 characters. If a spillover file is larger
  and the payload contains a literal quote at the truncation point, `read_mcp_result.py`
  and `json.JSONDecoder.raw_decode()` both fail. **Fallback:** use bracket-tracking
  (scan forward from `"rows"`, count `[` / `]` depth while tracking string boundaries)
  to find the JSON boundary, then parse the extracted slice. If the inventory query
  (`STK_Inventory FBaseQty < 50`) returns tens of thousands of items, this is common.
  In that case, consider narrowing the filter (e.g. `FBaseQty = 0` for zero stock) or
  using `query_bill_range` to write to a file instead.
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

- Row counts reconcile: header distinct `FBillNo` count versus the entry-row aggregation,
  and any shortfall is stated rather than silently dropped.
- Every field used came from `query_metadata` or a reference file marked verified.
- Money totals are de-duplicated by `FBillNo`, and 已审核 filters (`FDocumentStatus = 'C'`)
  are applied where the question implies them.
- Any partial result (truncated chunk, expired token mid-pagination) is labelled partial,
  with what is missing and how to fetch it.

## 大数据量查询流程（跨周/跨月/跨年）

### 推荐做法（mcp ≥ 1.2.0）— 直接落盘，无需手动循环

> ⚠️ **跨年/大跨度 300s 超时陷阱**: 全年的 `query_bill_range(chunk="month")` 在某些部署上会超时（11-12 个月数据量过大）。**跨年查询应拆为按月分批并行**（每次 3-4 个月），不要尝试单次拉全年。这是**工具本身的执行限制**，不是配置错误；`query_bill_to_file` 单次跨年同样会超时。
>
> 边界一句话：**≤ 9 个月可以一次 `query_bill_range`；跨年必须按月分批（每次 3-4 个月）。**

#### 跨季度（≤ 9 个月）— 单次 `query_bill_range` 够用

落盘约定自 **MCP 1.4.2** 起收紧（1.4.1 及更早版本允许传绝对路径）：
`output_path` 只填**文件名**，不接受目录，也不覆盖已有文件；重名时换一个文件名。
服务保存到管理员配置的 `KD_EXPORT_DIR`，未配置时使用本实例的独立系统临时目录。
始终读取返回的绝对 `path`，不要自行拼接保存路径；远程部署的路径属于服务器。
从 MCP 1.4.1 及更早版本升级时，把原路径的目录配置为 `KD_EXPORT_DIR`，调用只保留
文件名。

```python
import json
import pandas as pd

# 跨季度查询（≤ 9 个月），按月自动分片，流式写入本地文件
result = json.loads(query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FCustId.FName,FAllAmount",
    date_field="FDate",
    date_from="2025-01-01",
    date_to="2026-01-01",
    chunk="month",
    output_path="sales_2025_jan_oct.ndjson"
))
if "error" in result:
    raise RuntimeError(result["error"])

# 用工具返回的 path，不要自己拼路径（它在服务端主机上）
df = pd.read_json(result["path"], lines=True)
# 若 300s 超时 → 改用下方按月分批模式
```

> `output_path` is a **plain filename** (`sales_2025.ndjson`) — a path containing `/` is
> rejected as `导出参数非法`, and an existing file is never overwritten. The server decides
> where it lands: `KD_EXPORT_DIR` when configured, otherwise this instance's private temp
> dir. Export is never disabled by a missing `KD_EXPORT_DIR`. The file lives on the
> **server host** — read the returned `path`, never reconstruct it yourself.

#### 跨年 / 全年 — 按月分批并行（每次 3-4 个月）

```python
# 按月分批：每批 3 个月并行，避免单次 query_bill_range 超时
months = [
    ("2025-01-01", "2025-02-01", "sales_2025_m01.ndjson"),
    ("2025-02-01", "2025-03-01", "sales_2025_m02.ndjson"),
    ("2025-03-01", "2025-04-01", "sales_2025_m03.ndjson"),
    # ... 每月一个调用，每次 3-4 个并行
]
# 用 tool_call 或并行工具调用，每批 3-4 个 query_bill_range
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

## 自定义配置指南

每个金蝶云星空部署都有自己的业务特征，使用前需要了解：

- **单号规律**：用 `query_bill_json` 查几条样本单据，从 `FBillNo` 字段识别前缀规律
- **仓库名称**：查 `STK_Inventory` 时先确认 `FStockId.FName` 的实际值
- **内部单排除**：如有内部采购/调拨客户，用 `FCustId.FName not like '%内部客户关键词%'` 过滤
- **自定义字段**：用 `query_metadata(form_id="BD_Customer")` 找以 `F_` 开头的扩展字段（见 `references/verified-fields.md` 中的示例）
- **DocumentStatus 完整状态**：Z=暂存草稿 → A=创建 → B=审核中 → C=已审核（终态），D=重新审核

> 首次使用时建议先调用 `query_metadata` 探索各表单的实际字段，再参考本 Skill 的字段清单。
