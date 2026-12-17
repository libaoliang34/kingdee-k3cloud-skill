# 字段参考（多部署样本汇编）

> **本文件负责：** 各表单有哪些字段**不能用**、为什么（500 / 静默错数）、字段级命名
> 陷阱（引用后缀 `.FName` / 辅助资料 `.FDataValue` / 弹性字段 / 行级 vs 表头级 /
> 跨表单差异）。
>
> **本文件不负责：** 某个 `form_id` **有哪些字段**（→ `references/objects/fields/<form_id>.md`）。
> 字典是从本账套元数据导出生成的**完整字段清单**，按实体分节，比本文的示例表全；
> 但字典**不含**「会 500」「该用哪个」「引用后缀怎么拼」这三类判断 —— 那正是本文的
> 存在理由。
>
> 业务口径 → `references/rules/sales-business-rules.md`；查询与导出策略 →
> `references/shared/large-query-strategy.md`；错误归因 →
> `references/shared/common-errors.md`；`FilterString` 两种形式 →
> `references/shared/filter-string-forms.md`。

## 与对象字典的分工（先看这张表，省一次全文件搜索）

| 想知道 | 去哪个文件 |
|---|---|
| 这张单**有哪些字段**（含明细字段、按实体分组） | `references/objects/fields/<form_id>.md` |
| 这个字段**是行级还是表头级** | 同上 —— 看它落在哪个实体节：`订单明细` 节 = 行级，`基本信息` 节 = 表头级 |
| 这个字段**能不能用**、会不会 500 | **本文件** §一–§十的「❌ 禁用字段」 |
| 引用字段**后缀怎么拼**（`.FName` / `.FNumber` / `.FDataValue`） | **本文件** §十一（字典只有裸键名，**没有**点号路径） |
| 金额**该用哪个、要不要去重** | **本文件** §十三 |

> 字典的字段表只有 `标识 / 标题 / 类型 / 常用` 四列，**没有**「行级表头级」这一列
> —— 层次靠实体分节表达。这是刻意设计：金蝶的 `_H` / `_D` / `_E` 后缀规律反例太多，
> 按实体分节比按后缀猜可靠。

## 🔴 先读这条：本文件不是"本实例已验证"

本文件是**多套部署的实测记录合并**的，各章节的"已验证"指的不是同一个实例。
**把这里的表当本实例依据，会写出必然 500 的键。**

| 章节 | 实测来源 | 用前要不要再验 |
|---|---|---|
| 一、二、三（SAL_SaleOrder 表头/表体、SAL_OUTSTOCK） | 作者部署（2026-11 实测） | 标准字段可直接用；自定义字段先验 |
| 四、五（STK_InStock、PUR_PurchaseOrder） | 作者部署 | 要，换部署时先 `query_metadata` |
| 六、七/八（STK_Inventory、BD_Customer/AR_receiveBill） | 作者部署 | 要，自定义字段先验 |
| 九、十（BD_MATERIAL 自定义、BD_Supplier） | 作者早期客户部署（纺织业：纱线/缸号/色号） | 要，弹性字段与自定义前缀几乎必不同 |

**判定一个字段能不能用，只有两条路：**

1. 本次 `query_metadata(form_id)` 返回的 `Key` 里有它；
2. **本部署的** `references/shared/account-facts.md` 里有记录（那才是"本实例已验证"）。

凡是 `F_JR_*` / `F_TRPN_*` 前缀、`FF100001` 这类弹性子字段、以及 29 列网格里第
6/9/12/13/29 列的自定义字段，都当成"必须先用 `query_metadata` 验一遍"的信号。

每套部署的实测结论请写到**自己的** `references/shared/account-facts.md`（已在
`.gitignore`），不要把私有部署细节提交进本仓库。

---

## 目录

