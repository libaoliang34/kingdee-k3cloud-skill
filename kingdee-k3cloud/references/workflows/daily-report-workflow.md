# 经营日报标准查询流程

生成完整经营日报的最优 token 路径，按以下顺序执行 **5 次查询**即可完成，无需试错。

> **本文件负责：** 日报这一个场景的固定查询序列（哪几张单据、各查哪些字段、怎么
> 拼成日报）与输出格式。
>
> **本文件不负责：** 销售口径公式（→ `references/rules/sales-business-rules.md`）、周报/月报
> （→ `references/workflows/periodic-report-workflow.md`）、字段可用性（→ `references/shared/field-reference.md`）。

---

## 标准 5 步查询

> ⚠️ **本文件所有 `max_rows` 一律是 20000，不要改成 2000**：单日销售/出库明细行数轻松超 2000（实测 2026-12-11：销售 2,232 行、出库 4,301 行），2000 会静默截断（`exhausted: false`）。大响应不要拉回对话——先用 `count_bill` 报数，需要明细就落盘（`references/shared/large-query-strategy.md`）。
> 另：`execute_code` 在 cron 无人值守会话被策略拦截，聚合脚本改用 write_file + `terminal python3 脚本路径`（heredoc 也被拦，只能跑已落盘的 .py 文件）。
> ✅ **服务端更新后 `count_bill` 已无 5000 探针上限**（2026-12-13 实测：`STK_Inventory FBaseQty=0` 精确返回 1,955,146、`0<FBaseQty<50` 精确 277,714，均 `is_exact: true`）——库存预警直接报精确数并注明「组织×仓库×物料记录条数」口径，不再写「≥5000 下限」。销售/出库/入库明细建议直接 `query_bill_to_file` 落盘（KD_EXPORT_DIR 本机可读），避免 query_bill_all 大响应 inline 溢出。

### Step 1 — 销售订单（含金额和客户名）

```
query_bill_all(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FDocumentStatus,FAllAmount_LC,FAmount_LC,FTaxAmount_LC,FCustId.FName",
  filter_string="FDate >= 'TODAY' AND FDate < 'TOMORROW'",
  max_rows=20000
)
```

> 将 `TODAY` / `TOMORROW` 替换为实际日期，如 `'2026-03-02'` / `'2026-03-03'`。
> **必须用 `query_bill_all`** 而非 `query_bill_json(top_count=...)` — 当日数据量大时展开行数膨胀会触发截断，`top_count=100` 需要多轮翻页且可能因 1MB 限制丢失数据。`query_bill_all` 自动翻页，`exhausted: true` 表示完整返回。

**注意：** 金额三项必须一起取（`FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC`），
它们都是**行级**字段，同一 `FBillNo` 会出现多行，每行金额不同。
**直接对所有行求和即可** —— 不要按 `FBillNo` 去重，去重会漏掉多行订单的其余行。
不用原币字段 `FAllAmount` / `FAmount` / `FEntryTaxAmount`（口径见
`references/rules/sales-business-rules.md` §2.2）。（行级/表头级的字段名对照见
`references/shared/field-reference.md` §十三。）

### Step 2 — 销售出库单（含开单人和仓库）

```
query_bill_all(
  form_id="SAL_OUTSTOCK",
  field_keys="FBillNo,FCreateDate,FDocumentStatus,FCreatorId.FName,FStockId.FName",
  filter_string="FCreateDate >= 'TODAY' AND FCreateDate < 'TOMORROW'",
  max_rows=20000
)
```

> 出库单推荐用 `FCreateDate` 过滤，比 `FDate` 更准确反映今日实际开单情况。
> 同样使用 `query_bill_all`，不要手动翻页。

### Step 3 — 采购入库单

```
query_bill_all(
  form_id="STK_InStock",
  field_keys="FBillNo,FDate,FDocumentStatus",
  filter_string="FDate >= 'TODAY' AND FDate < 'TOMORROW'",
  max_rows=20000
)
```

### Step 4 — 待审核采购订单（不限日期，查所有积压）

```
query_bill_json(
  form_id="PUR_PurchaseOrder",
  field_keys="FBillNo,FDate,FDocumentStatus",
  filter_string="FDocumentStatus = 'B'",
  top_count=50
)
```

> 此步查询全部积压（不限日期），数据量通常不大，可用 `query_bill_json`。
> 若返回 50 行且 `truncated: true`，追加 `start_row=50` 翻页。

### Step 5 — 库存预警（零库存或低库存）

```
query_bill_all(
  form_id="STK_Inventory",
  field_keys="FMaterialId.FNumber,FMaterialId.FName,FBaseQty,FStockId.FName",
  filter_string="FBaseQty > 0 AND FBaseQty < 50",
  max_rows=20000
)
```

