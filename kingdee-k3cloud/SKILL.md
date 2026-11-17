---
name: kingdee-k3cloud
description: Query and operate Kingdee K3Cloud ERP bills via MCP tools.
version: 1.6.0
author: Adam Zhang (adamzhang1987), Hermes Agent
license: Apache-2.0
platforms: [linux, macos, windows]
metadata:
  hermes:
    category: productivity
    tags: [ERP, Kingdee, K3Cloud, 金蝶, Finance, Inventory, MCP]
    homepage: https://github.com/adamzhang1987/kingdee-k3cloud-skill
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
an HTTP server gates calls by the caller's token roles. When **every** tool returns
`insufficient_role`, that is a credential/role problem — not a field-name problem. See
`references/common-errors.md` before changing anything.

## How to Run

Call the MCP tools directly; there is no CLI to shell out to. Read this file, then load
the one reference that matches the task with
`skill_view(name="kingdee-k3cloud", file_path="references/<file>.md")`:

| Task | Reference |
|---|---|
| First contact with a deployment, custom fields, ID maps | `references/customization-guide.md` |
| Verified / forbidden field names per form | `references/verified-fields.md` |
| 经营日报 | `references/daily-report-workflow.md` |
| Customer info, birthdays, categories, service specialists | `references/customer-query-guide.md` |
| 500 errors, 1 MB limit, paging, auth failures | `references/common-errors.md` |
| Sales analysis by customer / salesperson / product | `references/sales-analysis-workflow.md` |
| Inventory overview, warnings, slow-moving stock | `references/inventory-analysis-workflow.md` |
| Order lifecycle tracking, overdue alerts | `references/order-tracking-workflow.md` |
| Weekly / monthly reports, period comparison | `references/periodic-report-workflow.md` |
| Export to CSV/Excel, 透视图 / pivot aggregation | `references/export-and-pivot-workflow.md` |
| 本部署私有事实（表单 ID、自定义字段、导出目录） | `references/this-deployment.md`（本地私有；模板 `this-deployment.example.md`） |

Use `search_files` to find a field name across the whole corpus before assuming it is
absent.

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

### Form IDs

| Module | Form | ID |
|---|---|---|
| Base | 物料 / 客户 / 供应商 | `BD_MATERIAL` / `BD_Customer` / `BD_Supplier` |
| Base | 部门 / 员工 / 组织 | `BD_Department` / `BD_Empinfo` / `ORG_Organizations` |
| Sales | 销售订单 / 销售出库单 / 发货通知单 | `SAL_SaleOrder` / `SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` |
| Purchase | 采购订单 / 采购申请单 | `PUR_PurchaseOrder` / `PUR_Requisition` |
| Stock | 采购入库 / 其他出库 | `STK_InStock` / `STK_OutStock` |
| Stock | 其他入库 | **not verified** — probe with `query_metadata` before use |
| Stock | 库存查询 / 调拨单 | `STK_Inventory` / `STK_TransferDirect` |
| Finance | 凭证 / 收款单 / 付款单 | `GL_VOUCHER` / `AR_receiveBill` / `AP_PAYBILL` |

`sales out` is `SAL_OUTSTOCK`, never `STK_OutStock`. `PUR_ReceiveBill` returns empty for
purchase receipts; use `STK_InStock`. 其他入库单 has no verified ID — run
`query_metadata` on the candidate ID (or ask the user) instead of substituting a
plausible neighbour, which fails the same way a nonexistent form does.

Form IDs are **case-sensitive per deployment**: some instances spell 客户 `BD_CUSTOMER`
(all caps) and reject `BD_Customer` as "业务对象不存在". Verify with `query_metadata`
on first contact and record the result in `references/this-deployment.md`.

### Field naming

- Every field starts with `F`, case-sensitive, camel-humped (`FBillNo`, `FCustId`).
- Lookup attributes take a suffix: `FCustId.FName` (name), `FCustId.FNumber` (code).
- Header fields share every entry row in a flat result, so per-bill totals must be
  de-duplicated by `FBillNo`.
- Custom fields start with `F_` or a company prefix; discover them with `query_metadata`.

