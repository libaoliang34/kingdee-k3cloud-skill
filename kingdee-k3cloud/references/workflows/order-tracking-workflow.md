# 订单全生命周期追踪

销售和采购订单从创建到完结的全流程查询，包括逾期预警和未关闭订单追踪。

> **本文件负责：** 销售/采购上下游单据链的追踪顺序、各环节用哪张表单与哪些字段、
> 未关闭与逾期的判据。
>
> **本文件不负责：** 销售金额口径（→ `references/rules/sales-business-rules.md`）、字段可用性
> （→ `references/shared/field-reference.md`）。注意采购侧金额字段与销售侧不同，不要照抄。
>
> ⚠️ 不同单据的客户/供应商字段名不同，务必核对本文件中的字段名。

---

## 一、销售全流程追踪

### 流程链
```
销售订单(SAL_SaleOrder) → 发货通知(SAL_DELIVERYNOTICE) → 销售出库(SAL_OUTSTOCK) → 收款(AR_receiveBill)
```

### Step 1 — 查销售订单
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FAllAmount_LC,FAmount_LC,FTaxAmount_LC,FDocumentStatus,FCloseStatus,FDeliveryDate",
  filter_string="FDate >= '起始日期' AND FDate < '结束日期'",
  top_count=500
)
```

- **FCloseStatus**: `A` = 未关闭（流程未完结），`B` = 已关闭（流程完结）
- **FDocumentStatus**: `C` = 已审核

### Step 2 — 查发货通知
```
query_bill_json(
  form_id="SAL_DELIVERYNOTICE",
  field_keys="FBillNo,FDate,FDocumentStatus,FCustomerID.FName",
  filter_string="FDate >= '起始日期' AND FDate < '结束日期'",
  top_count=500
)
```

> ⚠️ 发货通知客户字段是 **`FCustomerID.FName`**，不是 `FCustId.FName`！

### Step 3 — 查销售出库
```
query_bill_json(
  form_id="SAL_OUTSTOCK",
  field_keys="FBillNo,FCreateDate,FDocumentStatus,FCreatorId.FName,FStockId.FName",
  filter_string="FCreateDate >= '起始日期' AND FCreateDate < '结束日期'",
  top_count=500
)
```

> 出库单推荐用 `FCreateDate` 过滤。注意：SAL_OUTSTOCK 中**无** `FCustId.FName` 字段；
> 客户字段在本部署是 `FCustomerID.FName`（换部署先用 `query_metadata` 确认）。

### Step 4 — 查收款单
```
query_bill_json(
  form_id="AR_receiveBill",
  field_keys="FBillNo,FDATE,FDOCUMENTSTATUS,FRECAMOUNT,FREALRECAMOUNT_H",
  filter_string="FDATE >= '起始日期' AND FDATE < '结束日期'",
  top_count=500
)
```

- **`FDATE` / `FDOCUMENTSTATUS`**: 这张单据的日期与状态键是**全大写**（与销售单据的
  `FDate` / `FDocumentStatus` 不同 —— 别照抄销售模板）。
- **`FRECAMOUNT`**: 收款金额（本位币，表头级）。
- **`FREALRECAMOUNT_H`**: 实收金额（本位币，表头级）。
- `FCONTACTUNIT` 存的是客户**内码整数**，不是名称字段 —— **不能拼 `.FName`**，
  也不能当字符串过滤。要按客户筛，先在 `BD_Customer` 查到内码再
  `FCONTACTUNIT = <内码>`。

---

## 二、采购全流程追踪

### 流程链
```
采购订单(PUR_PurchaseOrder) → 采购入库(STK_InStock) → 付款(AP_PAYBILL)
```

### Step 1 — 查采购订单
```
query_bill_json(
  form_id="PUR_PurchaseOrder",
  field_keys="FBillNo,FDate,FDocumentStatus,FSupplierId.FName,FMaterialId.FName,FQty,FAllAmount,FCloseStatus",
  filter_string="FDate >= '起始日期' AND FDate < '结束日期'",
  top_count=500
)
```

### Step 2 — 查采购入库
```
query_bill_json(
  form_id="STK_InStock",
  field_keys="FBillNo,FDate,FDocumentStatus",
  filter_string="FDate >= '起始日期' AND FDate < '结束日期'",
  top_count=500
)
```

### Step 3 — 查付款单
```
query_bill_json(
  form_id="AP_PAYBILL",
  field_keys="FBillNo,FDATE,FDOCUMENTSTATUS,FPAYAMOUNT,FREALPAYAMOUNT_H",
  filter_string="FDATE >= '起始日期' AND FDATE < '结束日期'",
  top_count=500
)
```

- **`FDATE` / `FDOCUMENTSTATUS`**: 全大写，与销售单据的驼峰拼法不同。
- **`FPAYAMOUNT`**: 付款金额（本位币，表头级）。
- **`FREALPAYAMOUNT_H`**: 实付金额（本位币，表头级）。
- `FCONTACTUNIT` 存的是供应商**内码整数**，**不能拼 `.FName`**，也不能当字符串过滤。

---

## 三、未关闭订单追踪

### 销售订单未关闭（待发货/待收款）
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FAllAmount_LC,FAmount_LC,FTaxAmount_LC,FDocumentStatus,FCloseStatus,FDeliveryDate",
  filter_string="FCloseStatus = 'A' AND FDocumentStatus = 'C'",
  top_count=500
)
```

