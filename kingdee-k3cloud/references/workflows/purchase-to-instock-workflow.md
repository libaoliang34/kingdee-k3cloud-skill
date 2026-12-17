# 采购与入库查询工作流

从「我要看采购订单」到「这批货到哪了」的取数路径：采购申请 → 采购订单 → 收料通知
→ 采购入库 → 退料。单据之间的推进关系是本文件的主线，字段清单在对象字典里。

> **本文件负责：** 采购侧的单据链路、每张单该用哪个 `form_id`、到货/在途怎么算、
> 采购与库存的口径边界。
>
> **本文件不负责：** 字段是否存在（→ `references/objects/fields/<form_id>.md`）、
> 金额字段层次（→ `references/shared/field-reference.md` §十三）、
> 库存余量（→ `references/workflows/inventory-analysis-workflow.md`）、
> 应付与核销（→ `references/workflows/reconciliation-workflow.md`）。

---

## 一、单据链路（先认清在哪一环）

```
采购申请单 PUR_Requisition
      ↓ 下推
采购订单   PUR_PurchaseOrder        ← 承诺：订了什么、多少钱、几时到
      ↓ 下推
收料通知单 PUR_ReceiveBill          ← 通知：货要来了（可不到货）
      ↓ 下推
采购入库单 STK_InStock              ← 事实：货进仓了，库存增加
      ↓ 可能
采购退料单 PUR_MRBill / 采购退料申请单 PUR_MRBApp
```

**「在途 / 未到货」= 采购订单数量 − 已入库数量。** 两边单位可能不同（订单按采购
单位、入库按库存单位），跨单位累加必须先换算；只统计主单位 `FQty` 时才可直接相减。

| 问题 | 用哪张单 |
|---|---|
| 订了多少、还没到多少 | `PUR_PurchaseOrder` |
| 货到了没有（在途跟踪） | `PUR_ReceiveBill` → `STK_InStock` |
| 这个月实际入库多少 | `STK_InStock` |
| 供应商交期表现 | `PUR_PurchaseOrder` 的承诺日期 vs `STK_InStock` 实际入库日期 |
| 该付多少钱 | 应付单 `AP_PAYABLE`（**不是**采购订单） |

---

## 二、采购订单

```text
form_id    PUR_PurchaseOrder     ✅ 实测（表名 T_PUR_POORDER 推不出这个 ID）
日期键     FDate
状态键     FDocumentStatus
编号键     FBillNo
排序键     FID ASC
字段清单   references/objects/fields/PUR_PurchaseOrder.md
```

```text
query_bill_to_file(
  form_id="PUR_PurchaseOrder",
  field_keys="FBillNo,FDate,FDocumentStatus,FSupplierId.FName,FMaterialId.FNumber,FMaterialId.FName,FQty,FPrice,FAllAmount_LC",
  filter_string="FDate >= '2026-01-01' AND FDate < '2026-02-01'",
  order_string="FID ASC",
  output_path="po_202601.ndjson"
)
```

> **明细在单据体**：`FMaterialId` / `FQty` / `FPrice` 是行级，按 `FBillNo` 去重求和
> 会漏行。表头金额用 `FBillAllAmount_LC`。

**常见口径陷阱**

| 现象 | 真相 |
|---|---|
| 采购订单数量能查到、金额为 0 | `FPrice` 未维护（框架合同/一次性合同常见），不是字段错 |
| `FQty` 与库存数量对不上 | 采购单位 ≠ 库存单位，`FQty` 是**采购单位**数量 |
| 状态筛选少了单 | `FDocumentStatus` 是审核状态（`A` 创建 / `B` 审核中 / `C` 已审核 / `D` 重新审核），**关闭状态**另有 `FCloseStatus` |

---

## 三、收料通知单（在途）

```text
form_id    PUR_ReceiveBill       ✅ 实测（T_PUR_RECEIVE 推不出）
日期键     FDate
状态键     FDocumentStatus
排序键     FID ASC
字段清单   references/objects/fields/PUR_ReceiveBill.md
```

收料通知单是「货在路上」的凭证，**它不代表库存增加**。要入库数量必须查
`STK_InStock`。两者靠入库单的源单字段关联（本账套实测 2026-12-17）：

| 入库单上的键 | 含义 | 指向 |
|---|---|---|
| `FSRCBillNo` | 源单编号 | 收料通知单 / 采购订单的 `FBillNo` |
| `FSRCBILLTYPEID` | 源单类型 | 区分源单是哪张表单 |
| `FSRCRowId` | 源单行内码 | 精确到行，跨单对账要用它 |

> 元数据里的写法是 `FSRCBillNo`（`SRC` 全大写、`ill` 小写），照它抄。写成 `FSrcBillNo`
> 也照样能查到（名称匹配大小写不敏感，实测两边互查都成功），所以**拼错不会报错** ——
> 代价只是按字段名 grep 文档时对不上。
>
> ⚠️ **不要**把收料通知单当入库统计。以它为口径算出的「本月入库」会**高估**（通知
> 了但没到货）或**重复**（一张通知分多次入库）。

---

## 四、采购入库单

```text
form_id    STK_InStock           ✅ 实测（与 AP_STKINSTOCK 视图区分）
日期键     FDate
状态键     FDocumentStatus
排序键     FID ASC
字段清单   references/objects/fields/STK_InStock.md
```