### Sizing queries

| Span | Approach |
|---|---|
| One day / one week | `query_bill_json`, `top_count` 200 / 1000 |
| One month | `count_bill` first. At `is_exact: false` (≥ 5000 rows) → `query_bill_range(chunk="week", output_path=...)`; below that, `query_bill_json` with paging |
| Quarter or more | `query_bill_range(chunk="month", output_path=...)` |
| Unsure | `count_bill` → branch on `estimated_rows` and `is_exact` |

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
   run `query_metadata(form_id)` and read the keys from the result. Check
   `references/this-deployment.md` first — verified per-deployment facts belong there.
2. **Decide the shape of the answer.** A list/detail question gets the column grid; a
   汇总/分析/排名/趋势/对比 question gets the computed result and its basis. Do not ship 28
   columns when the question asked for a number.
3. **Estimate.** For spans over a week call `count_bill(form_id, filter_string)`.
   `is_exact: false` means "≥ 5000 rows" — shard by month rather than paging a single
   query.
4. **Fetch.** Under 2000 rows: `query_bill_json` with explicit `field_keys` and
   `top_count`. Over that: `query_bill_all` (auto-paging, bounded by `max_rows`) or
   `query_bill_range` (date-sharded, inline or to `output_path`).
5. **Follow truncation.** `truncated: true` carries `next_start_row` — continue from
   there, or narrow the range. `exhausted: false` on the bulk tools means the same thing.
6. **Drill down.** `view_bill(form_id, number=...)` for one bill's full structure.
7. **Act.** `save_bill` → `submit_bill` → `audit_bill`, each taking `numbers` (comma
   separated) or `ids`. `push_bill` chains a downstream document; `execute_operation`
   covers 禁用/反禁用.
8. **Deliver.** Aggregate in code, present a table with a totals row, and write anything
   over ~20 rows to a file instead of dumping it into the conversation.

## Pitfalls

- **Never invent field names.** `FNumber` does not exist on `SAL_SaleOrder`;
  `FEntryMaterialId` is `FMaterialId`; `FEntryFQty` is `FQty`. A 500 with
  "元数据中标识为X的字段不存在" is exactly this.
- **`FAllAmount` is entry-level.** Summing it across rows double-counts multi-line bills.
- **`FCustomerID` / `FCustomerId` do not exist** — use `FCustId.FName`.
- **辅助资料 (assistant-data) fields take `.FDataValue`, not `.FName`.** Assistant-data
  lookups (`BOS_ASSISTANTDATA_SELECT`) expose their text as `.FDataValue`; writing
  `.FName` returns "字段上的引用字段FName不存在". Ordinary lookups (type 127: `FCustId`,
  `FSalerId`, `FMaterialId`, `FUnitID`, `F_BGP_BigClass`) keep `.FName`.
- **`FMaterialId.FCategoryID` already returns the 存货类别 display name** (`B156`,
  `RGP定制片`). Do not append `.FName` — `FMaterialId.FCategoryID.FName` is rejected as a
  two-level lookup. 存货类别 (`FCategoryID`) and 分类 (business class, e.g.
  `F_BGP_BigClass.FName`) are different columns; ask/decide which one the user means.
- **The unit reference is `FUnitID`, not `FUnitId`.** Case matters in `field_keys`.
- **A null column is data, not a bad key.** A 500 means the key is wrong; null means the
  bill left it blank.
- **`SAL_OUTSTOCK` has no `FCustId.FName`**; join back to the source order.
- **`STK_Inventory` has no `FNumber`, `FAvailableQty`, or `FAuxQty`.** Material code is
  `FMaterialId.FNumber`; available quantity is a deployment-specific custom field
  (`references/verified-fields.md`).
- **Flexible (弹性) fields cannot be queried by their metadata key**
  (`FAUXPROPID__FF100001`) — expand to `FAuxPropId.FF100001.FName`, and never query the
  bare parent key.
- **`output_path` is constrained.** An HTTP server refuses arbitrary absolute paths unless
  `KD_EXPORT_DIR` is configured, and then only inside it. Ask for the export directory
  before promising a file; fall back to `query_bill_range(chunk="week")` inline.