1. [销售订单 SAL_SaleOrder](#一销售订单-sal_saleorder)
2. [销售订单明细字段（表体）](#二销售订单明细字段表体)
3. [销售出库单 SAL_OUTSTOCK](#三销售出库单-sal_outstock)
4. [采购入库单 STK_InStock](#四采购入库单-stk_instock)
5. [采购订单 PUR_PurchaseOrder](#五采购订单-pur_purchaseorder)
6. [库存查询 STK_Inventory](#六库存查询-stk_inventory)
7. [客户 BD_Customer](#七客户-bd_customer)
8. [收款单 AR_receiveBill](#八收款单-ar_receivebill)
9. [物料 BD_MATERIAL](#九物料-bd_material)
10. [供应商 BD_Supplier](#十供应商-bd_supplier)
11. [跨表单通用陷阱（字段级）](#十一跨表单通用陷阱字段级)
12. [字段级的隐蔽失败](#十二字段级的隐蔽失败)
13. [跨单据金额字段矩阵](#十三跨单据金额字段矩阵价税合计--不含税--税额)

---

## 一、销售订单 SAL_SaleOrder

> ⚠️ 以下规则仅适用于 SAL_SaleOrder（销售订单）

### ✅ 已验证可用字段

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FBillNo` | 单据编号 | 格式取决于部署配置，如 `XSDD2602000001` |
| `FDate` | 单据日期 | 业务日期，手填 |
| `FCreateDate` | 创建时间 | 系统自动，精确到毫秒 |
| `FDocumentStatus` | 单据状态 | Z=暂存, A=创建, B=审核中, C=已审核; **D 的语义因表单而异**：`SAL_SaleOrder` 为 `重新审核`，应收单为 `作废`。查询时以 `query_metadata` 返回的 `Extends` 为准。 |
| `FAllAmount` | 含税合计 | ⚠️ **行级字段**，同一单号多行会重复 |
| `FAmount` | 未税金额（**行级**，原币） | 实测 2026-12-17：同一单逐行不同；表头级是 `FBillAmount_LC`（各行恒同） |
| `FTaxAmount` | 税额 | 表头级 |
| `FCustId.FName` | 客户名称 | 关联字段 |
| `FCustId.FNumber` | 客户编号 | 关联字段 |
| `FSalerId.FName` | 业务员名称 | 关联字段 |
| `FSaleDeptId.FName` | 销售部门 | 关联字段 |
| `FSaleOrgId.FName` | 销售组织 | 关联字段 |
| `FLocalCurrId.FName` | 本位币 | |
| `FCreatorId.FName` | 创建人 | |
| `FApproverId.FName` | 审核人 | |
| `FApproveDate` | 审核日期 | |

### ❌ 禁用字段（会触发 500）

| 错误字段名 | 正确替代 |
|-----------|---------|
| `FCustomerID` | `FCustId.FName` 或 `FCustId.FNumber` |
| `FCustomerId` | 同上（大小写也不对） |
| `FSaleAmount` | `FAllAmount`（行级·价税合计）或 `FAmount`（行级·未税）；表头级用 `FBillAllAmount_LC` / `FBillAmount_LC` |
| `FApproveStatus` | `FDocumentStatus` |
| `FSaleOrderEntry` | 非字段名，明细通过行级重复记录体现 |
| `FTotalAmount` | 不存在，需按 FBillNo 分组自行汇总 |

### ⚠️ FAllAmount 重要说明

`FAllAmount` 是**行级**字段：同一订单有多行商品时，每行返回的是**该行的金额**。
查询结果中同一 `FBillNo` 会出现多条记录，每条金额不同。

**正确做法：直接对所有行的 `FAllAmount` 求和。** 行级金额相加就是订单总额，**不要**
按 `FBillNo` 去重 —— 去重会只保留一行，把其余行的金额丢掉。

```
订单总额 = Σ FAllAmount            # ✅ 行级，直接加
```

### ⚠️ 行级 vs 表头级：先查 §十三，再用两行自测

**每个金额字段属于哪一层，唯一依据是 §十三「跨单据金额字段矩阵」。** 那里逐张单据
标好了行级与表头级两套字段名（价税合计 / 不含税 / 税额），不要凭字段名猜层次。

矩阵**没有**列出的字段（如日期、状态、分类），用两行自测：取同一 `FBillNo` 的两行，

- 两个值**不同** → 行级 → 直接加
- 两个值**相同** → 表头级 → 先按 `FBillNo` 去重再算

> 常见错误：把「按 FBillNo 去重」套到 `FAllAmount_LC` 上，导致多行订单只算了第一行的
> 金额，**总额严重偏低且不报错**。这是本 Skill 历史上出现过的最严重口径错误。
> 反方向同样致命：对表头级字段（如 `FBillAllAmount_LC`）逐行求和，会按行数**倍算**。

---

## 二、销售订单明细字段（表体）

> ⚠️ 以下规则仅适用于 SAL_SaleOrder（销售订单）表体行级字段

以下字段在 `query_bill_json` 中直接使用，返回行级展开数据：

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FSeq` | 行号 | |
| `FMaterialId.FNumber` | 物料编码 | |
| `FMaterialId.FName` | 物料名称 | |
| `FMaterialId.FSpecification` | 规格型号 | |
| `FQty` | 数量 | |
| `FUnitId.FName` | 计量单位 | |
| `FPrice` | 未税单价 | |
| `FTaxPrice` | 含税单价 | |
| `FAmount` | 行未税金额（原币） | 本位币用 `FAmount_LC`，见 §十三 |
| `FTaxAmount` | 表头税额（逐行重复，**不是**行级） | 行级税额用 `FEntryTaxAmount`，见 §十三 |
| `FAllAmount` | 行含税金额（原币） | 本位币用 `FAllAmount_LC`，见 §十三 |
| `FLot.FNumber` | 批次号 | |
| `FStockId.FName` | 仓库名称 | |
| `FStockLocId.FNumber` | 库位编码 | |
| `FDeliveryDate` | 交货日期 | |

> **键名随部署而变**：上表是本项目作者环境的实测结果。其他部署常见差异（都已实测踩过）：
> 单位可能是 `FUnitID`（大写 ID，`FUnitId` 不存在）、行税额可能是 `FEntryTaxAmount`
> 而非 `FTaxAmount`、表体仓库可能是 `FSOStockId` / `FSOStockLocalId` 而非
> `FStockId` / `FStockLocId`、行号字段 `FSeq` 可能整个表单都没有。
> **换部署时先用 `query_metadata("SAL_SaleOrder")` 核对，不要照搬上表。**

### 销售订单默认 29 列网格（用户口径）

用户问"销售订单"但没指定字段时，默认返回下面这套 29 列网格，而不是随意三列。
"用户口径"列就是交付时 CSV / Excel 的表头顺序。

| # | 用户口径 | field_keys | 实体 | 说明 |
|---|---|---|---|---|
| 1 | 单据类型 | `FBillTypeID.FName` | FBillHead | |
| 2 | 单据编号 | `FBillNo` | FBillHead | |
| 3 | 销售日期 | `FDate` | FBillHead | |
| 4 | 单据状态 | `FDocumentStatus` | FBillHead | Z/A/B/C/D |
| 5 | 客户 | `FCustId.FName` | FBillHead | |
| 6 | 出库状态 | `F_BGP_OutStatus` | FBillHead | ⚠️ 自定义字段，见下 |
| 7 | 销售组织 | `FSaleOrgId.FName` | FBillHead | |
| 8 | 销售部门 | `FSaleDeptId.FName` | FBillHead | |
| 9 | 区域 | `F_BGP_ASSISTANT.FDataValue` | FBillHead | ⚠️ 自定义 + 辅助资料，见下 |
| 10 | 销售员 | `FSalerId.FName` | FBillHead | |
| 11 | 收货方 | `FReceiveId.FName` | FBillHead | |
| 12 | 销售方式 | `F_KDF_XSFS.FDataValue` | FBillHead | ⚠️ 自定义 + 辅助资料，见下 |
| 13 | **销售类型** | **`F_BGP_COMBO`** | FBillHead | ✅ 已验证（自定义下拉）；≈`F_BGP_Combo`，写全大写 |
| 14 | 商品编码 | `FMaterialId.FNumber` | FSaleOrderEntry | |
| 15 | 商品名称 | `FMaterialId.FName` | FSaleOrderEntry | |
| 16 | 规格型号 | `FMaterialId.FSpecification` | FSaleOrderEntry | 语义随部署变化 |
| 17 | 存货类别 | `FMaterialId.FCategoryID` | FSaleOrderEntry | 已返回显示名，**不加 `.FName`** |
| 18 | 销售单位 | `FUnitID.FName` | FSaleOrderEntry | 大写 `FUnitID` |
| 19 | 数量 | `FQty` | FSaleOrderEntry | |
| 20 | 单价 | `FPrice` | FSaleOrderEntry | |
| 21 | 含税单价 | `FTaxPrice` | FSaleOrderEntry | |
| 22 | 税率% | `FEntryTaxRate` | FSaleOrderEntry | |
| 23 | 税额 | `FEntryTaxAmount` | FSaleOrderEntry | 行级税额（原币）。表体另有 `FTaxAmount`，但那是表头税额的重复值 |
| 24 | 金额 | `FAmount` | FSaleOrderEntry | 行级不含税（原币） |
| 25 | 价税合计 | `FAllAmount` | FSaleOrderEntry | 行级含税（原币），**直接求和，不去重** |
| 26 | 税额（本位币） | `FTaxAmount_LC` | FSaleOrderEntry | `IsViewVisible=false` 但可查；**金额三项之一** |
| 27 | 金额（本位币） | `FAmount_LC` | FSaleOrderEntry | 同上；**金额三项之一** |
| 28 | 价税合计（本位币） | `FAllAmount_LC` | FSaleOrderEntry | 同上；**金额三项之一** |
| 29 | 分类 | `F_BGP_BigClass.FName` | FSaleOrderEntry | ⚠️ 自定义字段，见下 |

> **金额三项**（26/27/28 列）在**统计口径**里通常只取这三列，不必把 23/24/25 的原币列
> 一起导出——除非用户明确要看原币。三项恒等（`26+27=28`）见 §13.4。

⚠️ 第 6、9、12、13、29 列是**该公司部署的自定义字段**（前缀 `F_BGP_` / `F_KDF_`），
其他部署几乎一定不同。换部署时用 `query_metadata("SAL_SaleOrder")` 按前缀发现，
把映射补到自己的 `references/shared/account-facts.md`。前 5、7、8、10-27 列是金蝶标准字段，通用。

**直接可用的整串（本作者部署实测跑通）：**

```
FBillTypeID.FName,FBillNo,FDate,FDocumentStatus,FCustId.FName,F_BGP_OutStatus,FSaleOrgId.FName,FSaleDeptId.FName,F_BGP_ASSISTANT.FDataValue,FSalerId.FName,FReceiveId.FName,F_KDF_XSFS.FDataValue,F_BGP_COMBO,FMaterialId.FNumber,FMaterialId.FName,FMaterialId.FSpecification,FMaterialId.FCategoryID,FUnitID.FName,FQty,FPrice,FTaxPrice,FEntryTaxRate,FEntryTaxAmount,FAmount,FAllAmount,FTaxAmount_LC,FAmount_LC,FAllAmount_LC,F_BGP_BigClass.FName
```

### ✅ 销售类型 `F_BGP_COMBO`（已验证）

| 中文名 | FieldName（写 `field_keys`） | Key（元数据） | 所在表 |
|---|---|---|---|
| 销售类型 | `F_BGP_COMBO` | `F_BGP_Combo` | `SAL_SaleOrder`（`T_SAL_ORDER` 表头） |

- 这是**客户自定义下拉字段**，不是金蝶标准字段；换部署时可能不存在。
- **`field_keys` 里写全大写 `F_BGP_COMBO`**。Key 列的 `F_BGP_Combo` 是元数据标识，
  直接拿去做查询键可能报"字段不存在"。
- 枚举值（含"换货订单"对应哪个）必须取 `query_metadata("SAL_SaleOrder")` 的
  `Extends`，**不要猜**。
- 与 `FBillTypeID`（单据类型）、`F_KDF_XSFS`（销售方式）是**三个不同字段**，
  不要互相替代。销售口径见 `references/rules/sales-business-rules.md` §三。

**汇总会覆盖网格**：用户要的是 汇总 / 分析 / 排名 / 趋势 / 对比 时，只查计算所需的列，
在代码里聚合，回答结论与口径，不要把 29 列原样倾倒。

### 辅助资料（type 231）必须用 `.FDataValue`

辅助资料字段（`BOS_ASSISTANTDATA_SELECT`，ElementType 231）的显示名后缀是
**`.FDataValue`**，不是 `.FName`。写成 `.FName` 会得到：

```
元数据中标识为F_BGP_ASSISTANT的字段上的引用字段FName不存在
```

普通引用字段（type 127，如 `FCustId`、`FSalerId`、`FMaterialId`、`FUnitID`、
`F_BGP_BigClass`）才用 `.FName` / `.FNumber`。判断方法：`query_metadata` 里看该字段的
ElementType 或 `LookUpObject` 指向的是基础资料还是辅助资料。

### `FMaterialId.FCategoryID` 已经返回分类显示名

存货类别用 `FMaterialId.FCategoryID`，直接返回 `B156`、`RGP定制片` 这类**显示名**。
**不要**再拼 `.FName` —— `FMaterialId.FCategoryID.FName` 是两级嵌套，会被拒绝：

```
元数据中标识为FMaterialId的字段上的引用字段FCategoryID.FName不存在
```

注意与 `BD_MATERIAL` 侧相反：在物料表单上 `FCategoryID.FName` / `FCategoryID.FNumber`
都是可用的。另外，存货类别（`FCategoryID`）和「分类」（`F_BGP_BigClass`，业务大类）
不是同一列。

### 四级分类：单据明细上可直接取 / 直接过滤（实测）

在产品分类体系落地的部署里，**单据明细行可以直接用嵌套字段取值并过滤**，
不需要先查 `BD_MATERIAL`：

```text
FBillNo,FMaterialId.F_BGP_TEXT_BCN,FMaterialId.F_BGP_TEXT_BCN2,FMaterialId.F_BGP_TEXT_BCN3,FMaterialId.F_BGP_TEXT_BCN4
```

| 级别 | 查询/过滤用（**必须带 `FMaterialId.` 前缀**） | `BD_MATERIAL` 上的元数据 `Key` |
|---|---|---|
| 一级分类 | `FMaterialId.F_BGP_TEXT_BCN` | `F_BGP_Text_bcn` |
| 二级分类 | `FMaterialId.F_BGP_TEXT_BCN2` | `F_BGP_Text_bcn2` |
| 三级分类 | **`FMaterialId.F_BGP_TEXT_BCN3`** | `F_BGP_Text_bcn3` |
| 四级分类 | `FMaterialId.F_BGP_TEXT_BCN4` | `F_BGP_Text_bcn4` |

> 🔴 **一律使用 `FMaterialId.` 前缀，禁止使用裸名（`F_BGP_TEXT_BCN*` 不带前缀）。**
>
> 裸名**不是**「短写法」，它走的是另一条解析路径（单据表 → 隐式关联进来的
> `BD_MATERIAL` 物理列），能不能用取决于 `FieldKeys` 里是否出现 `FMaterialId.*`，
> 而且三级分类在裸名路径下要写 `F_BGP_TEXT_BCN_S0H3`、在前缀路径下要写
> `F_BGP_TEXT_BCN3` —— 两个命名空间不一致，混写必然踩坑。
> 完整实测与原理见 `references/shared/filter-string-forms.md` §五。
>
> ⚠️ 过滤时必须用**字符串形式**的 `FilterString`；数组形式不支持自定义嵌套字段。
> 见 `references/shared/filter-string-forms.md`。
>
> ✅ 已验证单据（2026-12-06）：`SAL_SaleOrder`、`SAL_RETURNNOTICE`、`BGP_ReturnNotice`、
> `SAL_OUTSTOCK`、`PUR_PurchaseOrder`。

---

## 三、销售出库单 SAL_OUTSTOCK

> ⚠️ 以下规则仅适用于 SAL_OUTSTOCK（销售出库单）
> ⚠️ 表单ID 是 `SAL_OUTSTOCK`，**不是** `STK_OutStock`（后者会报"业务对象不存在"）

### ✅ 已验证可用字段

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FBillNo` | 出库单编号 | 格式取决于部署配置 |
| `FDate` | 出库单据日期 | 手填日期 |
| `FCreateDate` | 系统创建时间 | 精确到毫秒，反映真实开单时间 |
| `FDocumentStatus` | 状态 | A/B/C |
| `FCreatorId.FName` | 开单人姓名 | 关联字段 |
| `FStockId.FName` | 仓库名称 | 关联字段 |
| `FCustomerID.FName` | **客户名称** | **仅本部署的 `SAL_OUTSTOCK` 用此字段**（⚠️ 非 `FCustId.FName`，见下方对比） |
| `FCustName` | 顾客名称 | 表头字段，部分单据可能为空 |
| `FSaleOrgId.FName` | 销售组织 | 关联字段 |
| `FAllAmount` | 含税合计（原币，行级） | `FBillAllAmount` 才是表头级；本位币见 §十三 |
| `FAllAmount_LC` | 价税合计（本位币，行级） | 与销售订单同名同层次 |
| `FAmount_LC` / `FTaxAmount_LC` | 不含税 / 税额（本位币，行级） | 与销售订单同名同层次 |

### ❌ 禁用字段

| 错误字段名 | 说明 |
|-----------|------|
| `FAllQty` | 不存在，出库总数量不在表头层 |
| `FCustId.FName` | 在 SAL_OUTSTOCK 中**不存在**（⚠️ 与销售订单不同，见下方） |
| `FBaseQty` | 不存在；出库单无此字段 |

### ⚠️ SAL_SaleOrder vs SAL_OUTSTOCK 客户字段差异

**这是跨表单切换最常见的 500 错误来源**：

| 表单 | 客户字段 | 说明 |
|------|---------|------|
| `SAL_SaleOrder` | `FCustId.FName` | 标准字段，关联客户基础资料 |
| `SAL_OUTSTOCK` | `FCustomerID.FName` | **本部署用此字段**；`FCustId.FName` 在此表返回 500 |

> **规则**：查销售订单用 `FCustId.FName`；查销售出库用 `FCustomerID.FName`。
> 换部署时先用 `query_metadata("SAL_OUTSTOCK")` 验证客户字段名。

### ⚠️ FDate 与 FCreateDate 差异

- `FDate` 过滤"今天"可能**遗漏**部分单据（单据日期填昨天但今天才创建）
- `FCreateDate` 更完整，反映真实的今日开单情况
- **推荐**：按开单人/工作量统计时优先使用 `FCreateDate`

---

## 四、采购入库单 STK_InStock

> ⚠️ 以下规则仅适用于 STK_InStock（采购入库单）
> ✅ 表单ID `STK_InStock` 正确。注意：`PUR_ReceiveBill`（采购收货单）测试返回空。

### ✅ 已验证可用字段

| 字段名 | 含义 |
|--------|------|
| `FBillNo` | 入库单编号 |
| `FDate` | 入库日期 |
| `FDocumentStatus` | 状态 A/B/C |
| `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC` | **三金额（行级·本位币）** |
| `FBillAllAmount_LC` / `FBillAmount_LC` / `FBillTaxAmount_LC` | 三金额（表头级，按 `FBillNo` 去重） |
| `FAllAmount` / `FAmount` / `FEntryTaxAmount` | 同上的原币版本 |

> 入库单的金额字段与销售订单**完全同名**，可直接套 `references/rules/sales-business-rules.md` §2.2。
> 恒等式实测 400/400 通过（`references/shared/field-reference.md` §13.4）。

---

## 五、采购订单 PUR_PurchaseOrder

> ⚠️ 以下规则仅适用于 PUR_PurchaseOrder（采购订单）

### ✅ 已验证可用字段

| 字段名 | 含义 |
|--------|------|
| `FBillNo` | 采购订单编号 |
| `FDate` | 单据日期 |
| `FDocumentStatus` | 状态（B = 待审核） |
| `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC` | **三金额（行级·本位币）** |
| `FBillAllAmount_LC` / `FBillAmount_LC` / `FBillTaxAmount_LC` | 三金额（表头级） |
| `FAllAmount` / `FEntryTaxAmount` | 价税合计 / 税额（原币） |

> 采购侧金额字段与销售侧**完全同名**，恒等式实测 400/400 通过。
> 旧文档写的「`FAllAmount`（行级·原币），采购侧未验证本位币」已作废——
> 本位币三件套实测存在可用。

---

## 五之二、发货通知单 SAL_DELIVERYNOTICE

| 字段名 | 含义 |
|--------|------|
| `FCustomerID.FName` | 客户名称（与 `SAL_OUTSTOCK` 一致，不是 `FCustId`） |
| `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC` | **三金额（行级·本位币）** |
| `FBillAllAmount_LC` / `FBillAmount_LC` / `FBillTaxAmount_LC` | 三金额（表头级，实体 `SubHeadEntity`，查询用裸名） |

> 恒等式实测 400/400 通过。

---

## 六、库存查询 STK_Inventory

> ⚠️ 以下规则仅适用于 STK_Inventory（即时库存明细视图）
> ⚠️ `STK_Inventory` 是**库存明细视图**，不是物料档案。字段与 `BD_MATERIAL` 完全不同。

### ✅ 已验证可用字段

> ⚠️ **本节的 `F_JR_*` 行与 `FF100001/FF100002/FF100004` 弹性子字段来自作者早期
> 纺织业客户部署，不是通用字段。** 其他部署请先 `query_metadata("STK_Inventory")`
> 看实际 Key，再对照本节找同义字段（如「开单可用量」在你部署里可能是别的自定义键）。

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FMaterialId.FNumber` | 物料编码 | 关联字段 |
| `FMaterialId.FName` | 物料名称 | 关联字段 |
| `FStockId.FName` | 仓库名称 | 关联字段 |
| `FLot.FNumber` | 批号 | 关联批次档案（BD_BatchMainFile） |
| `FQty` | 库存量（主单位） | ⚠️ 与 `FBaseQty` 不同，见下方说明 |
| `FBaseQty` | 库存量（基本单位） | 与主单位不一定相同，取决于换算率 |
| `FAVBQty` | 可用量（主单位） | ⚠️ metadata 标注为"可用量(主单位)"，实测返回 0，与界面显示值不符，原因待查。暂不建议依赖此字段，使用前需在 UI 确认列绑定关系。 |
| `FBaseAVBQty` | 可用量（基本单位） | `IsViewVisible=false`，界面不显示 |
| `FStockOrgId.FName` | 库存组织 | 关联字段 |
| `FBaseUnitId.FName` | 基本单位 | 关联字段 |
| `FProduceDate` | 生产日期 | 即时库存中最接近"入库日期"的字段；真实入库日期需从 `STK_InStock.FDate` 按批号关联查询 |
| `FExpiryDate` | 有效期至 | |
| `FExpiryDays` | 到期天数 | |
| `FStockStatusId.FName` | 库存状态 | 关联字段 |
| `FMtoNo` | 计划跟踪号 | |
| `FAuxPropId.FF100001.FName` | 色号名称（辅助属性） | 弹性子字段，返回色号名称如 `8525,桃粉` |
| `FAuxPropId.FF100001.FNumber` | 色号编码（辅助属性） | 弹性子字段，返回色号编码如 `SH002143` |
| `FAuxPropId.FF100001` | 色号 ID（辅助属性） | 弹性子字段，返回内部数值 ID，一般用 `.FName` 替代 |
| `FAuxPropId.FF100002` | 缸号（辅助属性） | 弹性子字段，文本类型，直接返回缸号字符串如 `QH260414` |
| `FStockLocId.FF100004.FName` | 少云纱线仓位名称 | 弹性子字段，返回仓位名称如 `A-2-14` |
| `FStockLocId.FF100004.FNumber` | 少云纱线仓位编码 | 弹性子字段，返回编码如 `A-2-14` |
| `FStockLocId.FF100002` | 色卡仓位 | 弹性子字段，无色卡仓位时返回 `0` |
| `F_JR_FHTZDKYL1` | 开单可用量 | 自定义字段（`IsViewVisible=true`），界面可见版本 |
| `F_JR_FHTZQTY1` | 开单未发货数量 | 自定义字段（`IsViewVisible=true`），界面可见版本 |

### ⚠️ FQty 与 FBaseQty 的区别

- `FQty`（库存量/主单位）= 界面"库存量（主单位）"列
- `FBaseQty`（库存量/基本单位）= 按基本计量单位计的数量
- 实际查询"库存量（主单位）"时应使用 `FQty`；查"库存量（基本单位）"用 `FBaseQty`
- 两者数值相同的前提是主单位与基本单位换算率为 1:1

### ⚠️ 弹性字段（ElementType=60523）查询格式说明

弹性字段（仓位 `FStockLocId`、辅助属性 `FAuxPropId`）的查询格式规则：

```
父Key.子FieldName              → 返回 ID（数值或文本）
父Key.子FieldName.FName        → 返回关联档案名称（推荐用于色号等关联字段）
父Key.子FieldName.FNumber      → 返回关联档案编码
```

**字段对照：**

| 查询字段名 | 中文含义 | 返回示例 |
|-----------|---------|---------|
| `FAuxPropId.FF100001.FName` | 色号名称 | `8525,桃粉` |
| `FAuxPropId.FF100001.FNumber` | 色号编码 | `SH002143` |
| `FAuxPropId.FF100002` | 缸号 | `QH260414` |
| `FStockLocId.FF100004.FName` | 少云纱线仓位名称 | `A-2-14` |
| `FStockLocId.FF100002.FName` | 色卡仓位名称 | — |

**重要：** `query_metadata` 返回的子字段 `Key`（如 `FAUXPROPID__FF100001`）是元数据标识符，**不能直接用于查询**，查询时必须使用 `父Key.子FieldName` 格式。

### ⚠️ 自定义字段说明

`F_JR_FHTZDKYL` 和 `F_JR_FHTZQTY` 为隐藏版本（`IsViewVisible=false`），**不可用于查询**；
应使用 `F_JR_FHTZDKYL1`（开单可用量）和 `F_JR_FHTZQTY1`（开单未发货数量）。

### ⚠️ 入库日期说明

`STK_Inventory` 中**没有直接的入库日期字段**。界面显示的入库日期来源于批次档案（`BD_BatchMainFile`），需通过 `FLot.FNumber` 关联 `STK_InStock` 查询对应的 `FDate`。

### ❌ 禁用字段

| 错误字段名 | 说明 |
|-----------|------|
| `FNumber` | 不存在，物料编号是 `FMaterialId.FNumber` |
| `FStockQty` | 不存在，库存量用 `FQty`（主单位）或 `FBaseQty`（基本单位） |
| `FLowStockQty` | 不存在 |
| `FMinStockQty` | 不存在（安全库存不在这张表） |
| `FAvailableQty` | 不存在，可用量字段是 `FAVBQty` |
| `FAuxQty` | 不存在，开单可用量是自定义字段 `F_JR_FHTZDKYL1` |
| `FStockDate` / `FInboundDate` | 不存在，无直接入库日期字段 |
| `FForbidStatus` | 不存在于库存视图（存在于 `BD_MATERIAL`） |
| `F_JR_FHTZDKYL` | 已隐藏（`IsViewVisible=false`），使用 `F_JR_FHTZDKYL1` |
| `F_JR_FHTZQTY` | 已隐藏（`IsViewVisible=false`），使用 `F_JR_FHTZQTY1` |
| `FAuxPropId` | 弹性父键，不可直接查询，触发 500；改用 `FAuxPropId.FF100001.FName`（色号名称）、`FAuxPropId.FF100002`（缸号） |
| `FStockLocId` | 弹性父键，不可直接查询，触发 500；改用 `FStockLocId.FF100004.FName`（少云纱线仓位）等子字段格式 |
| `FAUXPROPID__FF100001` | metadata Key 格式，不可用于查询，触发 500；改用 `FAuxPropId.FF100001.FName` |
| `FAUXPROPID__FF100002` | metadata Key 格式，不可用于查询，触发 500；改用 `FAuxPropId.FF100002` |
| `FSTOCKLOCID__FF100002` | metadata Key 格式，不可用于查询，触发 500；改用 `FStockLocId.FF100002.FName` |
| `FSTOCKLOCID__FF100004` | metadata Key 格式，不可用于查询，触发 500；改用 `FStockLocId.FF100004.FName` |
| `FAuxPropId__FF100001` / `FAuxPropId__FF100002` / `FStockLocId__FF100004` | 双下划线拼接格式，触发 500 |
| `FF100001` / `FF100002` / `FF100004` | 裸 FieldName 不可查询，触发 500；必须带父 Key 前缀 |

### ⚠️ 安全库存说明

- 安全库存设置在物料档案 `BD_MATERIAL` 的 `[库存]` 子表，字段为 `FSafeStock`，无法通过 `STK_Inventory` 直接比对
- **实用替代**：查 `FBaseQty = 0` 或 `FBaseQty < N` 识别零库存/低库存物料
- 系统中没有直接可查的"低于安全库存"视图

---

## 七、客户 BD_Customer

> ⚠️ 以下规则仅适用于 BD_Customer（客户档案）

### ✅ 基础信息字段

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FName` | 客户名称 | 支持 `like '%xx%'` |
| `FNumber` | 客户编号 | 唯一标识，如 `CTM-0536` |
| `FShortName` | 简称 | 常为空 |
| `FCreateDate` | 创建日期 | |
| `FModifyDate` | 最后修改日期 | |
| `FAddress` | 地址 | 常为空 |
| `FMobile` | 手机 | 常为空（实际手机号通常存在自定义字段中） |
| `FEmail` | 邮箱 | 常为空 |
| `FDescription` | 描述 | 常为空 |
| `FCurrencyId` | 货币ID | |
| `FCreateOrgId` | 创建组织ID | |
| `FUseOrgId` | 使用组织ID | |

### ✅ 自定义扩展字段（示例，各部署不同）

> 以下为自定义字段示例，字段名以公司内部前缀区分（如 `F_JR_`）。你的部署中前缀可能不同。
> 使用前先调用 `query_metadata(form_id="BD_Customer")` 查看实际可用的自定义字段。

| 字段名（示例） | 含义 | 备注 |
|--------|------|------|
| `F_XX_LXR` | 联系人姓名 | 各部署前缀不同 |
| `F_XX_DH` | 联系电话 | 标准 `FMobile` 常为空，实际手机号可能在自定义字段 |
| `F_XX_DZ` | 联系地址 | 标准 `FAddress` 常为空，实际地址可能在自定义字段 |
| `F_XX_KHSR` | 客户生日（日期） | 含年份，格式 `1990-03-24T00:00:00` |
| `F_XX_KHSRYF` | 客户生日月份 | **按月筛选用这个**，值为字符串如 `'3'` |
| `FKHLB` | 客户类别 | 返回 ID，需映射（见下方示例） |
| `FFWZY` | 服务专员 | 返回 ID，需映射 |
| `FSOCIALCRECODE` | 统一社会信用代码 | |
| `FKHQY` | 客户区域 | 关联枚举，返回 ID，需映射；与 `FKHLB`/`FFWZY` 同级 |
| `FGroup` | 客户分组 | 嵌套对象，取名称用 `FGroup.FName`（如「现金组」） |
| `F_JKFSNEW` | 结款方式（当前有效） | 关联枚举，返回 ID，需映射；`F_JR_JKFS` 已废弃 |

**发现自定义字段的方法：**
```
query_metadata(form_id="BD_Customer")
```
从返回结果中找以 `F_` 开头的字段，`IsViewVisible=false` 表示已废弃。

### ❌ 废弃/不存在字段

| 字段名 | 说明 |
|--------|------|
| 旧版自定义字段 | 若元数据中 `IsViewVisible=false` 则已废弃，改用对应的新字段（如 `FFWZY`、`FKHLB`） |
| `FContact` | 不存在，联系人在自定义字段中 |
| `FPhone` | 不存在，手机号在自定义字段中 |
| `FIsArchive` | 不存在 |
| `FSaleOrgId` | 不存在 |
| `FID` | 不存在（内码用 `view_bill` 的 `bill_id` 参数查） |
| `F_JR_KHLB` | 已废弃，客户类别改用 `FKHLB` |
| `F_JR_JKFS` | 已废弃，结款方式改用 `F_JKFSNEW` |
| `F_JR_FWZY` | 已废弃，服务专员改用 `FFWZY` |

### ID 映射（动态发现方法）

`FKHLB`（客户类别）、`FFWZY`（服务专员）等关联字段返回的是内部 ID，需要映射到名称。

**发现 ID 映射的步骤：**
1. 查询客户列表时带上 `FKHLB,FFWZY` 字段，记录返回的 ID 值
2. 用 `view_bill(form_id="BD_Customer", number="某客户编号")` 查看完整记录
3. 从返回的嵌套 JSON 对象中读取 ID 对应的名称
4. 将映射关系记到**本部署的** `references/shared/account-facts.md`「ID 映射表」一节，后续复用

> ⚠️ **不要记在本文件里**：ID 是某个部署的内部编号，换部署就失效。
> 本文件只记「哪些字段会返回 ID」，不记具体映射。

---

## 八、收款单 AR_receiveBill

> ⚠️ 以下规则仅适用于 AR_receiveBill（收款单）
> ⚠️ **本单据的日期/状态键是全大写 `FDATE` / `FDOCUMENTSTATUS`**，不是
> `FDate` / `FDocumentStatus`。本账套的应收/应付/收付款类单据一律全大写。

### ✅ 已验证可用字段（表头）

> `_H` = 表头（Header），`FOR` = 原币。两个维度独立，可以叠加出现
> （`FREALRECAMOUNTFOR_H` = 表头 + 原币）。本表逐字段核过元数据。

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FBillNo` | 单据编号 | 格式如 `SKD00153979` |
| `FDATE` | 业务日期 | 手填日期，**全大写** |
| `FDOCUMENTSTATUS` | 单据状态 | Z=暂存, A=创建, B=审核中, C=已审核, **全大写** |
| `FCONTACTUNIT` | 往来单位 ID | 值为 BD_Customer 的 `Id`（整数），**不是名称** |
| `FCONTACTUNITTYPE` | 往来单位类型 | `BD_Customer`（枚举值） |
| `FRECAMOUNT` | **收款金额（本位币，表头）** | 汇总收款总额用这个 |
| `FRECAMOUNTFOR` | 收款金额（原币，表头） | |
| `FREALRECAMOUNT_H` | **实收金额（本位币，表头）** | `_H` 是表头标记，不是原币 |
| `FREALRECAMOUNTFOR` | 实收金额（原币，表头） | |
| `FRECEIVEAMOUNT_H` | 应收金额（本位币，表头） | |
| `FRECEIVEAMOUNTFOR_H` | 应收金额（原币，表头） | |
| `FSETTLEORGID` | 结算组织 | 关联 `ORG_Organizations`，过滤用 `.FName` |
| `FSALEORGID` | 销售组织 | 关联 `ORG_Organizations`，过滤用 `.FName` |

### ✅ 已验证可用字段（表体明细 RECEIVEBILLENTRY）

> 表体字段**不带** `FEntry.` 前缀，和表头字段一样写裸名。

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FREALRECAMOUNT_D` | 表体实收金额（本位币） | `_D` = 明细 |
| `FREALRECAMOUNTFOR_D` | 表体实收金额（原币） | |
| `FRECTOTALAMOUNT` | **表体应收金额（本位币）** | 不是收款总额，别拿它汇总 |
| `FRECTOTALAMOUNTFOR` | 表体应收金额（原币） | |
| `FSETTLERECAMOUNT` / `FSETTLERECAMOUNTFOR` | 折后金额（本位币 / 原币） | |
| `FWRITTENOFFAMOUNT_D` | 已核销金额（本位币） | |
| `FSETTLETYPEID` | 结算方式 | 如"电汇" |
| `FCOMMENT` | 备注 | 如"2026.6月货款" |
| `FOPPOSITEBANKNAME` | 对方开户行 | 客户账号对应的银行 |
| `FOPPOSITECCOUNTNAME` | 对方户名 | 客户名称 |

### ❌ 禁用字段（触发 500 或 SQL 错误）

| 错误字段名 | 说明 |
|-----------|------|
| `CONTACTUNIT_Id` | **无效列名**，SQL 报"列名无效"，不可用于过滤 |
| `FCONTACTUNIT.FName` | 往来单位是整数 ID，不是关联名称字段，不能拼 `.FName` |
| `SETTLEORGID_Id` | 不存在，组织过滤用 `FSETTLEORGID.FName = '名称'` |
| `FDate` | 本单据是全大写 `FDATE`，驼峰写法报字段不存在 |
| `FDocumentStatus` | 本单据是全大写 `FDOCUMENTSTATUS` |
| `DOCUMENTSTATUS` | 缺 `F` 前缀，不存在 |
| `FRECTOTALAMOUNTFOR`（当表头用） | 是**表体**字段；表头总额用 `FRECAMOUNT` |

### ⚠️ FCONTACTUNIT 字段陷阱

`FCONTACTUNIT` 在元数据中标记为 `FieldType=56`、`LookUpObjectFormId="BOS_ItemClass"`，但实际存储的是 **BD_Customer 的 `Id` 整数**。

**正确用法：**
```
# 用客户 ID 过滤（ID 通过 view_bill 或 BD_Customer 查询获得）
filter_string="FCONTACTUNIT = 276495"

# 或用名称 + 组织过滤（先查数据，再在代码中匹配）
filter_string="FSETTLEORGID.FName = '爱博诺德（北京）医疗科技股份有限公司'"
```

**错误用法：**
```
# 以下都会失败：
filter_string="FCONTACTUNIT = '北京爱博昌发医疗科技有限公司'"  # 字符串而非整数
filter_string="CONTACTUNIT_Id = 276495"                          # 列名无效
filter_string="FCONTACTUNIT.FName = '...'"                       # 不能拼 .FName
```

### ⚠️ 实收金额求和规则

表头字段（`FREALRECAMOUNT_H` / `FREALRECAMOUNTFOR`）在同一张单的所有明细行上
**重复同一个值**，所以是**表头级**：按 `FBillNo` 去重再求和，或直接取每个单号的
首行值。**不要逐行累加** —— 那会按明细行数倍算。

反过来，表体字段 `FREALRECAMOUNT_D` / `FREALRECAMOUNTFOR_D` 是**行级**，可直接求和；
两者在数学上相等（`FREALRECAMOUNT_H = Σ FREALRECAMOUNT_D`）。

---

## 九、物料 BD_MATERIAL

> ⚠️ 以下规则仅适用于 BD_MATERIAL（物料档案）

### ✅ 已验证可用字段（标准字段）

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FNumber` | 物料编码 | 唯一编码 |
| `FName` | 物料名称 | |
| `FSpecification` | 物料成分 | ⚠️ **作者早期客户部署**中此字段存储"物料成分"；标准金蝶是"规格型号"，见下方说明 |
| `FMaterialGroup.FName` | 物料分组 | |
| `FBaseUnitId.FName` | 基本计量单位 | |
| `FCreateOrgId.FName` | 创建组织 | |
| `FUseOrgId.FName` | 使用组织 | |
| `FForbidStatus` | 启用状态 | A=启用, B=禁用 |
| `FDocumentStatus` | 数据状态 | |
| `FCreateDate` | 创建日期 | |
| `FModifyDate` | 修改日期 | |
| `FMnemonicCode` | 助记码 | |
| `FIsBatchManage` | 启用批号管理 | `[库存]` 子表字段 |
| `FSafeStock` | 安全库存（基本单位） | `[库存]` 子表字段 |
| `FDefaultVendor` | 默认供应商 | `[采购]` 子表字段 |

### ✅ 已验证可用字段（作者早期客户部署自定义字段）

> 以下字段为**作者早期纺织业客户部署**独有，前缀为 `F_JR_` 或 `F_TRPN_`，**不属于通用规则**。
> 用自己的部署前先 `query_metadata("BD_MATERIAL")` 发现实际前缀。

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `F_JR_ZS` | 支数 | 如 `2/28NM` |
| `F_TRPN_jr_gys` | 供应商 | 物料档案中的供应商字段 |
| `F_jr_gysjc` | 供应商简称 | |
| `F_JR_GHJ` | 供应商报价 | |
| `F_JR_LSJ` | 建议售价 | |
| `F_JR_THBJ` | 同行报价 | |
| `F_JR_VIPJ` | VIP价 | |
| `F_JR_WMKHJ` | 外贸客户价 | |
| `F_TRPN_jr_ywy` | 初样业务员 | |
| `F_TRPN_jr_spj` | 坯纱价 | |
| `F_TRPN_jr_ssj` | 色纱价 | |
| `F_TRPN_jr_bsjq` | 办纱交期 | |
| `F_TRPN_Decimal_fg2` | 办纱起订量 | |
| `F_TRPN_Decimal_yrr` | 大货起订量 | |
| `F_TRPN_jr_dhjq` | 大货交期 | |
| `F_TRPN_jr_rsfs` | 染色方式 | |
| `F_TRPN_jr_sxlx` | 纱线类型 | |
| `F_TRPN_JR_sxtz` | 纱线特性 | |
| `F_TRPN_jr_zx` | 针型 | |
| `F_TRPN_jr_gy` | 工艺 | |
| `F_TRPN_jr_zysx` | 注意事项 | |
| `F_TRPN_JR_bz` | 备注 | |
| `F_JR_FCCPMC` | 原本名 | |

### ⚠️ FSpecification 字段说明

标准金蝶中 `FSpecification` 通常对应"规格型号"，但**作者早期客户部署已将其重命名为"物料
成分"**，实际存储的是纱线成分信息（如 `45.4腈纶28锦纶26.6聚酯纤维`）。**标准部署不一样**：
`FMaterialId.FSpecification` 通常返回 `B/156/200/050` 这类规格文本。跨部署迁移时不要照搬这一条。

### ❌ 废弃/不存在字段

| 字段名 | 说明 |
|--------|------|
| `F_JR_SPZB` | 已禁用（`IsViewVisible=false`） |

---

## 十、供应商 BD_Supplier

> ⚠️ 以下规则仅适用于 BD_Supplier（供应商档案）
> BD_Supplier 由多个实体组成：主表（单据头）+ 多个子表（基本信息、商务信息、财务信息、银行信息、联系人）。
> **重要**：子表字段（FBaseInfo / FBusinessInfo / FFinanceInfo 等）在 query_bill_json 中无法直接跨表查询，
> 主表字段可直接使用。界面上的「结算方式」有两处来源，详见下文说明。

### ✅ 主表可用字段（可直接用于 query_bill_json）

主表对应数据库表 `t_BD_Supplier`，以下字段经过实测验证可直接查询：

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FNumber` | 编码 | 唯一标识，如 `RC2014-J` |
| `FName` | 名称 | 支持 `like '%xx%'` 模糊查询 |
| `FShortName` | 简称 | 常为空 |
| `FDescription` | 描述 | 常为空 |
| `FGroup` | 供应商分组（ID） | 返回整数 ID，不可直接读名称 |
| `FDocumentStatus` | 数据状态 | Z=暂存 / A=创建 / B=审核中 / C=已审核 / D=重新审核 |
| `FForbidStatus` | 禁用状态 | A=否（启用中）/ B=是（已禁用） |
| `FCreateOrgId` | 创建组织 ID | |
| `FUseOrgId` | 使用组织 ID | |
| `FCreatorId` | 创建人 ID | |
| `FModifierId` | 修改人 ID | |
| `FCreateDate` | 创建日期 | |
| `FModifyDate` | 修改日期 | |
| `FForbiderId` | 禁用人 ID | |
| `FForbidDate` | 禁用日期 | |
| `FAuditDate` | 审核日期 | |
| `FAuditorId` | 审核人 ID | |
| `FCorrespondOrgId` | 对应组织 ID | |
| `FRegNumber` | 注册编码 | |
| `FGROUPSUPPLYID` | 对应集团供应商 ID | |
| `FISGROUP` | 是否集团供应商 | 布尔值 |
| `FInvoiceType` | 发票类型（财务信息页签） | 枚举：1=增值税专用发票 / 2=普通发票 |
| `FPayCondition` | 付款条件（财务信息页签） | 返回整数 ID，0=无 |
| `FTaxType` | 税分类（财务信息页签） | 返回 GUID 字符串 |
| `FCountry` | 国家（基本信息页签） | 常为空 |
| `FAddress` | 通讯地址（基本信息页签） | 常为空 |
| `FFax` | 传真（基本信息页签） | 常为 null |
| `FEmail` | 电子邮箱（基本信息页签） | 常为 null |
| `FWebSite` | 公司网址（基本信息页签） | 常为空 |
| `FContact` | 联系人（旧，基本信息页签） | 常为 null，新版联系人在子表 |

### ✅ 自定义字段（作者部署实测，以 F_JR_ 为前缀）

> 以下为**作者部署**特有的自定义字段，不是通用规则。其他金蝶部署的字段名必然不同，
> 使用前先调用 query_metadata(form_id="BD_Supplier") 验证。

| 字段名 | 含义 | 枚举值 |
|--------|------|--------|
| `F_HZLX` | 合作类型 | 1=供应商 / 2=染厂 / 3=委外加工厂 |
| `F_JR_JSFS` | **结算方式**（自定义） | 1=付发 / 2=发现 / 3=月结 / 4=期结 |
| `F_JR_JKFS` | 结款方式 | 关联 TRPN_JKFS，返回 ID |
| `F_JR_HZTT` | 合作抬头 | 文本，最长 500 |
| `F_jr_qy` | 区域 | 辅助资料 |
| `F_jr_dj` | 加工单价 | 数值 |
| `F_JR_SCZT` | 生产状态 | 辅助资料 |

### ❌ 禁用字段（会触发 500）

以下字段在元数据中不存在，实测均报错，禁止在 query_bill_json 中使用：

| 错误字段名 | 说明 |
|-----------|------|
| `FSettleType` | 不存在，「结算方式」见下方说明 |
| `FSettleMode` | 不存在 |
| `FSettleWay` | 不存在 |
| `FRecPayType` | 不存在 |
| `FPaymentMethod` | 不存在 |
| `FPayType` | 不存在 |
| `FARAPType` | 不存在 |
| `FSettleCurrency` | 不存在 |
| `FIsEnabled` | 不存在（启用状态用 FForbidStatus） |
| `FIsSelfSupplier` | 不存在 |
| `FIsActive` | 不存在 |
| `FSupplierType` | 不存在 |
| `FProvince` | 不存在（地区用 FProvincial，在基本信息子表中） |
| `FPhone` | 不存在（电话在联系人子表的 FTel 字段） |
| `FMobilePhone` | 不存在（手机在联系人子表的 FMobile 字段） |
| `FZipCode` | 不存在（邮编在基本信息子表的 FZip 字段） |
| `FID` | 不存在（内码字段名为 FSupplierId） |
| `FTaxRate` | 不存在（默认税率在财务信息子表的 FTaxRateId） |
| `FSettleOrgId` | 不存在于主表 |
| `FApproveDate` | 不存在（审核日期用 FAuditDate） |
| `FMnemonicCode` | 不存在 |

### ⚠️ 「结算方式」字段特别说明

界面上的「结算方式」在 BD_Supplier 中实际有**两个不同字段**，含义不同：

| 字段名 | 所在位置 | 含义 | 数据类型 |
|--------|---------|------|---------|
| `F_JR_JSFS` | 主表（自定义字段） | 作者部署定义的结算周期方式；换部署需重验 | 枚举：1=付发 / 2=发现 / 3=月结 / 4=期结 |
| `FSettleTypeId` | 商务信息子表（FBusinessInfo / t_BD_SupplierBusiness） | 系统标准结算方式，关联 BD_SETTLETYPE 基础资料 | 关联 ID，不可在主表 query_bill_json 中直接查询 |

**实际使用建议**：
- 如需通过 query_bill_json 过滤「期结」供应商，使用 `F_JR_JSFS = '4'`
- `FSettleTypeId` 属于商务信息子表，query_bill_json 无法直接访问，需通过 view_bill 查看完整记录

### BD_Supplier 完整子表结构（元数据来源）

以下子表字段**不能**在 query_bill_json 中直接使用，仅通过 view_bill 查看完整单据时可见：

| 子表 Key | 中文名 | 数据库表 | 代表字段（举例） |
|---------|-------|---------|--------------|
| `FBaseInfo` | 基本信息 | t_BD_SupplierBase | FProvincial地区 / FZip邮编 / FSupplierClassify供应商类型 / FSupplyClassify供应类别 / FSOCIALCRECODE统一社会信用代码 |
| `FBusinessInfo` | 商务信息 | t_BD_SupplierBusiness | FSettleTypeId结算方式 / FBusinessStatus业务状态 / FParentSupplierId汇总公司 / FDepositRatio保证金比例 |
| `FFinanceInfo` | 财务信息 | t_BD_SupplierFinance | FPayCurrencyId结算币别 / FTaxRateId默认税率 / FInvoiceType发票类型 / FSettleId结算方 |
| `FBankInfo` | 银行信息（子表，可多行） | t_BD_SupplierBank | FBankCode银行账号 / FBankHolder账户名称 / FOpenBankName开户银行 / FCNAPS联行号 |
| `FSupplierContact` | 联系人（子表，可多行） | t_BD_SupplierContact | FContact联系人 / FTel电话 / FMobile手机 / FPost职务 |
| `FLocationInfo` | 组织信息（子表，可多行） | t_BD_SupplierLocation | FLocAddress通讯地址 / FLocTel电话 / FLocMobile手机 |

---

## 十一、跨表单通用陷阱（字段级）

> 这一节收的是「不管查哪张单据都会踩」的字段层陷阱。业务口径（用哪个金额、换货
> 怎么排除）在 `references/rules/sales-business-rules.md`；查询流程（怎么取数、怎么翻页）在
> `references/shared/large-query-strategy.md`。

| 现象 | 真相 | 正确做法 |
|---|---|---|
| `元数据中标识为X的字段不存在`（500） | 字段名拼错/大小写错/该表单无此键 | 回来本文件核对；不要凭直觉拼 `F*OrgId` 这类名字（见 `references/rules/sales-business-rules.md` §八） |
| 元数据里有、查询报「字段不存在」 | 元数据声明不等于物理表有（`FIMAGE` 类系统列、部分 `<PREFIX>_*` 文本列） | 先用 `top_count=5` 探针筛掉会 500 的键，再放大查询；别信元数据的完整性 |
| 辅助资料（`BOS_ASSISTANTDATA_SELECT`，type 231） | 显示名在 `.FDataValue`，不是 `.FName` | `F_BGP_ASSISTANT.FDataValue`、`F_KDF_XSFS.FDataValue`；写 `.FName` 报「引用字段FName不存在」。判据是字段 ElementType / `LookUpObject`，不是后缀猜 |
| 普通引用（type 127） | 用 `.FName` / `.FNumber` | `FCustId`、`FSalerId`、`FMaterialId`、`FUnitID` |
| `FMaterialId.FCategoryID` | 已返回**存货类别显示名**，不能再挂 `.FName` | 直接取值；两级嵌套会 500。它与「分类」（`<PREFIX>_BigClass.FName` 这类业务自定义字段）是两列，问清用户指哪个 |
| 弹性字段 | 元数据 `Key`（`FAUXPROPID__FF100001`）不可直接查 | 展开成 `FAuxPropId.FF100001.FName`，不要查裸父键 |
| 单位字段 `FUnitID` 报「不存在」 | 不是大小写问题：`FUnitID`/`FUnitId`/`funitid` 三种写法都能查（**`field_keys` 大小写不敏感**） | 这张单据真的没有单位字段，例如 `AR_receivable`。换表单时重新 `query_metadata` 确认，不要靠改大小写试 |
| 一列为 `null` | 是数据（单据没填），不是键错 | 500 才说明键错；`null` 只说明该行留空 |
| 可用量 | `FAvailableQty` / `FAuxQty` 不存在；`FAVBQty` 在部分部署返回 0 | 当作**未验证**，先与 K3Cloud 界面对一条；在手库存用 `FQty` / `FBaseQty` |
| `STK_Inventory` 无 `FNumber` | 物料编码是 `FMaterialId.FNumber` | 数量列 `FQty`（主单位）/ `FBaseQty`（基本单位），按用户口径选，别假设相等 |
| 跨表单抄客户字段 | `SAL_SaleOrder` 用 `FCustId.FName`；`SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` 用 `FCustomerID.FName` | 换表单必须重新 `query_metadata` 确认，绝不搬字段名 |
| 按物料 ID 区间过滤 | 物料 ID 跨产品线交错 | 改用名称/规格前缀（`FSpecification like 'PREFIX%'`、`FNumber like '4.001%'`），见 `references/workflows/material-code-segments.md` |

---

## 十二、字段级的隐蔽失败

这几条不会报错，只会给你**看起来正常的错数**——比 500 更危险：

1. **`FAllAmount` 是行级金额。** 跨行求和正确；按 `FBillNo` 去重再求和会漏掉多行
   订单的其余行（且不报错）。表头级字段（`FBillAmount`、`FBillTaxAmount`）才需要去重。
   详见 §十三「跨单据金额字段矩阵」。金额统计一律用行级本位币三项：
   `FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC`。
2. **嵌套引用的 `like` 会静默返回 0 行。** `FCustId.FName like '%…%'`、
   `FMaterialId.FName like '%…%'` 不可靠：先取回未过滤数据，在代码里匹配名称。
3. **`like '%关键词%'` 在部门/组织名上会过度匹配。** 先用 `query_bill_json` 枚举
   精确名称，再用 `IN ('name1','name2')`。
4. **引用类表单是独立 ID 空间。** `FID=<lookup id>` 用在 `BD_Saler` / `BD_Department`
   上会报错或取到错记录；翻页枚举后按 `FNumber` 匹配。

---

## 十三、跨单据金额字段矩阵（价税合计 / 不含税 / 税额）

> **本节是这 6 个金额字段「在哪张单据上叫什么、是行级还是表头级」的唯一定义处。**
> `references/rules/sales-business-rules.md` §2.2 规定「统计哪几种金额」，本节规定「每种金额怎么取」。
> 两张退货通知单与销售订单的金额字段**完全同名**，不需要单独记一套。

### 13.1 8 张单据共用一套命名（销售 + 采购 + 仓储）

`SAL_SaleOrder`、`SAL_OUTSTOCK`、`SAL_RETURNNOTICE`、`BGP_ReturnNotice`、
`SAL_RETURNSTOCK`、`PUR_PurchaseOrder`、`STK_InStock`、`SAL_DELIVERYNOTICE`
的五组金额字段**同名同层次**，一套写法通吃：

| 业务口径 | 行级（逐行不同，**直接求和**） | 表头级（每行重复，**按 `FBillNo` 去重**） |
|---|---|---|
| **价税合计（本位币）** | `FAllAmount_LC` | `FBillAllAmount_LC` |
| **不含税金额（本位币）** | `FAmount_LC` | `FBillAmount_LC` |
| **税额（本位币）** | `FTaxAmount_LC` | `FBillTaxAmount_LC` |
| 价税合计（原币） | `FAllAmount` | `FBillAllAmount` |
| 不含税金额（原币） | `FAmount` | `FBillAmount` |
| 税额（原币） | `FEntryTaxAmount` | `FBillTaxAmount` |

**命名规律**：`FBill` 前缀 = 表头级，裸名 = 行级，`_LC` 后缀 = 本位币。

> 采购/入库/发货三类单据的金额字段在本账套**实测存在且恒等式成立**（各 400/400），
> 不要因为本文件四、五两章的字段表没列就以为没有。发货通知单的表头实体叫
> `SubHeadEntity`，但查询时仍用裸名（不带实体前缀）。

只有应收单例外（见 13.2）。

两个必须记住的例外：

1. **行级原币税额叫 `FEntryTaxAmount`，不是 `FTaxAmount`。** 这两列在表体同时存在：
   `FEntryTaxAmount` 逐行不同（真行级），`FTaxAmount` 是表体上的汇总值、**逐行相同**。
   拿 `FTaxAmount` 当行级税额累加会按行数倍算。
2. **表头级金额字段多数 `IsViewVisible=false`，但照样能查**（表头级字段在 UI 折叠区）。
   查不到不是字段错的判据；500「不存在」才是。

### 13.2 应收单 `AR_receivable`：方向是反的

应收单**不带后缀的字段就是本位币**，带 `For` / `FOR` 的才是原币——与销售类正好相反：

| 业务口径 | 表头级 | 行级（`_D` = Detail） | 原币 |
|---|---|---|---|
| **价税合计（本位币）** | `FALLAMOUNT` | `FALLAMOUNT_D` | `FALLAMOUNTFOR`（表头）/ `FALLAMOUNTFOR_D`（行） |
| **不含税金额（本位币）** | `FNoTaxAmount` | `FNOTAXAMOUNT_D` | `FNoTaxAmountFor`（表头）/ `FNoTaxAmountFor_D`（行） |
| **税额（本位币）** | `FTaxAmount` | `FTAXAMOUNT_D` | `FTaxAmountFor`（表头）/ `FTAXAMOUNTFOR_D`（行） |

> 🔴 **最贵的一处**：销售类的 `FAllAmount_LC` 反推不出应收单的字段。应收单没有 `_LC`
> 后缀，`FAllAmount_LC` / `FALLAMOUNT_LC` 在 `AR_receivable` 上**都报 500**。
> 不要在应收单上套销售类的字段名。

### 13.3 收款单 / 付款单：**没有三金额结构**，不要套恒等式

`AR_receiveBill`（收款单）与 `AP_PAYBILL`（付款单）虽然也有 `含税 / 不含税 / 税额`
字样的字段，但**不含税与税额恒为 0**（本账套实测：收款单 400/400 行两者均为 0，
付款单税额非零行数 0/400）。

**这两个表的金额字段横跨表头 / 表体两层，且两层用同一批名字，不要混：**

| 单据 | 表头级（本位币 / 原币） | 表体级（本位币 / 原币） |
|---|---|---|
| `AR_receiveBill` 收款金额 | **`FRECAMOUNT`** / `FRECAMOUNTFOR` | `FRECAMOUNT_E` / `FRECAMOUNTFOR_E` |
| `AR_receiveBill` 实收金额 | `FREALRECAMOUNT_H` / `FREALRECAMOUNTFOR` | `FREALRECAMOUNT_D` / `FREALRECAMOUNTFOR_D` |
| `AR_receiveBill` 应收金额 | `FRECEIVEAMOUNT_H` / `FRECEIVEAMOUNTFOR_H` | **`FRECTOTALAMOUNT` / `FRECTOTALAMOUNTFOR`** |
| `AP_PAYBILL` 付款金额 | **`FPAYAMOUNT`** / `FPAYAMOUNTFOR` | `FPAYAMOUNT_E` / `FPAYAMOUNTFOR_E` |
| `AP_PAYBILL` 实付金额 | `FREALPAYAMOUNT_H` / `FREALPAYAMOUNTFOR_H` | `FREALPAYAMOUNT_D` / `FREALPAYAMOUNTFOR_D` |
| `AP_PAYBILL` 应付金额 | `FPAYTOTALAMOUNT_H` / `FPAYTOTALAMOUNTFOR_H` | **`FPAYTOTALAMOUNT` / `FPAYTOTALAMOUNTFOR`** |

> 🔴 **`FRECTOTALAMOUNT` / `FRECTOTALAMOUNTFOR` 是表体的「应收金额」，不是收款总额。**
> 收款总额表头是 `FRECAMOUNT`（本位币）/ `FRECAMOUNTFOR`（原币）。
> 🔴 **`FPAYTOTALAMOUNT` / `FPAYTOTALAMOUNTFOR` 是表体字段**；表头应付金额带 `_H`。
> 🔴 **`_H` = 表头（Header），不是原币。** `FREALRECAMOUNT_H` 是本位币，
> `FREALRECAMOUNTFOR` 才是原币 —— 两个维度是独立的，`_H` 和 `FOR` 可以同时出现
> （`FPAYTOTALAMOUNTFOR_H` = 表头 + 原币）。

**规则**：查这两张单据时只报**总额（本位币，表头级）**，并**明确说明"本单据无税额拆分，
不适用 `价税合计 = 不含税 + 税额` 校验"**。不要为了凑三列而输出两列恒为 0 的字段
——那会让用户以为真的没税。

> 收款/付款的金额来源是应收/应付单，要税拆分就去查 `AR_receivable`（见 13.2）。

### 13.4 恒等式（已实测，可直接当校验项）

三个金额不是独立的，`价税合计 = 不含税 + 税额` 在**表头级与行级都成立**：

| 单据 | 表头级 | 行级 |
|---|---|---|
| `SAL_SaleOrder` | 300/300 | 300/300（非零样本 2,000/2,000） |
| `SAL_OUTSTOCK` | 300/300 | 2,000/2,000 |
| `SAL_RETURNNOTICE` | 300/300 | 2,000/2,000 |
| `BGP_ReturnNotice` | 300/300 | 2,000/2,000 |
| `SAL_RETURNSTOCK` | 300/300 | 2,000/2,000 |
| `PUR_PurchaseOrder` | 400/400 | 400/400 |
| `STK_InStock` | 400/400 | 400/400 |
| `SAL_DELIVERYNOTICE` | 400/400 | 400/400 |
| `AR_receivable` | 500/500（454 非零） | 500/500（399 非零） |
| `AR_receiveBill` / `AP_PAYBILL` | — | — （无三金额结构，见 13.3） |

容差取 ±0.02（金蝶金额存 10 位小数）。**统计完三个金额后跑一次这个等式**，不成立就
说明取错了字段或混了层次——比事后跟用户对数便宜得多。

同时实测：**表头级 = Σ 该单行级**，5 张销售单据吻合度 437/437、461/461、118/119、
781/781、631/631；应收单 `FALLAMOUNT = Σ FALLAMOUNT_D` 为 28/29。

> 不吻合的极少数单（`SAL_RETURNNOTICE` 1 单、`AR_receivable` 1 单）是**抽样窗口截断**
> （`truncated=true`，片内无排序，同单据的行可能跨页）造成的未取全，不是数据异常。
> 需要定论时按单号单独复查，不要据此修改口径。

### 13.5 换部署时的确认步骤

```
1. query_metadata("<表单ID>")，在返回的 Fields 里按中文名找：
   「价税合计（本位币）」「金额（本位币）」「税额（本位币）」
2. 该单据是否有 FBill* 表头级同名字段 → 有就按 13.1 的规律用
3. 没有 _LC 后缀 → 大概率是应收/应付类，按 13.2 的 For/无后缀 方向重判
4. 取同一 FBillNo 的两行，验证行级/表头级（13.1 的方法）
5. 跑一次 13.4 的恒等式；若「不含税+税额」恒为 0，说明该单据属 13.3 类型，只报总额
6. 把结论写进 `references/shared/account-facts.md`
```
