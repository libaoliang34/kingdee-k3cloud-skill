# 经营日报标准查询流程

生成完整经营日报的最优 token 路径，按以下顺序执行 **5 次查询**即可完成，无需试错。

---

## 标准 5 步查询

### Step 1 — 销售订单（含金额和客户名）

```
query_bill_all(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FDocumentStatus,FAllAmount,FCustId.FName",
  filter_string="FDate >= 'TODAY' AND FDate < 'TOMORROW'",
  max_rows=2000
)
```

> 将 `TODAY` / `TOMORROW` 替换为实际日期，如 `'2026-03-02'` / `'2026-03-03'`。
> **必须用 `query_bill_all`** 而非 `query_bill_json(top_count=...)` — 当日数据量大时展开行数膨胀会触发截断，`top_count=100` 需要多轮翻页且可能因 1MB 限制丢失数据。`query_bill_all` 自动翻页，`exhausted: true` 表示完整返回。

**注意：** FAllAmount 是行级字段，同一 FBillNo 多行会重复。统计订单总额时需按 FBillNo 分组去重后求和。

### Step 2 — 销售出库单（含开单人和仓库）

```
query_bill_all(
  form_id="SAL_OUTSTOCK",
  field_keys="FBillNo,FCreateDate,FDocumentStatus,FCreatorId.FName,FStockId.FName",
  filter_string="FCreateDate >= 'TODAY' AND FCreateDate < 'TOMORROW'",
  max_rows=2000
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
  max_rows=2000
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
  max_rows=2000
)
```

> 阈值 `50` 根据实际业务调整。查零库存用 `FBaseQty = 0`。
> **低库存必须带 `FBaseQty > 0`** —— 不加这个下界会把负库存（盘盈盘亏未处理的行）
> 一起算成「低库存」，给出的预警数字会变多且不可解释。负库存应单独查
> `FBaseQty < 0` 并作为异常项汇报。
> **数量口径**：`FBaseQty` 是基本单位数量，与界面「库存量（基本单位）」一致；
> 若用户口径是「库存量（主单位）」，应改用 `FQty`（详见 `verified-fields.md` §六）。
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
  max_rows=2000
)
```

> 与 Step 2 同理用 `query_bill_all`：按开单人分组要做的是**聚合**，行数不够就直接
> 得到错误的排名。`top_count=200` 在出库单多的日子会截断，且截断点与开单人分布无关。

---

## FAllAmount 去重处理方法

销售订单的 `FAllAmount` 是行级字段，直接求和会导致金额翻倍。处理逻辑：

1. 查询返回数据后，按 `FBillNo` 分组
2. 每组内对 `FAllAmount` 求和 = 该订单的含税总金额
3. 再对所有订单总额求和 = 当日销售总额

**示例伪代码：**
```python
orders = {}
for row in result:
    bill_no = row["FBillNo"]
    if bill_no not in orders:
        orders[bill_no] = {"customer": row["FCustId.FName"], "amount": 0}
    orders[bill_no]["amount"] += row["FAllAmount"]

total = sum(o["amount"] for o in orders.values())
```

---

## 日报排除规则

- **内部采购单**：如系统中有内部调拨/自购客户，金额通常为 0，做经营统计时建议排除
- 可在 filter_string 中追加：`AND FCustId.FName not like '%内部客户关键词%'`（替换为实际的内部客户名称特征）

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