- **`query_bill_range` has no `format` argument.** `output_path` output is always ndjson
  (one JSON object per line, no outer array); only `query_bill_to_file` accepts
  `format="csv"`. Chunks are date-disjoint, so no cross-chunk de-duplication is needed.
- **`row_count: 0` needs a field-key check before you accept it.** An empty result and a
  discarded one look identical from the response; re-read the `field_keys` string against
  the verified mapping before concluding the filter matched nothing.
- **Nested-lookup `like` filters can return 0 rows without an error.**
  `FCustId.Name like '%…%'` and `FMaterialId.FName like '%…%'` are unreliable — fetch the
  date range unfiltered and match the returned name in code instead of trying variants.
- **Reference forms use separate ID spaces.** `FID=<lookup id>` on `BD_Saler` /
  `BD_Department` either errors or returns the wrong record; page the reference form and
  match on `FNumber` instead.
- **Large results arrive as a spillover file, not inline.** Line 1 is the payload text
  itself; below a blank line sits an `<mcp-result-metadata>` block whose
  `structuredContent.result` repeats the payload as a JSON **string**. The file as a whole
  is not valid JSON. Run
  `python scripts/read_mcp_result.py <spillover-file> --pretty` from this skill's installed
  directory rather than hand-rolling the unwrap.
- **`insufficient_role` on every call is auth, not schema** — a per-call user token has
  expired or lacks the role. Do not start rewriting field names.

## Verification

Before reporting success:

- Row counts reconcile: header distinct `FBillNo` count versus the entry-row aggregation,
  and any shortfall is stated rather than silently dropped.
- Every field used came from `query_metadata` or a reference file marked verified.
- Money totals are de-duplicated by `FBillNo`, and 已审核 filters (`FDocumentStatus = 'C'`)
  are applied where the question implies them.
- Any partial result (truncated chunk, expired token mid-pagination) is labelled partial,
  with what is missing and how to fetch it.

## References 指引

查询具体模块的字段时，**必须先查阅对应 reference 文件**确认字段名（用
`skill_view(name="kingdee-k3cloud", file_path="references/<file>.md")` 加载）：

| 场景 | 参考文件 |
|------|---------|
| 首次使用、发现自定义字段和仓库配置 | `references/customization-guide.md` |
| 查任意模块的已验证/禁用字段 | `references/verified-fields.md` |
| 生成经营日报 | `references/daily-report-workflow.md` |

## 大数据量查询流程（跨周/跨月/跨年）

### 推荐做法（mcp ≥ 1.4.2）— 直接落盘，无需手动循环

`output_path` 只填**文件名**，不接受目录，也不覆盖已有文件；重名时换一个文件名。
服务保存到管理员配置的 `KD_EXPORT_DIR`，未配置时使用本实例的独立系统临时目录。
始终读取返回的绝对 `path`，不要自行拼接保存路径；远程部署的路径属于服务器。
从 MCP 1.4.1 及更早版本升级时，把原路径的目录配置为 `KD_EXPORT_DIR`，调用只保留
文件名。

```python
import json
import pandas as pd

# 跨年查询，按月自动分片，流式写入本地文件
result = json.loads(query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FCustId.FName,FAllAmount",
    date_field="FDate",
    date_from="2025-01-01",
    date_to="2026-01-01",
    chunk="month",
    output_path="sales_2025.ndjson"
))
if "error" in result:
    raise RuntimeError(result["error"])

# 用工具返回的 path，不要自己拼路径（它在服务端主机上）
df = pd.read_json(result["path"], lines=True)
```

### 兜底翻页示例（mcp < 1.2.0 或单月数据超过 2000 行）

```python
start = 0
while True:
    result = query_bill_json(form_id, field_keys, filter_string="FDate >= '2025-03-01' AND FDate < '2025-04-01'",
                              top_count=2000, start_row=start)
    # result["rows"] → 本页数据
    if not result["truncated"]:
        break
    start = result["next_start_row"]
```