```text
query_bill_to_file(
  form_id="STK_InStock",
  field_keys="FBillNo,FDate,FSupplierId.FName,FMaterialId.FNumber,FMaterialId.FName,FRealQty,FStockId.FName",
  filter_string="FDate >= '2026-06-01' AND FDate < '2026-07-01'",
  order_string="FID ASC",
  output_path="instock_202606.ndjson"
)
```

**字段实测（2026-12-17）**

| 键 | 含义 | 状态 |
|---|---|---|
| `FRealQty` | 实收数量（行级） | ✅ 可用 |
| `FMaterialId.FNumber` / `.FName` | 物料编号 / 名称 | ✅ 可用 |
| `FPurQty` | 采购数量 | ❌ 不存在，用 `FRealQty` |
| `FQty` | 库存数量 | 行级，与 `FRealQty` 可能不等（有损耗/拒收时） |

> **财务侧同名视图不要用。** `AP_STKINSTOCK`（`V_AP_STKINSTOCK`）只有 11 个字段，
> 是应付模块的联查视图；真实表单是 `STK_InStock`（297 个字段）。对象字典按「`T_*`
> 主表优先、字段多者胜」去重，保留的就是真实表单。

---

## 五、采购退料

| 场景 | form_id | 说明 |
|---|---|---|
| 退料申请（还没退） | `PUR_MRAPP` ✅ | 退料通知单/退料申请单，数量键 `FMRAPPQTY`（申请退的数量） |
| 退料执行（已退，库存减少） | `PUR_MRB` ✅ | 采购退料单，276 个字段 |
| 期初退料（建账用） | `PUR_InitMRS` ✅ | 只用于历史数据 |

字段清单：`references/objects/fields/PUR_MRB.md`、`PUR_MRAPP.md`。

> ⚠️ 这两张单的 `form_id` **推不出来**：表名是 `T_PUR_MRAPP` / `T_PUR_MRB`，按去前缀
> 规则会得到 `PUR_MRAPP`（碰巧对）和 `PUR_MRB`（碰巧对），但同模块的
> `PUR_PurchaseOrder`、`PUR_ReceiveBill` 则完全推不出。不要靠规律猜，查
> `references/objects/index.md` 的 `✅` 标记。

退料数量在库存侧**是独立单据、正数**，不是红字入库。统计净入库时要**减去**退料
数量，而不是指望 `STK_InStock` 里出现负数：

```
净入库 = Σ STK_InStock.FRealQty − Σ PUR_MRB.FBaseReplayQty
```

**退料单的数量键与入库单不同名**（实测 2026-12-17，30 行样本）：

| 单据 | 数量键 | 备注 |
|---|---|---|
| `STK_InStock` | `FRealQty` | 实收数量 |
| `PUR_MRB` | `FBaseReplayQty` | 退料数量（基本单位），30/30 非零 |
| `PUR_MRAPP` | `FMRAPPQTY` | 申请退的数量，不是实退 |

> 🔴 **`PUR_MRB` 上有一堆「看起来像数量」的键全是 0**：`FBasePOQty`（采购数量）、
> `FExtAuxUnitQty`（实退数量·辅单位）、`F_BGP_BaseApplyQty`（申请退货数量）在本账套
> 30 行样本里**全部为 0**。只有 `FBaseReplayQty`（基本补料数量）与 `FBaseAPJoinQty`、
> `FBaseKeapamtQty` 有值。
>
> 这类字段**不会报错**，只会让你算出 0 —— 比 500 难发现。取数后必须抽一行看是否
> 非零（`references/shared/mcp-result-contract.md` 的完整性校验）。
>
> 换单据**必须**重新查字段清单，别把 `FRealQty` 搬过来 —— 这是本账套里最常见的
> 500 来源之一。
>
> 文档历史里有过「退料会以负数进 `STK_InStock`」的假设，**未成立**。两者是不同
> `form_id`，混在一起统计会漏掉退料。

---

## 六、供应商视角的三个常用组合

**1. 某供应商本月到货多少**
```text
STK_InStock，filter: FSupplierId.FNumber = '<编码>' AND FDate 在本月
→ Σ FRealQty（按物料分组）
```

**2. 某供应商未交付多少（在途）**
```text
PUR_PurchaseOrder（已审核、未关闭）− 已入库
→ 需按 FBillNo + 行号关联，不能只按物料汇总（同物料多单会串）
```

**3. 采购价格趋势**
```text
PUR_PurchaseOrder，field_keys 取 FMaterialId.FNumber + FPrice + FDate
→ 按物料 + 月份分组取加权均价（Σ 金额 / Σ 数量），不要取单价平均值
```

> 加权均价用行级金额 ÷ 行级数量；单价算术平均会被大单/小单等权，结果失真。

---

## 七、跨模块边界

| 想知道 | 别在采购侧找 | 去这里 |
|---|---|---|
| 应付多少、付了没 | `PUR_PurchaseOrder` 没有核销信息 | 应付单 `AP_PAYABLE` + 付款单 `AP_PAYBILL` |
| 存货成本、单位成本 | 采购订单价格 ≠ 入库成本 | `cost.md` 域（存货核算） |
| 现在还有多少库存 | 采购入库是流水，不是余额 | 即时库存 `STK_Inventory` |
| 暂估应付 | 财务口径，不在采购单上 | `finance-ap.md` 域 |