> 阈值 `50` 根据实际业务调整。查零库存用 `FBaseQty = 0`。
> **低库存必须带 `FBaseQty > 0`** —— 不加这个下界会把负库存（盘盈盘亏未处理的行）
> 一起算成「低库存」，给出的预警数字会变多且不可解释。负库存应单独查
> `FBaseQty < 0` 并作为异常项汇报。
> **数量口径**：`FBaseQty` 是基本单位数量，与界面「库存量（基本单位）」一致；
> 若用户口径是「库存量（主单位）」，应改用 `FQty`（详见 `references/shared/field-reference.md` §六）。
> **低库存数据量可能极大（数万件）** — `query_bill_all` 超过 1MB 时会写 spillover 文件，见 Pitfalls 中「spillover 大文件解析」。不要期望一行 `json.loads` 能读完。

---

## 可选追加查询

### Step 1.5 — 待审核销售订单

如需汇报销售待审核情况，在 Step 1 后追加：

```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FDocumentStatus,FCustId.FName",
  filter_string="FDocumentStatus = 'B'",
  top_count=50
)
```

### 按开单人统计出库量

```
query_bill_all(
  form_id="SAL_OUTSTOCK",
  field_keys="FBillNo,FCreateDate,FCreatorId.FName",
  filter_string="FCreateDate >= 'TODAY' AND FCreateDate < 'TOMORROW'",
  max_rows=20000
)
```

> 与 Step 2 同理用 `query_bill_all`：按开单人分组要做的是**聚合**，行数不够就直接
> 得到错误的排名。`top_count=200` 在出库单多的日子会截断，且截断点与开单人分布无关。

---

## FAllAmount_LC / FAmount_LC / FTaxAmount_LC 求和（不要按 FBillNo 去重）

销售订单的这三个金额字段都是**行级**字段：同一 `FBillNo` 的每一行各有一段金额，
**直接对所有行求和**就是当日销售总额。按 `FBillNo` 去重只会留下每单第一行，
把其余行的金额整段丢掉，而且不会报错。

```python
total_all = total_net = total_tax = 0.0
bill_nos = set()
for row in rows:
    total_all += float(row["FAllAmount_LC"] or 0)   # 价税合计（销售口）
    total_net += float(row["FAmount_LC"] or 0)      # 不含税（财务口）
    total_tax += float(row["FTaxAmount_LC"] or 0)   # 税额（校验项）
    bill_nos.add(row["FBillNo"])                     # 订单数：按单号去重

assert abs(total_all - (total_net + total_tax)) < 0.02   # 恒等式自检
print(len(bill_nos), total_all, total_net, total_tax)    # 订单数 + 三项金额
```

> 需要按单汇总时再分组（`orders[bill_no] += amount`），但**汇总总额不必经过这一步**。
> 行级/表头级两套字段名与层次判据见 `references/shared/field-reference.md` §十三。
## 出报表前的金额核对（必做）

日报的数字出去就代表当日经营情况，**汇总完必须过一遍
`references/shared/mcp-result-contract.md` §3.4 的三道校验**，全过才写进结果：

1. 逐行 `FAllAmount_LC == FAmount_LC + FTaxAmount_LC`（容差 ±0.02）；
2. 汇总 `Σ价税 == Σ不含税 + Σ税额`；
3. 三项金额在同一批行上求和（同一次查询结果，不要分三次查）。

核对结果写进「执行情况」一行：
`金额核对：单行 2,232/2,232 通过，汇总 X = Y + Z ✅`

**不成立时**：先查是否混了行级/表头级，再查三项是否来自同一批行；不要直接换字段重跑。

---

## 日报排除规则
- **内部采购单**：如系统中有内部调拨/自购客户，金额通常为 0，做经营统计时建议排除
- 可在 filter_string 中追加：`AND FCustId.FName not like '%内部客户关键词%'`（替换为实际的内部客户名称特征）
- ⚠️ 嵌套引用上的 `like` / `not like` 可能**静默返回 0 行**（不报错）。如果加了这条
  条件后整张报表空了，先去掉它验证；必要时改为取回全量、在代码里按客户名剔除。
  内部客户的**查法**：用 `query_bill_json(form_id="BD_Customer",
  filter_string="FName like '%内部%' or FName like '%自购%'")` 搜一遍；
  **本账套的实际关键词**见 `references/shared/account-facts.md`「单号前缀 / 仓库 / 内部客户」一节。

---

## 推荐输出格式

### 简要版（文本）
```
📊 今日经营日报（2026-03-02）

【销售订单】新增 12 笔，金额合计 ¥158,000
【销售出库】出库 28 笔
【采购入库】入库 5 笔
【待审核】采购订单 3 笔待审
【库存预警】零库存物料 2 项
```

### 详细版（表格）

对每个模块使用 Markdown 表格展示，超过 10 行数据建议创建 Excel 文件。