### 时间跨度 vs 推荐策略速查

| 时间跨度 | count_bill 估算 | 推荐做法 |
|---------|----------------|---------|
| 当日 | ≤ 200 行 | 直接 `top_count=200` |
| 当周 | ≤ 1000 行 | 直接 `top_count=1000` |
| 当月 | 可能 > 2000 | `count_bill` 探测，按需翻页 |
| 跨季度 | 大概率 > 2000 | `query_bill_range(chunk="month", output_path=...)` 落盘（mcp ≥ 1.2.0），兜底：按月手动循环 |
| 跨年 | 必然 > 2000 | `query_bill_range(chunk="month", output_path=...)` 落盘（mcp ≥ 1.2.0），兜底：按月手动循环 |

## 表单ID速查表

### 基础数据
| 中文名称 | 表单ID | 备注 |
|---------|--------|------|
| 物料 | `BD_MATERIAL` | |
| 客户 | `BD_Customer` | 详见 references/customer-query-guide.md |
| 供应商 | `BD_Supplier` | |
| 组织 | `ORG_Organizations` | |
| 部门 | `BD_Department` | |
| 员工 | `BD_Empinfo` | |

### 销售模块
| 中文名称 | 表单ID | 备注 |
|---------|--------|------|
| 销售订单 | `SAL_SaleOrder` | |
| 销售出库单 | `SAL_OUTSTOCK` | **不是** STK_OutStock |
| 发货通知单 | `SAL_DELIVERYNOTICE` | |

### 采购模块
| 中文名称 | 表单ID | 备注 |
|---------|--------|------|
| 采购订单 | `PUR_PurchaseOrder` | |
| 采购入库单 | `STK_InStock` | 非 PUR_ReceiveBill（该ID返回空） |
| 采购申请单 | `PUR_Requisition` | |

### 库存/财务
| 中文名称 | 表单ID | 备注 |
|---------|--------|------|
| 库存明细 | `STK_Inventory` | 非物料档案，字段不同 |
| 其他入库单 | `STK_InStock` | |
| 其他出库单 | `STK_OutStock` | 注意：销售出库是 SAL_OUTSTOCK |
| 调拨单 | `STK_TransferDirect` | |
| 凭证 | `GL_VOUCHER` | |
| 收款单 | `AR_receiveBill` | |
| 付款单 | `AP_PAYBILL` | |

---

## 字段命名规则

- **所有字段以 `F` 开头**，区分大小写
- **关联字段**加后缀获取属性：`FCustId.FName`（名称）、`FCustId.FNumber`（编码）
- **表体明细**：`query_bill_json` 返回行级展开数据，同一 FBillNo 可能出现多行
- **自定义字段**：以 `F_` + 前缀开头（各部署不同），可用 `query_metadata` 发现，详见 references/verified-fields.md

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

### 创建 → 提交 → 审核
```
save_bill(form_id, model_data)    # 1. 保存
submit_bill(form_id, numbers)     # 2. 提交
audit_bill(form_id, numbers)      # 3. 审核
```

### 批量审核（逗号分隔）
```
audit_bill(form_id="SAL_SaleOrder", numbers="XSDD001,XSDD002,XSDD003")
```

## 关键避坑提醒

