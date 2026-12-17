# 元数据模型：对象 / 表 / form_id / 键名

> **本文件负责：** K3Cloud 元数据的三层结构（对象 → 实体 → 字段）、`form_id` 从哪来、
> 物理表命名规则、以及**日期/状态键大小写不统一**这个本技能反复吃亏的坑。
>
> **本文件不负责：** 本账套具体有哪些对象（→ `references/objects/`，按业务域分文件）、
> 哪些键会 500（→ `references/shared/field-reference.md`）、业务口径
> （→ `references/rules/`）。

## 一、三层结构

```text
业务对象 (form_id)          SAL_SaleOrder         ← query_metadata 的入参
  └─ 实体 (Entity)          BillHead / FSaleOrderEntry
       └─ 字段 (Field)      FBillNo / FQty
```

| 层 | 决定什么 | 从哪看 |
|---|---|---|
| 对象 | 能不能查、权限、单据类型 | `query_metadata(form_id)` 的 `Id` |
| 实体 | 一个对象由几张表拼成（单据头 / 单据体 / 子单据体 / 多语言 / 关联表） | `query_metadata` 的 `Fields[].EntityKey` |
| 字段 | 键名、类型、必填、枚举 | `query_metadata` 的 `Key` / `MustInput` / `Extends` |

**`query_metadata` 是唯一权威。** 本文与 `references/objects/` 都只是它的离线索引。

## 二、`form_id` 从哪来

`form_id` 由 BOS 元数据决定。**大小写不敏感** —— `AR_RECEIVABLE`、`AR_receivable`、
`AR_Receivable` 都能查（实测 2026-12），但返回的 `Id` 才是权威写法，记那个。
报「业务对象不存在」（MsgCode 4）说明**名字本身错**，换大小写救不回来。
四个来源，按可靠性排序：

1. **`query_metadata` 的返回**里有 `Id` —— 前提是你已经猜对了入参。
2. **本账套已验证记录** → `references/shared/account-facts.md`「表单 ID 核对结果」。
3. **`references/objects/*.md` 的「`form_id` 候选」列** —— 表名去掉 `T_` / `V_` 前缀。
   这是**候选**，不是结论。本账套 `T_AR_RECEIVABLE` 的权威 `form_id` 是
   `AR_receivable`（小写 `r`），与候选写法不同，以 `query_metadata` 返回的 `Id` 为准。
4. **用户直接给。**

**不要**靠「看起来像」拼 `form_id`（`SAL_OutStock`、`STK_OutStock`、`RC_AR_RECEIVE`）。
本账套实测不存在的写法记在 `account-facts.md`「不存在的表单」一节。

## 三、物理表命名

| 前缀 / 后缀 | 含义 | 例 |
|---|---|---|
| `T_` | 主表（真实写入的表） | `T_AR_RECEIVABLE` |
| `T_...ENTRY` | 单据体 | `T_AR_RECEIVABLEENTRY` |
| `V_` | 视图（联查 / 报表 / 迁移用） | `V_CN_SALORDER` |
| `_L` | 多语言表（只有名称之类） | `T_AR_RECEIVABLE_L` |
| `_O` | 选项 / 扩展属性表 | `T_AR_RECEIVABLE_O` |
| `_P` | 引用片段 | `T_BD_MATERIAL_P` |
| `_LK` | 单据转换关联关系表 | `..._LK` |
| `t_` / 厂商前缀 | 二开表（各账套不同） | `t_dxd_tydzd_log`、`PAEZ_t_Cust100020` |

三条实用推论：

- **`_L` / `_LK` / `_O` / `_P` 不是查询入口。** 要名称就写 `FCustId.FName`，系统自己
  联查多语言表；直接拿 `_L` 表查业务字段拿不到。
- **`V_*` 是视图，字段只有主表的一小部分。** 本账套 1750 个对象里 123 个的首实体落在
  `V_*` 上，其中相当一部分只是**别的模块的引用视图**（例如出纳模块下的「销售订单」
  只有 7 个字段）。查单据时优先找同名 `T_*` 对象。
- **表名 ≠ `form_id`。** 表名带前缀、全大写；`form_id` 大小写混合且依赖 BOS 配置。

## 四、🔴 日期键与状态键的大小写在本账套不统一

这是本技能最贵的一类静默失败：写错键名 → 500；而**换成 `like` 去猜 → 静默 0 行**，
和「这个月确实没数据」完全无法区分。

| 键 | 驼峰（多数） | 全大写（少数） | 其他 |
|---|---|---|---|
| 业务日期 | `FDate` 149 个 | `FDATE` 32 个 | `FBizDate` 4 个 |
| 单据状态 | `FDocumentStatus` 638 个 | `FDOCUMENTSTATUS` 34 个 | `FStatus` 36 · `FSTATUS` 12 · `FSTatus` 4 · `FDocumentstatus` 2 |
| 行状态 | `FStatus` | `FSTATUS` | `FCloseStatus` |

> 数字是本次 1750 个对象按单据头实体统计的结果（与
> `references/objects/index.md` 首段同一次导出）。