> `FCloseStatus = 'A'` + `FDocumentStatus = 'C'`：已审核但未关闭的订单，即流程未走完。

### 采购订单未关闭（待入库/待付款）
```
query_bill_json(
  form_id="PUR_PurchaseOrder",
  field_keys="FBillNo,FDate,FSupplierId.FName,FMaterialId.FName,FQty,FDocumentStatus,FCloseStatus",
  filter_string="FCloseStatus = 'A' AND FDocumentStatus = 'C'",
  top_count=500
)
```

---

## 四、逾期交货预警

查找已审核、未关闭、且交货日期已过期的销售订单：

```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FDeliveryDate,FAllAmount_LC,FAmount_LC,FTaxAmount_LC,FCloseStatus",
  filter_string="FCloseStatus = 'A' AND FDocumentStatus = 'C' AND FDeliveryDate < '当前日期'",
  top_count=500
)
```

### 推荐输出
```
⚠️ 逾期交货预警（截至 2026-03-02）

| 订单号 | 客户 | 业务员 | 交货日期 | 逾期天数 | 价税合计 | 不含税 |
|--------|------|--------|----------|----------|----------|--------|
| XSDD... | XX客户 | 业务员A | 2026-02-20 | 10天 | ¥25,000 | ¥22,124 |
共 N 笔订单逾期，价税合计 ¥XXX / 不含税 ¥XXX（税额 ¥XXX）
```

---

## 五、待审核单据汇总

一次性查询各模块待审核单据，适合做每日工作待办提醒：

```
# 销售订单待审核
filter_string="FDocumentStatus = 'B'"

# 采购订单待审核
filter_string="FDocumentStatus = 'B'"
```

> `FDocumentStatus = 'B'` = 审核中（已提交待审核）

---

## 六、字段差异速查

不同单据中"客户/供应商"字段名不同，极易混淆：

| 单据 | 客户/供应商字段 | 金额字段（本位币，行级） |
|------|----------------|----------|
| SAL_SaleOrder | `FCustId.FName` | `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC` |
| SAL_DELIVERYNOTICE | `FCustomerID.FName` | `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC` |
| SAL_OUTSTOCK | `FCustomerID.FName`（本部署实测；换部署须验证） | `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC`（同销售订单） |
| PUR_PurchaseOrder | `FSupplierId.FName` | `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC`（同销售订单） |
| STK_InStock | — | `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC`（同销售订单） |
| AR_receivable | `FCUSTOMERID.FName` | **另一套**：`FALLAMOUNT_D` / `FNOTAXAMOUNT_D` / `FTAXAMOUNT_D` |
| AR_receiveBill | `FContactUnit`（整数 ID，不能拼 `.FName`） | 仅**表头**总额 `FRECAMOUNT`（本位币）/ `FRECAMOUNTFOR`（原币），无税额拆分 |
| AP_PAYBILL | `FCONTACTUNIT`（整数 ID，不能拼 `.FName`） | 仅**表头**总额 `FPAYAMOUNT`（本位币）/ `FPAYAMOUNTFOR`（原币），无税额拆分 |

### ⚠️ 高频易错点
1. **发货通知 / 销售出库**用 `FCustomerID.FName`，**不是** `FCustId.FName`
2. **销售订单**用 `FCustId.FName`——跨表单时字段名会变，换表必先 `query_metadata`
3. **收款/付款**的总额是 `FRECAMOUNT` / `FPAYAMOUNT`（表头级）。这两张单据**没有
   三金额结构**（不含税/税额恒为 0），只报总额，不要套 `价税 = 不含税 + 税额`。
   ⚠️ `FRECTOTALAMOUNTFOR` / `FPAYTOTALAMOUNTFOR` 是**表体的应收/应付金额**，不是总额。
4. **销售/采购/出入库/发货通知的金额字段完全同名**（`FAllAmount_LC` / `FAmount_LC` /
   `FTaxAmount_LC`），可以直接套用；**应收单是另一套且方向相反**，详见
   `references/shared/field-reference.md` §十三