| 陷阱 | 说明 |
|------|------|
| `STK_OutStock` 当销售出库用 | 销售出库单是 `SAL_OUTSTOCK`，STK_OutStock 会报"业务对象不存在" |
| `FAllAmount` 直接求和 | FAllAmount 是**行级字段**，同一订单多行会重复，需按 FBillNo 去重 |
| `FCustomerID` / `FCustomerId` | 不存在，正确写法是 `FCustId` |
| `SAL_OUTSTOCK` 中用 `FCustId.FName` | 该表中不存在此字段，会报 500 |
| `STK_Inventory` 中用 `FNumber` | 不存在，物料编号是 `FMaterialId.FNumber` |
| `STK_Inventory` 中用 `FAvailableQty` / `FAuxQty` | 不存在；可用量是 `FAVBQty`（主单位），开单可用量是自定义字段 `F_JR_FHTZDKYL1` |
| `STK_Inventory` 中用 `FStockDate` / `FInboundDate` | 不存在；即时库存视图无入库日期，需关联 `STK_InStock` 按批号查 `FDate` |
| `BD_MATERIAL` 的 `FSpecification` 含义 | 本部署中该字段实际存储"物料成分"，非通用"规格型号"；支数字段是自定义字段 `F_JR_ZS` |
| 弹性字段用 `FAUXPROPID__FF100001` 等格式 | metadata Key 格式，不可用于查询，触发 500；正确格式为 `父Key.子FieldName`，如 `FAuxPropId.FF100001.FName`（色号名称）、`FAuxPropId.FF100002`（缸号）、`FStockLocId.FF100004.FName`（仓位名称） |
| 弹性字段直接用父键查询 | `FAuxPropId` 和 `FStockLocId` 均为弹性父键（ElementType=60523），直接查询触发 500，必须展开到子字段 |
| `PUR_ReceiveBill` 查采购入库 | 返回空，应使用 `STK_InStock` |
| 查询不加 `top_count` | 可能返回数据过大超过 1MB 限制 |
| `query_bill_json` 返回正好 2000 行直接使用 | 必须检查 `truncated` 字段；`true` 时数据被截断，须继续翻页（`start_row=next_start_row`）或缩小时间范围 |
| 用 `count_bill` 探测后不检查 `is_exact` | `is_exact=false` 表示实际行数 ≥ 5000，必须用 `query_bill_range`（mcp ≥ 1.2.0）或手动按月分片，不能一次拉取 |
| 辅助资料字段写成 `.FName` | 辅助资料（`BOS_ASSISTANTDATA_SELECT`，ElementType 231）的显示名是 **`.FDataValue`**；写 `.FName` 报 `字段上的引用字段FName不存在`。普通引用字段才用 `.FName` |
| `FMaterialId.FCategoryID.FName` | 两级嵌套被拒；存货类别直接用 `FMaterialId.FCategoryID`，它已返回分类显示名 |
| 把 存货类别 和 分类 混为一谈 | 存货类别 = `FMaterialId.FCategoryID`；分类（业务大类）= 自定义字段（如 `F_BGP_BigClass.FName`）。两列不同 |
| 单位字段大小写 | 是 `FUnitID`（大写 ID），`FUnitId` 不存在——case 敏感 |
| `query_bill_to_file` 返回 0 行就当成"没数据" | 也可能是 `field_keys` 拼错导致静默丢数据；先核对键名再看结论 |
| 嵌套引用字段做 `like` 过滤 | `FCustId.Name like '%…%'` / `FMaterialId.FName like '%…%'` 可能因 scope 返回 0 行且不报错；改为拉日期区间后在本地过滤 |
| 把 spillover 文件整体 `json.loads` | 溢出文件第 1 行就是 payload 本体，后面才是 `<mcp-result-metadata>` 块；整文件不是合法 JSON。用 `scripts/read_mcp_result.py <file> --pretty` 解包 |
| `query_bill_range` 想要 csv | 该工具没有 `format` 参数，落盘永远是 ndjson（每行一个 JSON 对象）；只有 `query_bill_to_file` 支持 `format="csv"` |

## 自定义配置指南

每个金蝶云星空部署都有自己的业务特征，使用前需要了解：

- **单号规律**：用 `query_bill_json` 查几条样本单据，从 `FBillNo` 字段识别前缀规律
- **仓库名称**：查 `STK_Inventory` 时先确认 `FStockId.FName` 的实际值
- **内部单排除**：如有内部采购/调拨客户，用 `FCustId.FName not like '%内部客户关键词%'` 过滤
- **自定义字段**：用 `query_metadata(form_id="BD_Customer")` 找以 `F_` 开头的扩展字段（见 `references/verified-fields.md` 中的示例）
- **DocumentStatus 完整状态**：Z=暂存草稿 → A=创建 → B=审核中 → C=已审核（终态），D=重新审核

> 首次使用时建议先调用 `query_metadata` 探索各表单的实际字段，再参考本 Skill 的字段清单。