**关键事实：日期键与状态键是两条独立的轴，不要当成一个整体。** 实测的交叉分布：

| 组合 | 对象数 | 典型对象 |
|---|---|---|
| `FDATE` + `FDOCUMENTSTATUS` | 14 | 应付单、收款单、付款单、付款申请单、收款/付款退款单、采购与销售增值税发票 |
| `FDATE` + `FDocumentStatus` | 16 | **应收单**、其他应收单、其他应付单、月末发出商品单、月末暂估应付单、现金存取/转账单、手工日记账 |
| `FDate` + `FDOCUMENTSTATUS` | 14 | 内部应收清理单、坏账损失单、应收核销单、调汇单 |
| `FDate` + `FDocumentStatus` | 120 | 销售、生产、费用、库存、总账凭证 |

于是最常见的三个错误是：

1. **以为「应收类一律全大写」** → 应收单的日期确实是 `FDATE`，但状态是
   `FDocumentStatus`。付款单则两者都大写。
2. **以为「一张单的两个键同一种拼法」** → `FDATE` + `FDocumentStatus` 这种混合就有
   16 个对象。
3. **以为元数据拼写必然规整** → 存在 `FSTatus` 与 `FDocumentstatus`。只能照抄。

**做法：**

1. 查任何单据前先确认**它自己的**日期键与状态键，两个键分别确认，别从一个推另一个。
   来源优先级：本次 `query_metadata` > `references/objects/<域>.md` 的「对象一览」
   > `account-facts.md`。
2. **照抄，不要按习惯补全。** 看到 `FDATE` 就写 `FDATE`。
3. 报 500「字段不存在」时，第一反应是核大小写，不要换字段名。
4. 视图（`V_*`）的拼法可能又不一样 —— 例如 `V_CN_PAYBILL` 是 `FDate` +
   `FDocumentStatus`，而它的主表 `T_AP_PAYBILL` 是全大写。查视图时以视图自己的
   元数据为准。

## 五、实体与层次

一个对象通常有多个实体，`query_metadata` 的 `Fields[].EntityKey` 标明每个字段属于哪个：

| 实体类型 | 典型键名 | 语义 |
|---|---|---|
| 单据头 `BillHead` | 无后缀，或 `_H` | 每张单一个值 |
| 单据体 `BillEntry` | 无后缀，或 `_D` / `_E` | 每行一个值 |
| 子单据体 | `_S` / `_M` | 明细的明细 |
| 多语言 `_L` | — | 名称 / 描述 |
| 选项 `_O` | — | 扩展属性 |

**行级 vs 表头级的判据不是后缀，是实测。** 后缀只是常见规律（`_H` 表头、`_D` 行级、
`FBill*` 表头级），本账套到处都有反例。两行自测法：

```text
取同一 FBillNo 的两行 →
  值不同 = 行级   = 直接求和，不要去重
  值相同 = 表头级 = 先按 FBillNo 去重再算
```

金额字段的行级 / 表头级完整矩阵在 `references/shared/field-reference.md` §十三，
不要凭后缀猜。

## 六、查询打哪一层

| 想要 | 用什么 | 说明 |
|---|---|---|
| 一个对象的全部键 | `query_metadata(form_id)` | 唯一权威 |
| 一个对象的行数 | `count_bill` | 只要 `form_id` + `filter_string` + `key_field` |
| 一张单的完整嵌套结构 | `view_bill` | 含分录、子单据体 |
| 一批单展开成行 | `query_bill_json` / `query_bill_range` | 行级字段自动展开 |

**`count_bill` 的 `key_field` 不是永远 `FID`。** 只对单据类成立；基础资料各不同：
`BD_MATERIAL` 是 `FMATERIALID`、`BD_Customer` 是 `FCUSTID`。不传就报
`元数据中标识为FID的字段不存在`。主键可以从 `references/objects/basedata.md` 的实体
表名推断（`T_BD_MATERIAL` → `FMATERIALID`）。

**同一列主键也是 `order_string` 的排序键。** `key_field` 与 `<主键> ASC` 是同一个
元数据事实的两个用途：数行数、定顺序。所以「这张单的主键是什么」一次查清，两处都能用，
见 §六之二。

## 六之二、主键（`PK`）的三个用途

元数据「主外键」段给每个实体声明一个 `PK` 列名。它是导出里**唯一可靠的主键来源** ——
`FID` / `FEntryID` 这些键出现在 `PK` 里，但**不在「字段」清单里**（`FID` 只在 19/1372
个对象的字段表里出现），所以：

| 用途 | 参数 | 写错的后果 |
|---|---|---|
| 数行数 | `count_bill(key_field="FMATERIALID")` | `元数据中标识为FID的字段不存在`（500，看得见） |
| 排序（**单据头**级） | `order_string="FMATERIALID ASC"` | `列名 'FID' 无效`（**外层是 `Result`，没有 `rows`**，容易误判成 0 行） |
| 翻页去重 | 代码里按主键分组 | 键选错 → 分组粒度不对 |

**再加一条，且它必须用第二个键**：取明细时一行返回的是一条**明细行**，单据头主键
在多行上重复，`ORDER BY` 因此不唯一 → `OFFSET` 翻页会重行/漏行且行数对得上。
所以排序键要两级：`<头主键> ASC, <行级键> ASC`，行级键是 `FROWID` / `FENTRYID` /
`FDETAILID` 之一，**逐对象实测**（哪个可用取决于查询 join 了哪些实体）。
详见 `references/shared/large-query-strategy.md` §3.4。

> 这也是「主键」这三个用途里唯一**头主键不够用**的场景 —— 数行数、按单据去重都
> 只需头主键；只有排序取明细需要第二个键。

**主键分布**（本账套 1750 个对象，按单据头实体统计）：

| `PK` | 对象数 | 典型对象 |
|---|---|---|
| `FID` | 1334 | 应收单、应付单、收付款单、生产订单、核销单… |
| `FENTRYID` | 34 | 以单据体为主的对象 |
| `FRPTID` / `FITEMID` / `FSCHEMEID` | 19 / 12 / 12 | 报表、基础资料、方案类 |
| `FUSERID` | 10 | 用户、权限相关 |
| `FVOUCHERID` | 7 | 凭证 `GL_VOUCHER` |
| `FORGID` | 6 | 组织 |
| （无 `PK`） | 130 | 视图与联表（`V_*`），排序键需现场确认 |

> 130 个无主键的对象里有 121 个的排序键是**实测补上**的（`V_*` 在导出里没有「主外键」
> 段，但物理表往往仍有 `FID` / `FNumber`），记在
> `references/objects/measured_order_string.json`。

**基础资料的主键各不相同，绝不能套 `FID`：**

| 对象 | 主键 | `order_string` |
|---|---|---|
| 物料 `BD_MATERIAL` | `FMATERIALID` | `FMATERIALID ASC` |
| 客户 `BD_Customer` | `FCUSTID` | `FCUSTID ASC` |
| 供应商 `BD_Supplier` | `FSUPPLIERID` | `FSUPPLIERID ASC` |
| 组织机构 `ORG_Organizations` | `FORGID` | `FORGID ASC` |
| 部门 `BD_Department` | `FDEPTID` | `FDEPTID ASC` |
| 资产卡片 `FA_Card` | `FALTERID` | `FALTERID ASC` |
| 凭证 `GL_VOUCHER` | `FVOUCHERID` | `FVOUCHERID ASC` |

> **单据体主键**（`FENTRYID`）只在该单表的**行数超单页**时才需要拼进排序串
> （`"FID ASC, FEntryID ASC"`）。日常查询用单据头主键即可 —— 加表体键会让每行各自
> 成序，反而打乱单头字段的阅读顺序。

逐对象的 `PK` 写在 `references/objects/fields/<form_id>.md` 每个实体的小节标题下，
汇总在 `references/objects/index.md` 的「排序键」列。排序的选择规则与实测证据见
`references/shared/large-query-strategy.md` §3.4。

## 七、和 `references/objects/` 的分工

| 想知道 | 看哪里 |
|---|---|
| 元数据为什么长这样、键名怎么拼、层次怎么判 | **本文件** |
| 全账套有哪些对象、中文名 → `form_id` 候选 | `references/objects/index.md` |
| 本域对象的结构（各由哪些实体表组成） | `references/objects/<域>.md` |
| **某一张单的全部字段（含单据体/子单据体）** | `references/objects/fields/<form_id>.md` |
| 某个键会不会 500、有什么隐蔽失败 | `references/shared/field-reference.md` |
| 本账套已验证的表单 ID、自定义字段前缀、基线数字 | `references/shared/account-facts.md` |

对象字典的字段文件就是本文件 §一「三层结构」的落地：一个 `fields/<form_id>.md` 里，
每个 `## N. <实体名>` 就是一个实体（单据头 / 单据体 / 子单据体），实体下的表格就是
该实体的字段。**判断一个键在单据头还是单据体，看它落在哪一节即可** —— 这比记住
`_H` / `_D` 后缀规律可靠。

`references/objects/` 由 `scripts/build_object_dictionary.py` 从 ERP 元数据导出生成，
属账套私有内容（不进版本库、不进 `.skill` 分发包）。本文件是**跨账套通用**的模型说明。

**导出覆盖范围**：2026-12 起本账套的元数据导出覆盖生产制造、财务会计、税务管理、
成本管理、资产管理、员工服务、客户关系管理、**供应链（销售 / 采购 / 库存 / 条码 /
协同 / 组织间结算）**、系统管理、基础管理、BOS。销售订单、采购订单、销售出库单、
采购入库单、发货通知单的**真实表单结构**已在 `references/objects/` 里（不再是引用视图）。

`form_id` 与物理表名**无函数关系**（`T_SAL_ORDER` → `SAL_SaleOrder`），所以字典里
带 `✅` 的是对活账套实测过的值，刷新方式见 `references/objects/README.md`。
