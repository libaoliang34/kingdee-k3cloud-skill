# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.27.0] - 2026-12-18

### Fixed — 两级排序键漏了一个前提，导致键被误用

排序键**依赖查询用了哪些字段**。`FENTRYID` / `FROWID` 只在查询 join 到单据体时存在；
只查表头字段时它们报 `列名 'X' 无效` —— 不是键错，是用法错。而症状与「键不存在」完全
一样，很容易误判成键有问题。

实测对照（`ABC分配组`）：

| `field_keys` | `FID ASC` | `FID ASC, FENTRYID ASC` |
|---|---|---|
| `FNumber`（只有表头） | 可用 | **列名 'FENTRYID' 无效** |
| `FNumber,FGroupNo`（含单据体） | 可用 | **可用** |

处理：

- `measured_order_string.json` 从「纯字符串」改为对象，记录
  `{order, needs_entry_field, probe_field_keys}` —— 每条两级键都带上**它是在哪组
  field_keys 下测出来的**，可复验、可解释；
- 生成器新增 `_load_order_map()` 兼容两种格式（旧文件仍能读）；
- 文档补上这条前提：`large-query-strategy.md` §3.4 与 `SKILL.md` 规则 5 第 6 条。

### Fixed — 462 条历史排序键是「幻影键」

用新 token 全量审计旧数据，**461/926 条在真实查询下无效**：

- `FENTITYID`、`FBANKID`、`FPROFITDETAILID`、`FPKID`、`FBASEALLOCATESEQID` 等列
  **根本不存在**，是旧脚本用错误探测字段「测」出来的；
- `FID ASC, FId ASC` 这类是**大小写重复**（同一列写两遍），等于只有一级。

全部重测替换。重测后审计：**523/523 条两级键全部实测可用，0 失败**。

### Changed — 排序键标记细化为四档

| 标记 | 含义 | 数量 |
|---|---|---|
| `⇅` | 两级键，取明细用它 | 523 |
| `⇵` | 仅头主键且**只有一个实体** —— 天然一实体一行，安全 | 376 |
| `❗` | 仅头主键但**有明细实体**，实测确认无可用行级键 | 29 |
| `🚫` | 本账套**查不到**（模块未购买 / 对象不存在），键是从元数据回退的，别试 | 762 |

`❗` 与 `🚫` 必须分开：前者是「测过、确实没有」，后者是「没测成」。混在一起会让读者
以为后者也能用。

### Measured — 全部 1750 个对象的最终分类

| 分类 | 数量 |
|---|---|
| `⇅` 两级键 | 523 |
| `⇵` 单实体，头主键即安全 | 376 |
| `❗` 有明细但无可用行级键 | 29 |
| `🚫` 查不到（37 模块未购买 + 33 对象不存在 + 视图别名等） | 762 |
| 无排序键（无主键对象） | 60 |

核心单据全部两级键并实测通过：销售订单 / 采购订单 / 销售出库单 / 采购入库单 /
应收单 / 生产订单 → `FID ASC, FROWID ASC`；应付单 / 付款单 / 收料通知单 /
其他入库单 / 收款单 → `FID ASC, FENTRYID ASC`。

### Fixed — 测量脚本支持替代主键

元数据声明的主键可能不是物理列（`BD_OPERATORGROUP` 的 `FOPERATORGROUPID`、
`ERX_HOMEPAGECONFIG` 服务端内部报 `列名 'FFORMID' 无效`）。新增
`FALLBACK_HEAD_KEYS`，声明的主键排不上时按 `FID` → `FENTRYID` → `FBILLID` →
`FMASTERID` 逐个验证，且**替代主键本身也必须验证**（否则会写出
`FENTRYID ASC, FENTRYID ASC` 这种重复键）。

## [1.26.1] - 2026-12-17

### Fixed — 排序键测量脚本的三个假失败源，两级键从 225 → 528

上版测出的两级键偏少，不是对象本身没有行级键，而是测量脚本的判定有缺陷。逐个修掉：

**① 探测字段没验证可用** —— `entry_probe_fields()` 从实体里挑第一个字段当探针，但
那个字段可能查不到（`FOpenAddressRec`、`FMATERIALID` 在部分单据上不存在），于是
整条查询失败、该对象被误判成「没有行级键」。

**② 探测字段太多反而冲突** —— 把「头 + 单据体 + 另一张明细表」的字段全塞进一次
查询，`FENTRYID` 立刻报「列名不明确」。现在改成**按实体逐个试、取最小可行组合**，
能测出行级键就停。付款单就是这个例子：`FBillNo` 单独用 `FENTRYID` 无效，加上一个
单据体字段后可用，再加源单明细字段就变「不明确」。

**③ 写死 `FBillNo` 当表头字段** —— 基础资料（客户、供应商、物料）没有单据编号，
整批报 `元数据中标识为FBillNo的字段不存在`。现在按对象实际字段挑
（`FBillNo` → `FNumber` → `FName` → 表头第一个非记账字段）。

**④ 用表名推导的 `form_id` 而非实测值** —— `AR_MATCK` 实际是 `AR_Matck`，大小写不
一致导致整批「业务对象不存在」。现在优先取 `verified_form_ids.json`。

**⑤ 同一 `form_id` 的别名对象没继承** —— 「坏账损失单 / 坏账收回单 / 应收核销单」
共用一个 `form_id`，任一测出即可继承给其余别名。

### Measured — 全量重测 1003 个可查对象的最终分类

| 分类 | 数量 | 含义 |
|---|---|---|
| **两级键** `⇅` | **528** | 取明细直接抄 |
| 仅头主键，单实体 `⇵` | 403 | 天然一实体一行，安全 |
| 模块未购买 | 37 | `form_id` 存在、`query_metadata` 成功，但数据查询报 `名称为"X"的模块/子系统未购买` |
| 对象不存在 | 33 | 元数据导出里有，线上没有（`PUR_XCONTRACT`、`STK_WARNCONDITION`…） |
| 真无行级键 | 29 | 三个候选键都无效（`T型账`、`多栏账方案`、`安全库存设置` 等配置类） |
| 无主键对象 | 62 | 视图/联表，本就给不出 `order_string` |

核心单据全部拿到两级键：销售订单 / 采购订单 / 销售出库单 / 采购入库单 / 应收单 /
生产订单 → `FID ASC, FROWID ASC`；应付单 / 付款单 / 收料通知单 / 其他入库单 /
收款单 → `FID ASC, FENTRYID ASC`。

### Added — 「模块未购买」作为独立状态

这是最容易误判的一类：症状和「没有行级键」完全一样（查询失败），但原因是本账套
**根本没买这个模块**（日程管理、合并报表）。之前把它算进「待补测」，导致反复重试
一个不存在的功能。现在单独统计，并在字段文件里说明。

### Fixed — `probe_form_ids.py` 不再越权写 `measured_order_string.json`

它内部有一份 `_measure_order()`，用「只试 6 个固定列名」的简化逻辑写同一个文件，
把 `measure_order_string.py` 辛苦测出的 524 条覆盖成 53 条（本轮真的踩到）。已删除 ——
排序键测量只有 `measure_order_string.py` 一个入口。

### Fixed — 测量脚本不再拿假失败覆盖真数据

- 失败对象**保留上一次的值**（`carried` 统计）；
- 覆盖率闸门：全量模式 < 50% 时拒绝写文件；`--only` 模式改用「沿用旧值比例」判定，
  因为定向补测的目标本就是难测对象；
- 无主键对象不再计入 `failed`，单独 `no head key` 统计。

## [1.26.0] - 2026-12-17

### Changed — 排序键改为「单据头 + 行级」两级（此前只有一级，取明细会翻页错位）

原来每个对象只推荐一个主键（`FID ASC`）。取明细时一个 `FID` 会返回**多行**，
头主键在行间重复 → `ORDER BY` 不唯一 → `StartRow` 的 `OFFSET` 翻页会**重行/漏行，
而行数还对得上**，去重也发现不了。这条一直是本技能最贵的静默失败。

新增 `scripts/measure_order_string.py`，逐对象实测出两级键，写入
`objects/measured_order_string.json`。

### Measured — 行级键没有统一列名，取决于 join 了哪些实体

这是本轮最难的部分。同一个二级键在不同查询下结果完全不同：

| `field_keys` 组合 | `FID ASC` | `+ FENTRYID` | `+ FDETAILID` | `+ FROWID` |
|---|---|---|---|---|
| 只有表头字段 | 可用 | 无效 | 无效 | 无效 |
| 表头 + 单据体 | 可用 | 可用 | 无效 | 可用 |
| 表头 + 单据体 + 单据体_F | 可用 | **不明确** | 无效 | **可用** |
| 表头 + 税务明细实体 | 可用 | **不明确** | 可用 | **可用** |

- `FENTRYID`：**每张明细表都有这一列**，一旦 join 到第二张就报 `列名 'FENTRYID'
  不明确`。而「物料编号 + 单价」这种最常见的组合正好会 join 到 `_F` 子表 —— 所以
  `FENTRYID` 单独用是不可靠的。
- `FROWID`：每行唯一 GUID（`bb6bdb14-...-1cfd4f290947`，递增），**能扛多表 join**，
  是首选；但基础资料 / 凭证上没有这一列。
- `FDETAILID`：只在个别单据的税务 / 序列号明细上存在。
- 这三个键**只能出现在 `order_string`**，写进 `field_keys` 会报「属性没有找到映射」。
- 多键用**逗号**分隔；`+` 会报 `parameter contains illegal characters`。

### Added — 排序键等级标记

`objects/index.md` 与 `<域>.md` 的「排序键」列现在带等级标记：

| 标记 | 含义 |
|---|---|
| `⇅` | 实测两级键（225 个），取明细用它 |
| `⇵` | 仅头主键，且该对象**只有一个实体** —— 天然一实体一行，安全 |
| `❗` | 仅头主键，但该对象**有明细实体** —— 取明细会错位，需补测（717 个） |

字段文件顶部同步：两级键写「取明细时传给 `order_string`」；`❗` 写明确的补测指令
（`FROWID` → `FENTRYID` → `FDETAILID`）；单实体写「一实体一行，稳定」。

`❗` 是刻意保留的诚实缺口 —— 标成 `⇵` 会让读者以为取明细安全。

### Measured — 225 个对象拿到两级键

核心单据全部覆盖：销售订单 / 采购订单 / 销售出库单 / 采购入库单 / 应收单 /
生产订单 → `FID ASC, FROWID ASC`；凭证 → `FVOUCHERID ASC, FENTRYID ASC`。

### Known gap — 385 个对象待补测（认证中断）

`objects/order_pending.json` 列出清单。测量跑到一半 MCP 的 bearer token 过期
（HTTP 401），批量任务中断，**不是这些对象没有行级键**。

`measure_order_string.py` 已加固：失败的对象**保留上一次的值**（不拿假失败覆盖真数据），
且覆盖率低于 50% 时拒绝写文件并报错退出。支持
`--only order_pending.json` 定向补测。

### Fixed — `order_string` 文档从「一格主键」改为两级

改了三处会误导的地方：`shared/large-query-strategy.md` §3.4（含实测矩阵与标记图例）、
`shared/object-model.md` §六之二（补「头主键不够用」的那一用途）、
`SKILL.md` 规则 5 第 6 条与 Verification 清单。

## [1.25.0] - 2026-12-17

### Added — 实测可用性：`⚠️` 标记出 685 个查不到的对象

对活账套逐个 `query_metadata` 核了全部 1750 个对象的 `form_id`，结果：

| 状态 | 数量 | 含义 |
|---|---|---|
| 可查 | 1065 | 正常 |
| **不可查** | **685** | 元数据导出里有表结构，线上报「业务对象不存在」 |

不可查的多半是**本账套没部署/没启用的插件单据**（`BGP_*` 药品流向、`KDF_T_*` 二开单、
部分 `STK_STKCOUNT*` 盘点单）。问题在于其中 **147 个是 hot 级、已有完整字段清单** ——
Agent 会拿着一张查不到的单去构造查询，然后 500 或 0 行。

处理：

- `objects/index.md` 与其他域文件的 `form_id` 列新增 `⚠️` 标记（实测查不到）；
  `✅` 保留原义（实测可查的权威 ID）；
- 不可查对象的字段文件顶部加**红色警示**，说明字段来自表结构、不要拿去构造查询；
- 新增 `objects/verified_queryable.json`（1750 条实测记录）。

### Fixed — 121 个视图补上排序键（此前是空）

`V_*` 视图在元数据导出里没有「主外键」段，所以生成器给不出 `order_string`。但物理表
往往仍有 `FID` / `FNumber`。对 59 个「可查但无排序键」的对象逐个实测，53 个找到可用
列（`FID` 38 / `FNumber` 9 / `FEntryID` 4 / `FCreateDate` 2），加上名字对齐后共 121
个视图补上排序键。

有排序键的对象：**1673/1750**；可查对象中无排序键的只剩 **9** 个。

新增 `objects/measured_order_string.json`。

### Fixed — `field-reference.md` 把 `FAmount` 标成「表头级」是错的

实测（`SAL_SaleOrder`，同一单 30 行）：`FAmount` 逐行不同（512.82 / 1025.64 / 1282.05…）
—— 是**行级原币未税金额**；真正的表头级是 `FBillAmount_LC`（30 行全同）。

而 `objects/fields/SAL_SaleOrder.md` 把 `FAmount` 放在「销售订单-订单明细_F」实体节
—— **字典是对的**。这条印证了字段层次的可靠判据是**实体分节**，不是 `_H`/`_D` 后缀
也信文字描述。

### Changed — 标准取数流程移出 `SKILL.md`，成为 workflow 主干

`SKILL.md` 的 `## Procedure` 原有 73 行（0→8 步完整流程），违反仓库自己的分层约定
「某任务怎么做 → `references/workflows/`」。现改为：

- 新增 `references/workflows/standard-query-procedure.md` —— 完整 0→8 步，含每步的
  准入条件、该开哪个文件、末尾一张「与其他 workflow 的分工」表（哪个场景插在哪一步）；
- `SKILL.md` 的 `## Procedure` 收缩为入口 + 最贵的三条（不猜 `form_id`、必开字段清单、
  必传 `order_string`），细节不重复。

### Changed — 明确 `objects/` 与 `field-reference.md` 的分工

两处都加了对称说明，消除「两份字段描述谁对」的歧义：

| 想知道 | 文件 |
|---|---|
| 这张单**有哪些字段**、行级还是表头级 | `references/objects/fields/<form_id>.md` |
| 字段**能不能用**、会不会 500 | `references/shared/field-reference.md` |
| 引用字段**后缀怎么拼**（`.FName` / `.FDataValue`） | `field-reference.md` §十一 —— **字典只有裸键名，0 处点号路径** |

所以**不能**用字典替代 `field-reference.md`：字典说「有什么」，说不出「不能用」和
「怎么拼」。同理也不能反向替代 —— 字典的 757 份字段清单远比文档里的示例表全。

### Fixed — `object-model.md` 的统计数字全面过期

对象数 1342 → 1750、视图 89 → 123、无主键 93 → 130、主键分布全部重算，并修掉一处
指向不存在的 `references/objects/forms.md` 的引用。

## [1.24.0] - 2026-12-17

### Added — 补齐供应链模块（此前标注为「完全缺失」）

新增 `resources/erp-供应链.html`（430 个对象），对象字典从 1342 涨到 **1750 个对象、
17 个业务域、755 份字段清单文件**。供应链按「查完之后干什么」切成 4 个域，不按 ERP
菜单切：

| 域 | 覆盖 |
|---|---|
| `scm-sales.md` | 销售订单 / 出库 / 发货 / 退货 / 报价 / 价目 / 折扣 / 协议（含信用管理） |
| `scm-purchase.md` | 采购申请 / 订单 / 合同 / 收料 / 比价 / 供应商协同 |
| `scm-inventory.md` | 即时库存 / 调拨 / 盘点 / 批号 / 序列号 / 库龄 / 组织间结算 |
| `scm-barcode.md` | 条码 / 扫码 / 备货 / 分拣 |

关键变化：**销售订单、采购订单、销售出库单、采购入库单、发货通知单现在有真实表单
结构**（628 / 385 / 380 / 297 / 337 个字段，含全部单据体与子单据体），不再是财务侧
7~12 个字段的引用视图。

### Added — `scripts/probe_form_ids.py`：用活账套验证 `form_id`

**`form_id` 与物理表名之间没有函数关系**，这是本版最贵的发现：

| 中文名 | 物理表 | 按表名推 | 实际 |
|---|---|---|---|
| 销售订单 | `T_SAL_ORDER` | `SAL_ORDER` ✗ | `SAL_SaleOrder` |
| 采购订单 | `T_PUR_POORDER` | `PUR_POORDER` ✗ | `PUR_PurchaseOrder` |
| 收料通知单 | `T_PUR_RECEIVE` | `PUR_RECEIVE` ✗ | `PUR_ReceiveBill` |
| 直接调拨单 | `T_STK_STKTRANSFERIN` | `STK_STKTRANSFERIN` ✗ | `STK_TransferDirect` |

新增探测脚本：对活账套逐个 `query_metadata`，只接受「返回的中文名与对象名一致」的
答案（否则宁可不记），结果写入 `objects/verified_form_ids.json`（本账套 917 条）。
对象字典里带 `✅` 的就是这些值。生成器优先用它，读不到就退化成表名推导 —— 裸仓库
里照样能跑。

配套 `scripts/mcp_probe.py`：纯标准库的最小 MCP 客户端（无第三方依赖，与生成器一致）。

### Added — `references/workflows/purchase-to-instock-workflow.md`

采购链路（申请 → 订单 → 收料 → 入库 → 退料）的取数路径。文档里**每条查询串都实
测跑通过**，并记下两个静默失败：

1. **`PUR_MRB` 上「看起来像数量」的键大多恒为 0**：`FBasePOQty`、`FExtAuxUnitQty`、
   `F_BGP_BaseApplyQty` 等 6 个键在 30 行样本里全为 0，只有 `FBaseReplayQty` 非零
   （30/30）。不报错、只返回 0，比 500 难发现。
2. **退料是独立单据、正数**，不是红字入库。「退料以负数进 `STK_InStock`」的旧假设
   未成立，净入库要显式相减。

### Fixed — 「即时库存」被误判成配置对象，字段清单缺失

`STK_Inventory` 没有 `FBillNo` / `FNumber`，`kind_of` 判成「辅助」，`tier_of` 于是
降到 cold、不生成字段文件。但它是在手库存的唯一来源、最高频查询对象。新增
`HOT_REPORT_OBJECTS` 名单（即时库存 / 库存余额 / 收发存汇总 / 批号主档等），把它们
提到 hot。判据写在名单里，没有去动 `kind_of`。

### Fixed — 字段文件重名去重只做一次，25 份清单被静默覆盖

（同 1.23.0 条目，此处合并说明）生成器把撞名改成 `{form_id}__{domain}` 后仍会撞：
`KDS_RPT` 有 10 个对象、`ORG_ORGANIZATIONS` 有 4 个都落在同一域。写出 563 份、磁盘
只剩 538 份。改为循环加序号到唯一。

### Changed — `objects/README.md` 覆盖范围重写

删掉「不含销售 / 采购 / 库存」的警告（已不成立），改为 10 个模块的完整覆盖表，并解释
`✅` 的含义与刷新流程（`probe_form_ids.py` → `build_object_dictionary.py`）。

`references/shared/object-model.md` 同步更新导出覆盖边界。
`inventory-analysis-workflow.md` 里「`SAL_OUTSTOCK` 物料字段需验证」改为实测通过。

## [1.23.0] - 2026-12-17

### Fixed — 「`form_id` 大小写敏感」是错的（实测推翻，波及 16 处）

技能库从 1.x 早期就一直写「`form_id` 大小写敏感，报业务对象不存在时换一次大小写」，
并拿 `T_AR_RECEIVABLE` → `AR_receivable`（小写 r）当证据。**2026-12-17 对活账套实测，
这条结论是错的**：

| 写法 | `query_metadata` | `query_bill_json` |
|---|---|---|
| `AR_RECEIVABLE` | OK，返回 `Id` = `AR_receivable` | 1 行 |
| `AR_receivable` | OK | 1 行 |
| `AR_Receivable` | OK | 1 行 |
| `AR_NOSUCHTHING` | **500「业务对象不存在」** | — |

`BD_Customer`/`BD_CUSTOMER`、`GL_VOUCHER`/`gl_voucher`、`BD_MATERIAL`/`bd_material`、
`AP_PAYBILL`/`ap_paybill`、`BD_Supplier`/`BD_SUPPLIER`、`PRD_MO`/`prd_mo` 同样全部等价。
`field_keys`（`FNumber`/`fnumber`/`FNUMBER`）与 `order_string`（`FMATERIALID ASC`/
`fmaterialid asc`）也一样大小写不敏感。

**真实规则**：服务端按大小写不敏感匹配名称，**返回的 `Id` 才是权威写法**；报「业务
对象不存在」（MsgCode 4）只说明**名字本身错**，换大小写救不回来。

修正位置（`objects/` 下的通过改生成器生效）：

- `scripts/build_object_dictionary.py` —— `candidate_form_id()` 注释、域文件头、`index.md` 头
- `objects/index.md` 与 14 个 `objects/<域>.md`（「报业务对象不存在时换一次大小写」已删）
- `shared/object-model.md` §二（`form_id` 从哪来）
- `SKILL.md` 规则区与 Procedure 第 1 步
- `shared/field-reference.md` §十一「单位字段」行

### Fixed — `FUnitID` 那条「大小写敏感」佐证也是假的

`field-reference.md` §十一原来写「单位字段 `FUnitID`（大写 ID），`FUnitId` 不存在 →
`field_keys` 大小写敏感」。实测：

```
SAL_SaleOrder : FUnitID / FUnitId / funitid  三者均可用
AR_receivable : FUnitID / FUnitId / funitid  三者均报「字段不存在」
```

真因是**应收单没有单位字段**（销售订单有），与大小写无关。该行的「正确做法」改为
「换表单时重新 `query_metadata` 确认，不要靠改大小写试」。

### Fixed — 字段文件重名只去重一次，25 份字段清单被静默覆盖

`build_object_dictionary.py` 的防冲突重命名原来是单次 `if`：撞名时改成
`{form_id}__{domain}`，但**拼域之后仍会撞**（`KDS_RPT` 有 10 个对象、
`ORG_ORGANIZATIONS` 有 4 个、`GL_VOUCHER`/`AP_PAYMATCHLOG`/`BAS_BSBILLMAP` 各 3 个
都落在同一域）。结果：写出 563 份、磁盘只剩 538 份 —— 后写的静默覆盖前一份，索引
链接指向了错的单据。

改为循环加序号直到唯一（`{form_id}__{domain}__2`、`__3` …），并让日志点名每处改号。
现在 `fields/*.md` 的写出数（563）与磁盘数一致。

### Changed — `references/shared/account-facts.md` 瘦身（保留全部实测结论）

该文件是账套私有的实测记录（gitignore + 打包排除），与 `references/objects/` 分工如下：

- `objects/` 是**元数据派生的候选**，脚本重建会整个覆盖，无法承载批注；
- `account-facts.md` 是**实测推翻了什么**，以及元数据里根本没有的东西。

删掉与 `objects/` 逐字重复的部分，其余全部保留：

- 应收单字段映射表 → 指向 `field-reference.md` §13.2（那里是唯一定义处），只留本账套
  实测坑与正负语义（`objects/` 不含业务口径）；
- 日期/状态键的**全量分布数字** → 指向 `objects/index.md`，保留**交叉分布表**（表里
  一列看不出来的信息）、元数据自身拼写错误（`FSTatus`、`FDocumentstatus`）、视图与
  主表拼法差异。

保留不动：已验证 `Id` 表与不存在表单清单、排序键已知偏差（`BD_OPERATORGROUP`
声明 `PK=FOPERATORGROUPID` 但物理表无此列）、收款单/付款单三金额层次、分类值字典
（114 个四级值）、销售基线 #1–#29、错误原文→根因表、私有数据文件索引。

### Added — `objects/README.md` 明确「生成的推荐值会被实测推翻」

新增一段指向 `account-facts.md` 的偏差记录，以 `BD_OPERATORGROUP` 为例说明元数据声明
的 `PK` ≠ 物理表有这列，并声明本目录不含业务口径、分类值字典、基线数字。

## [1.22.0] - 2026-12-17

### Added — 排序键 skills：每张单据推荐 `order_string`

`StartRow` 翻页等价 SQL `OFFSET`。**不传 `order_string` 时服务端不保证跨请求顺序**，
第 2 页可能与第 1 页重叠、同时另一行被整页跳过 —— 而行数还对得上，去重也发现不了。
这正是本技能历史上记过的「导出 14,657 行但汇总差 263 片」的根因。

MCP 2.0.1（2026-12-16）给 `query_bill_to_file` / `query_bill_range` 补上了
`order_string`，但**默认仍是空串**，所以不传就还是旧行为。本版把「该传什么」做成
可查的表：

- `objects/index.md` 新增**「排序键」列**（全账套 823 个对象有主键可直接填）；
- `objects/<域>.md` 的「对象一览」与常查对象小节同样标出排序键；
- `objects/fields/<form_id>.md` 顶部写明该对象的 `order_string`，每个实体小节标出主键；
- `shared/large-query-strategy.md` 新增 **§3.4 排序键**：哪些工具收、填什么、多键与
  方向、表体级排序、验证方法；
- `shared/object-model.md` 新增 **§六之二 主键的三个用途**（`key_field` / `order_string` /
  翻页去重是同一个元数据事实）；
- `SKILL.md` 规则 5 新增第 6 条硬规则，Procedure 第 4/5 步与 Verification 各加一条。

### Fixed — 三处「服务端没有 order_string 参数」的过期断言

1. `large-query-strategy.md` §3.1「`OrderString` 恒为空」与 §3.3「两者都没有
   `order_string` 参数」——MCP 2.0.1 起已不成立；
2. `account-facts.md` #22「落盘导出无法控制行序；服务端没有该参数」；
3. `export-and-pivot-workflow.md`「`query_bill_to_file`（无排序）」。

保留原判断的**结论**（分片仍是汇总首选），只改「不能排序」这部分事实。

### Measured — 主键分布与实测结论

元数据「主外键」段的 `PK` 是本账套唯一可靠的主键来源。1342 个对象的头实体主键分布：
`FID` 993 · `FENTRYID` 32 · `FRPTID` 19 · `FITEMID` 12 · `FSCHEMEID` 11 ·
`FVOUCHERID` 7 · `FMATERIALID`/`FCUSTID`/`FSUPPLIERID`/`FORGID`/`FDEPTID`/`FALTERID`
各数个 · **93 个对象无 `PK`**（视图与联表）。

**实测（2026-12-17，向本账套真实下发 30 个随机对象）：**

- 16/17 个排序键直接可用；`BD_OPERATORGROUP` 的元数据 `PK`（`FOPERATORGROUPID`）
  **在实际列里不存在** —— 证明「元数据声明 ≠ 物理列」，已在文档里要求首次使用先探一次；
- `FID ASC` 前两页行键集合无交集；`FID DESC` / 小写 `asc` / 多键 `FDATE ASC, FID ASC`
  均生效；
- 列名写错（`FNOSUCHFIELD`）与 `BD_MATERIAL` 上写 `FID` 都返回
  `列名 'X' 无效`，且**外层是 `Result`、没有 `rows`** —— 只看 `rows` 会误判成「0 行」；
- 反例校准：`ER_ExpenseReimb` 在本账套也不存在（`form_id` 与表名不同源），
  `AR_MATCK` 无 `FBillNo`。这两条与排序无关，记录以免误判。

### Documented — 三类失败的错误原文对照

`列名无效` / `业务对象不存在` / `元数据中标识为X的字段不存在` / `模块未购买` 四者
成因不同，都不该去改 `order_string` 以外的参数。已写入
`shared/large-query-strategy.md` §3.4 与 `account-facts.md`。

## [1.21.0] - 2026-12-17

### Added — 对象字典下沉到字段级：`form_id` → 实体 → 字段

1.20.0 的对象字典只到「对象」一层：`form_id`、表名、日期/状态键、约 30 个常用字段。
问题是用户问「查某单据的**明细**」时，仍要现场 `query_metadata` 才知道明细字段叫什么。
本版把字典下沉到字段级，分三层：

| 层 | 文件 | 回答什么 |
|---|---|---|
| 索引 | `objects/index.md` | 全账套 1342 个对象：中文名 → `form_id` 候选 / 实体表 / 类型 / 日期 / 状态 / 字段数 |
| 业务域 | `objects/<域>.md`（14 个） | 本域对象清单；常查对象列出**实体表结构**（单据头 / 单据体 / 子单据体）与常用键 |
| 字段 | `objects/fields/<form_id>.md`（538 个） | **一个对象的全部字段**，按实体分节，逐字段给出 标识 / 标题 / 类型 / 常用标记 |

**按实体分节是这次改动的关键。** 每个 `## N. <实体名>` 就是一个实体：第 1 节是单据头
（组织、客户、日期），之后是单据体 / 子单据体（物料、数量、单价、金额、税额 = 明细）。
「这个键在单据头还是单据体」从此看节标题即可，不必再靠 `_H` / `_D` 后缀猜 ——
本账套到处都有反例。

规模：1342 对象 / 35,019 字段，558 个对象有字段文件，单文件平均 2.9 KB（按需加载）。

### Fixed — 三个生成器缺陷（都会让字段清单悄悄出错）

1. **`COLD_TITLE` 里的「通知」误伤真实单据。** `生产发料通知单` 因名字含「通知」被判成
   配置类，字段清单整个不生成。已从关键词表移除「通知」「单据」。
2. **系统记账字段没被过滤。** `BOILERPLATE` 只写了 `FCreator` 而数据里是 `FCreatorId`，
   正则永远不命中 —— 每个实体都多出十几个创建人/审核人/作废字段。改用
   `(?i:)` 不区分大小写 + `(Id)?` 可选后缀。
3. **同名对象静默覆盖字段文件。** `ORG_ORGANIZATIONS` 有 5 个对象、`ER_EXPENSEREIMB`
   有 2 个，都写同一个文件名，后写的覆盖前一份，索引链接指向错的单据。现在冲突时
   拼业务域重命名，并清理上一轮残留文件。

### Fixed — 引用校验升级为两段

`scripts/check_references.py` 原来只校验 `references/...` 形式。本版新增对象字典内部
链接（`objects/fields/<form>.md`）的校验 —— 800+ 条链接里错一条就是「读到了另一张单据
的字段」，属于静默错答而非 404。当前 699 条引用 / 0 断链。

### Documented — 导出覆盖边界

本账套元数据导出只含 10 个模块（生产制造、财务会计、税务管理、成本管理、资产管理、
员工服务、客户关系管理、系统管理、基础管理、BOS），**不含销售 / 采购 / 库存**。
销售订单、采购订单、销售出库单、采购入库单、发货通知单在字典里只有财务/成本视角的
引用视图（7~12 字段），不是真实表单。这个边界写进了 `objects/README.md`、
`shared/object-model.md` §七 与 `SKILL.md`「按业务域找对象」，避免被当成完整字段表用。

## [1.20.0] - 2026-12-17

### Added — 参考文件按职责分四层，新增账套对象字典

`references/` 原本是 22 个平铺文件，职责有交叉（字段可用性与业务口径都散在里面）。
本版按「一个文件只负责一类问题」重排为四层：

| 层 | 目录 | 职责 |
|---|---|---|
| 口径 | `references/rules/` | 业务规则的唯一事实来源（状态默认值、字段选型、净销售、分类层级、组织对照） |
| 通用 | `references/shared/` | 跨任务共用的方法与契约（澄清、交付、参数写法、结果契约、字段陷阱、错误归因、元数据模型） |
| 流程 | `references/workflows/` | 一个任务一个文件（日报、分析、库存、追踪、导出、对账、写操作、凭证） |
| 对象 | `references/objects/` | 本账套存在哪些对象、`form_id` 候选、日期/状态键（私有，脚本生成） |

**新增 `references/shared/object-model.md`**：元数据三层结构、`form_id` 的四个来源、
物理表命名（`T_` / `V_` / `_L` / `_LK` / `_O` / `_P`）、实体层次判据。

**新增 `references/objects/`（账套私有）**：由 `scripts/build_object_dictionary.py`
从 ERP 元数据导出（`resources/*.html`，UTF-16LE）生成，覆盖 **1342 个对象、35,019
个字段**，按 ERP 二级模块拆成 13 个文件。每个对象给出 `form_id` 候选、日期键、
状态键与约 30 个业务字段标识。已在 `.gitignore` 与 `scripts/package_skill.sh`
双重排除，不进版本库、不进 `.skill` 分发包。

**新增两个校验脚本：**

- `scripts/check_references.py`（`make refs`）—— 校验所有 `` `references/....md` ``
  引用路径可达。引用在这里是**加载指令**，Agent 会把它变成
  `skill_view(file_path=...)`，路径失效就是运行期失败，不是排版问题。
- `scripts/package_skill.sh` —— 反向校验从 `grep -Fx` 改为 shell glob：原实现无法
  匹配 `references/objects/*` 这类通配项，整目录会静默漏过。另补正向校验（三层
  必需文件缺一即构建失败）。

### Fixed — 收款单 / 付款单的金额字段层次记错了

逐字段核对元数据后确认两处方向性错误：

| 旧记录 | 实际 |
|---|---|
| 收款单总额 = `FRECTOTALAMOUNTFOR` / `FRECTOTALAMOUNT` | 这两个是**表体的「应收金额」**；表头总额是 `FRECAMOUNT`（本位币）/ `FRECAMOUNTFOR`（原币） |
| 付款单总额 = `FPAYTOTALAMOUNTFOR` / `FPAYTOTALAMOUNT` | 这两个是**表体**字段（每行重复）；表头应付金额是 `FPAYTOTALAMOUNT_H` / `FPAYTOTALAMOUNTFOR_H` |
| `FREALRECAMOUNTFOR` 标注为「本位币」 | `FREALRECAMOUNTFOR` 是**原币**；本位币是 `FREALRECAMOUNT_H` |

同时明确 `_H` = 表头（Header）、`FOR` = 原币 —— 两个维度独立，可叠加出现
（`FPAYTOTALAMOUNTFOR_H` = 表头 + 原币）。`field-reference.md` §八 / §13.3 与
`account-facts.md` 已同步，并保留「已作废」记录说明来由。

### Fixed — 日期/状态键大小写：从「按模块分片」改为「两条独立轴」

元数据导出实测：**日期键与状态键是两个独立的维度，不能从一个推另一个。**

| 组合 | 对象数 | 典型对象 |
|---|---|---|
| `FDATE` + `FDOCUMENTSTATUS` | 14 | 应付单、收款单、付款单、付款申请单、增值税发票 |
| `FDATE` + `FDocumentStatus` | 16 | **应收单**、其他应收单、其他应付单、月末发出商品单 |
| `FDate` + `FDOCUMENTSTATUS` | 14 | 内部应收清理单、坏账损失单、应收核销单、调汇单 |
| `FDate` + `FDocumentStatus` | 120 | 销售、生产、费用、库存、总账凭证（多数） |

原先把应收类一律记成全大写，对应的状态键是错的。另记录元数据自身拼错的
`FSTatus`（4 个对象）与 `FDocumentstatus`（2 个对象），以及视图与主表拼法不同
（`V_CN_PAYBILL` 是驼峰，`T_AP_PAYBILL` 全大写）。

`SKILL.md` 新增规则 4.5 与 Core rule 2 / 4 的补注，Verification 增两条自检。

### Changed — 文档与仓库卫生

- `README.md` / `README.en.md` 重写目录结构与设计理念：修正了早已失效的文件名
  （`verified-fields.md`、`customization-guide.md`、`deployment-notes.md` 等均不存在）。
- `CONTRIBUTING.md` 新增「改动该落在哪一层」判定表与 `make verify` 流程。
- `CLAUDE.md` 补分层约定与脚本清单。
- `Makefile` 新增 `refs` / `verify` 目标。
- 「应收单 `D` = 作废」一条标注为**导出无法自证**（元数据默认值对两张单据写的是同一
  句套话），需以 `query_metadata` 的 `Extends` 为准。

## [1.19.0] - 2026-12-16

### Changed — 三金额从「销售类」扩到「全部单据」，并新增强制核对闸门

上版只把三金额限在销售类 5 张单据。本版实测后扩到**全部有税结构的单据**，
并把它从「取值规则」升级为**交付前的必过校验**。

**新增实测（认证 MCP，本账套）：**

| 单据 | 恒等式（表头级 / 行级） |
|---|---|
| `PUR_PurchaseOrder` 采购订单 | 400/400 / 400/400 |
| `STK_InStock` 采购入库单 | 400/400 / 400/400 |
| `SAL_DELIVERYNOTICE` 发货通知单 | 400/400 / 400/400 |

这三张单据的金额字段与销售订单**完全同名同层次**（`FAllAmount_LC` /
`FAmount_LC` / `FTaxAmount_LC` + `FBill*` 表头级）。至此 **8 张单据共用一套命名**。

**发现并记录一个例外**：`AR_receiveBill`（收款单）与 `AP_PAYBILL`（付款单）虽有
「不含税/税额」字段，但**恒为 0**（收款单 400/400 行两者均 0，付款单税额非零 0/400）。
它们**没有三金额结构**，只报总额并声明不适用恒等式——不要为了凑三列而输出两个 0。

**新增强制闸门**（`mcp-result-contract.md` §3.4，成为金额核对的唯一定义处）：

汇总了金额的结果，报给用户之前必须跑完三项，全过才能出结论：

1. 逐行 `价税合计 = 不含税 + 税额`（容差 ±0.02）；
2. 汇总 `Σ价税 = Σ不含税 + Σ税额`；
3. 三项在**同一批行**上求和（不能分三次查）。

含 stdlib 代码模板与失败排查顺序（先查层次 → 再查行集 → 最后才怀疑字段）。
核对结果必须写进「执行情况」一行，**没写就等于没做**。

### Changed — 规则落地位置

- `sales-business-rules.md` §2.2 从销售类扩为全单据，新增 §2.2.6「汇总完必须核对」；
- `SKILL.md` 规则 4 新增「金额核对」行；Core rules 追加第 8 条；Verification 增 3 条；
- `mcp-result-contract.md` §三 重编号为 3.1–3.4（原本只有无编号小节，新增内容排最后）；
- `delivery-rules.md` 的「执行情况」必填项新增「汇总金额类」一行；
- 四个汇总类工作流（`daily-report` / `sales-analysis` / `periodic-report` /
  `reconciliation`）各自新增「出报表前的金额核对」段，均引用 §3.4 不复述细节。

### Fixed — 字段表与旧说法的矛盾

- `field-reference.md` 四、五两章（`STK_InStock` / `PUR_PurchaseOrder`）与新增的
  五之二（`SAL_DELIVERYNOTICE`）补齐三金额字段；删除「采购侧未验证本位币」的旧断言。
- `order-tracking-workflow.md` 的字段差异表修正：`SAL_DELIVERYNOTICE` / `STK_InStock` /
  `PUR_PurchaseOrder` 原来标作「—」或「未验证」，实测均有完整三金额；
  补充 `AR_receivable` 与收款/付款单两行。
- 修正重编号后失效的 3 处 `§13.3` 引用（指向新的 `§13.4`），并消除 §13.1 里
  与「8 张单据」重复的采购次级表格。

## [1.18.0] - 2026-12-16

### Added — 金额统计改为「三金额必报」

业务要求：销售口关注**价税合计**，财务口关注**不含税**。只给一个数字必然被另一侧
追问。因此「统计金额」的请求一律同时给出三项，缺一不可：

| 项 | 行级字段（本位币） | 用途 |
|---|---|---|
| 价税合计 | `FAllAmount_LC` | 销售口：合同额、开票额 |
| 不含税金额 | `FAmount_LC` | 财务口：确认收入 |
| 税额 | `FTaxAmount_LC` | 校验项 + 税务口径 |

- **`field-reference.md` 新增 §十三「跨单据金额字段矩阵」**，成为这 6 个字段「在哪张
  单据上叫什么、行级还是表头级」的唯一定义处。内含：5 张销售类单据命名完全一致的
  规律（`FBill` 前缀=表头级、裸名=行级、`_LC`=本位币）、应收单 `AR_receivable`
  **反方向**命名（无后缀=本位币，`For`=原币）、恒等式实测覆盖率、换部署确认步骤。
- **`sales-business-rules.md` §2.2 重写**为「金额一次报三项」，并标为口径唯一来源；
  §4.5 净销售公式、§5.2 固定回答格式、§七 概念表同步为三项各自相减。
- **`SKILL.md` 规则 4 / Core rules / Verification** 同步；表单 ID 表补入
  `SAL_RETURNSTOCK`（销售退货单）。
- 受影响工作流的 `field_keys` 全部补齐三项金额：`daily-report` /`sales-analysis` /
  `periodic-report` / `order-tracking` / `reconciliation` / `export-and-pivot`，加
  `org-structure` / `large-query-strategy` / `common-errors` 中的查询模板。
- `report-example.md` 的汇总表、月度表、验证段改为三项金额，数字精确自洽
  （`净价税 = 净不含税 + 净税额`，月度合计 = 总计）。

### Fixed — 金额字段的既有错误

- **`account-facts.md` 把销售订单价税合计写成 `FAllAmount`（原币）**，现改为本位币
  `FAllAmount_LC`，并区分行级/表头级。
- **表体 `FTaxAmount` 被当成行级税额。** 实测它逐行相同（表头税额重复），行级是
  `FEntryTaxAmount`（且 `FEntryTaxAmount == FTaxAmount_LC` 400/400）。已在 §十三、
  `sales-business-rules.md` §2.2.3、29 列网格第 23 列三处标注。
- **`field-reference.md` §三 SAL_OUTSTOCK 把 `FAllAmount` 写成「表头级」**，实测为
  行级（表头级是 `FBillAllAmount`）。29 列网格第 23 列「表体无 `FTaxAmount`」同样是错的。
- 消除三处失效的章节引用（`§行级与表头级`、`§什么时候才需要按 FBillNo 去重`），
  统一指向 §十三；并清除全部「只用 `FAllAmount_LC`、不得用 `FAmount`」的旧表述。

### Verified

对 6 张单据做全量实测（认证 MCP，2026-12-16）：

- `价税合计 = 不含税 + 税额` 在表头级与行级均 100% 通过（容差 ±0.02）；
- `表头级 = Σ 行级`：437/437、461/461、118/119、781/781、631/631，应收单 28/29；
  各 1 单不吻合是 `top_count` 截断导致的未取全，非数据异常；
- 5 张销售类单据的三项金额字段名**完全一致**，应收单为另一套且方向相反。

## [1.16.0] - 2026-12-13

### Fixed — 与 MCP server 1.9.0 实际架构对齐

全面审查后修正技能中与 server 源码不符、彼此冲突、重复的描述。以
`/data/repos/kingdee-k3cloud-mcp` 的 `server.py` / `tools/*.py` 为准：

- **`order_string` 不存在于 `query_bill_to_file` / `query_bill_range`。** 原文让这两个
  工具「必须传 `order_string`」「响应里的 `order_string` 为空就必须重跑」，并虚构了
  `order_source` 字段与「服务端按元数据自动推导排序」的行为——server 里都是
  `"OrderString": ""` 硬编码，两个工具签名里根本没有该参数。改为：只有
  `query_bill` / `query_bill_json` / `query_bill_all` 有这个参数；落盘工具的风险是
  「重行/漏行」，判据改成导出后按唯一键去重再比对合计。
- **`query_bill_range` 的过滤参数是 `extra_filter`。** 原文写「它静默丢弃
  `filter_string`」，会让读者以为该工具无法按业务条件过滤；实际是参数名不同，传对了
  就以 `(extra_filter) AND <日期条件>` 生效。改为正确参数名 + 反向对照验证要求。
- **`count_bill` 支持 `key_field`。** 原文说「`count_bill` 对 `BD_MATERIAL` /
  `BD_Customer` 无效，只能用 `query_bill_to_file(max_rows=1000000)` 代替」。server
  早已有 `key_field` 参数，传 `FMATERIALID` / `FCUSTID` 即可。
- **`query_bill_range` 没有 `max_rows` 参数。** 原文称它「按分片计 `max_rows`」；实际
  是服务端硬编码每片 500,000。

### Changed — 消除跨文件矛盾与重复

- **分片策略统一。** `SKILL.md` 规定「不按时间分片」，但
  `export-and-pivot-workflow.md` / `sales-analysis-workflow.md` /
  `periodic-report-workflow.md` / `cross-form-material-lookup.md` 仍把
  `query_bill_range(chunk=...)` 当作跨月常规做法，甚至写「单月 ≥5000 行就 `chunk=week`」。
  统一为：默认一次 `query_bill_to_file`，仅真实 300s 超时后才用 `query_bill_range`。
- **金额字段统一 `FAllAmount_LC`。** `sales-analysis-workflow.md` /
  `periodic-report-workflow.md` / `org-structure.md` / `daily-report-workflow.md`
  多处用 `FAllAmount`，与 `sales-business-rules.md` §2.2「不得用 `FAllAmount`」直接
  冲突。销售单场景全部改为本位币字段（采购侧表单字段名不同，保留原样）。
- **`daily-report-workflow.md` 内部自相矛盾**：Step 1 说「不要按 `FBillNo` 去重」，
  后文「FAllAmount 去重处理方法」又按 `FBillNo` 分组求和。改为统一「行级直接累加、
  订单数才去重」。
- **`tool_call` 桥接说法矛盾**：`SKILL.md` 规则 2 要求经 `tool_call`，Pitfalls 却让
  「统一用直接工具调用」；`this-deployment.md` 也有同样错误说法。改为：MCP 工具必须
  经 `tool_call`，报 `'calls' is not valid JSON` 是参数形状问题（一次只发一个本地工具）。
- **去掉过时的 5000 行上限残留**（`reconciliation-workflow.md` §四、
  `this-deployment.md` 第 6/21 条），与 `count_bill` 改用 `TopRowCount=0` 的事实一致。

### Changed — 文件归位与去重

- **删除 `references/a1uv-q2-sales.md`**：它是未接入 SKILL.md 路由表的孤儿文件，内容
  还带一份多余的 skill frontmatter，其余内容与 `this-deployment.md` /
  `sales-business-rules.md` 重复。其中唯一有价值的「多组织 0 行配对探针」并入
  `sales-business-rules.md` §6.4。
- **删除 `references/cross-form-lookup.md`**：与 `customer-query-guide.md` 讲同一件事
  （客户档案跨表取值），且从未被 SKILL.md 引用。内容并入
  `customer-query-guide.md`「跨表取客户属性」。
- **`SKILL.md` 的「自定义配置指南」移出**：它与 `customization-guide.md` 重复，且
  细节含糊。`SKILL.md` 只留一段指路，具体探索流程归 `customization-guide.md`，
  `FDocumentStatus` 枚举归该文件的新小节。
- **`verified-fields.md` 收纳字段级细节**：新增 §十一「跨表单通用陷阱」与 §十二
  「字段级的隐蔽失败」，`SKILL.md` Pitfalls 里同主题的十余条收敛为一行指针，避免
  两处漂移。同时修正重复的章节号（两个「七」）与目录。
- **去掉 `SKILL.md` Pitfalls 中重复的 `max_rows` / `output_path` / spillover 条目**，
  各保留一处权威描述 + 指针。

### Changed — 职责边界

- 每个 `references/*.md` 开头补一行「本文件负责 / 不负责」，声明它与其他文件的分工。
- 修正悬空引用：`SOUL.md` §3.2（不存在，该内容本就在 `SKILL.md` 规则 5）、
  `SKILL.md` 内部「见 §3.1」、`MEDIA:` 误指 `§2.8`（实际是 §2.9「文件交付」）。

### Changed — 并入 Hermes 部署副本内容

- **并入 Hermes 部署副本（`$HERMES_HOME/skills/productivity/kingdee-k3cloud/`）中仅存于
  该副本的三处内容，之后该副本已删除，本仓库目录成为唯一事实来源：**
  - `SKILL.md` 贯穿全程三条：明确「思考也要中文」、计划块只需列业务步骤（规则 1）、
    每次调用后补一句中文小结并禁止 `Used 2 tools` 这类无信息量过场。
  - `references/interaction-rules.md` 新增 §3.0 交付流程（落盘 → 取返回 `path` →
    需要 xlsx 时本地转换 → 交付五要素 → `MEDIA:`），§3.4 改为「获取方式要按环境
    如实说」；禁止事项补充「已导出 Excel 但实际只有 csv」与
    `[下载](file:///path)` 的反例。
  - `references/this-deployment.md` 第 16–21 条按序号重排（原 16–21 与 18–21 两段
    交错，markdownlint MD029 报错），内容未改。

### Changed — 部署笔记改名

- **`references/this-deployment.md` → `references/deployment-notes.md`**，
  模板同步改为 **`deployment-notes.example.md`**。
  - 原因：`this-deployment` 是代词式命名，脱离上下文不成立，也不说明文件装的是什么。
    该文件实际是「这个部署的实测事实 + 已验证基线」，`deployment-notes` 直接说明角色。
  - **刻意不把客户主体写进文件名**：文件名会出现在 `README.md`、`.gitignore`、
    `scripts/package_skill.sh` 这些**公开提交**的文件里，写真实法人主体等于绕过
    仓库刻意做的隐私隔离（见 `package_skill.sh` 顶部注释）。
  - 同步更新：`.gitignore`（含 ignore 规则与注释）、`scripts/package_skill.sh`
    的 `private_paths` 排除清单、`SKILL.md` 路由表与正文引用、5 个 `references/*.md`
    的交叉引用、`README.md` / `README.en.md`。
  - **`.gitignore` 与 `package_skill.sh` 的行为经复测**：新文件名仍被忽略、仍在
    打包排除清单内，私有笔记不会进入版本库或 `.skill` 包。

## [1.15.0] - 2026-12-06

### Changed

- **计划里禁止出现「读取 skill / references」。** 实际运行中计划被写成：

  ```text
  1. 读取 references/this-deployment.md 确认 A1-UV 分类字典和字段
  2. 读取 references/sales-business-rules.md 确认销售统计口径
  3. 用 count_bill 探测三张单据…
  ```

  前两条是**内部准备动作**，不是用户能据此判断方向的工作步骤，白白占掉计划的前
  两位。现明确：**计划只列工具调用与计算**，每条为
  `编号 + 工具名 + — + 目的`。

- **每次调用改为带编号的结构化块。** 原格式是散句
  （`现在探测数据量。调用 count_bill，参数…，理由…`），扫读性差。新格式：

  ```markdown
  **第 1 步 / 共 4 步：探测数据量**

  - 工具：`count_bill`
  - 参数：`form_id="SAL_SaleOrder"`，`filter_string="…"`
  - 目的：判断销售订单是否需要分页

  ✅ 结果：销售订单 2,957 行，退货通知单 464 行，退货通知单新 0 行，均未截断。
  ```

  三个价值：① 编号与计划一致，用户能把「计划的第 2 步」和「正在执行的第 2 步」
  直接对上；② `工具/参数/目的` 固定小节，扫一眼就知道要点；③ 结果紧跟在块内，
  不必在对话里另找。

### Note

四处 `SOUL.md`（`/data/services/hermes`、`hermes-dev`、`hermes-agent-prod`、
`hermes-agent-prod/docker`）已同步为 98 行一致版本，均含上述两条约束。
**SOUL.md 在进程启动时读取，改完需重启 gateway。**

- 版本 1.14.1 → 1.15.0。

## [1.14.1] - 2026-12-06

### Fixed

- **计划被压成一行。** `SOUL.md` 与技能里的示例都写成
  `计划：1) … 2) … 3) …` 单行格式，模型照着示例输出，导致计划无法扫读。
  现改为**编号列表、一步一行**，并在两处都显式标注禁止的单行形态。

  正确：

  ```markdown
  **计划：**

  1. 用 count_bill 探测三张单据在 2026-11 的数据量
  2. 用 query_bill_range 按月分片查询，按 A1-UV 四级分类过滤
  3. 在代码中汇总净销售数量与净销售额
  4. 输出汇总表格和 CSV 文件
  ```

  禁止：`❌ 计划：1) … 2) … 3) …`

- 四处 `SOUL.md`（`/data/services/hermes`、`hermes-dev`、
  `hermes-agent-prod`、`hermes-agent-prod/docker`）已同步为 80 行一致版本，
  均含 `one step per line` 硬要求。

## [1.14.0] - 2026-12-06

> 本轮修两个"表面看已改、实际未生效"的问题，并新增文件卡片要求。

### 根因：生产环境读的不是我改的那份 SOUL.md

上一版把叙述规则写进了 `/data/services/hermes/SOUL.md`，但**生产 gateway 进程的
cwd 是 `/data/repos/hermes-agent-prod`**，实际加载的是
`/data/repos/hermes-agent-prod/SOUL.md`（仍是旧版，含
`no narrating tool calls the user can see`）。所以规则一直没生效。

已同步四处（每处均先备份 `SOUL.md.bak-<时间戳>`）：

| 位置 | 作用 |
|---|---|
| `/data/services/hermes/SOUL.md` | 生产 HERMES_HOME |
| `/data/repos/hermes-agent-prod/SOUL.md` | **生产进程 cwd —— 真正的加载源** |
| `/data/services/hermes-dev/SOUL.md` | 开发环境 |
| `/data/repos/hermes-agent-prod/docker/SOUL.md` | 容器镜像模板 |

### Added

- **`interaction-rules.md` §3.2.1：交付文件必须输出 Preview 卡片。**
  Hermes Desktop/Webapp 把下面这行渲染成带「下载」「打开预览」按钮的卡片：

  ```markdown
  [Preview: 文件名.csv](#preview:<URL编码后的绝对路径>)
  ```

  已用前端真实正则（`apps/desktop/src/lib/preview-targets.ts` 的
  `PREVIEW_MARKDOWN_RE`）验证：生成的行能匹配，解码后路径正确。
  同时给出 `preview_link()` 辅助函数与「不要按客户端能力判断是否输出」的原则
  （不支持的客户端会退化成普通链接，无害；漏掉用户就得自己去服务器找文件）。
- **`SKILL.md` 规则 3 补 Preview 卡片要求**，含 `urllib.parse.quote(path, safe='')`
  编码警告。

### Changed

- **`SKILL.md` 规则 2 补"自检口诀"**：`先把这段话写完，再发工具，顺序不能反。`
  并明确 `Used 6 tools` / `Reading tool details` 是**工具卡片的自动标题**，
  不是说明——只写这些等于什么都没说。

- 版本 1.13.0 → 1.14.0。

## [1.13.0] - 2026-12-06

> 本轮定位到一个**根因**：前三轮反复强化「中文思考 + 调用前说明 + 调用后小结」，
> 但实际使用中依然是英文思考、依然是结果出来后才补工具信息。原因不在技能 ——
> 在**系统提示词层**。

### 根因

`~/.hermes/SOUL.md`（人格配置，优先级高于技能）里有两句：

```text
never a replay of the process          ← 压制"调用后小结"
no narrating tool calls the user can see ← 压制"调用前说明"
```

技能再怎么要求，都会先被这两句覆盖掉。而「思考用中文」在 SOUL.md 里**完全没提**，
全局默认是英文。

### Added

- **`interaction-rules.md` §2.5.1：与「简洁/不叙述」类全局指令的冲突处理。**
  给出三行对照表区分「全局指令压制的冗余」与「本技能要求的narration」：

  | 全局指令压制的是 | 本技能要求的是 |
  |---|---|
  | 跑完后复述整段流程 | **执行前**一句话说明下一步要做什么 |
  | 把工具调用日志当结论 | **执行后**一句话说明拿到了什么 |
  | 长篇叙述思考过程 | 多步任务的简短计划（3–5 行） |

  并明确：**多步数据查询任务里，本技能的要求优先**，因为一轮 ERP 查询成本高、
  口径错了要重跑。附自检句：「用户现在能判断我方向对不对吗？不能，就必须写。」
- **`SKILL.md` 规则 0 补上「改了技能仍无效怎么办」。** 明确指出思考语言由
  系统提示词/人格配置决定，优先级高于技能；给出可直接粘进人格配置的两句
  `Always think and answer in Chinese` + `Field names... stay in their original form`。
- **`SKILL.md` 规则 2 末尾补冲突优先级说明**，指向 §2.5.1。

### Note

本轮同时修改了**部署配置** `/data/services/hermes/SOUL.md`（已备份为
`SOUL.md.bak-20261206-181700`），追加「Language and narrating data work」一节：
中文思考 + 计划先行 + 调用前说明 + 调用后小结，并显式声明覆盖上文那两句。
这一处不是本仓库的文件，但它是这三条规则能否真正生效的关键。

- 版本 1.12.0 → 1.13.0。

## [1.12.0] - 2026-12-06

> 交互契约强化：实际使用中发现四项均未落地 —— 思考仍为英文、调用前无目的说明、
> 调用后无结果小结、计划未固定。本次把这四项升为硬规则并写进校验清单。

### Added

- **规则 0.5：先给出计划再动手。** 多步任务开工前先列「几步 / 每步什么工具 /
  怎么算」，用户看过再跑。中途换方案要写“计划调整：…”，不得默默换。
  实测截图里“先给计划”那段是有效的，本版将其从“偶发好习惯”升为规则。
- **§2.6：调用后必须补一句中文小结。** 这是最容易漏的一半 —— 工具卡片只显示
  原始输出，用户需要一句人话总结。给出六类场景（查询/探测/落盘/元数据/失败/空结果）
  各自必须包含的字段，并附反例（`Used 3 tools`、仅有“已导出”、跑完不说话）。
- **小结的固定格式**：`✅ 查询完成：销售订单 2,957 行、退货通知单 464 行，
  均未截断。` —— 至少包含「成功/失败 + 关键数字 + 是否完整」。

### Changed

- **规则 0（中文）补上“思考也算”的落地方法。** 原文只说“思考用中文”，未给可执行
  动作。新增：**第一句 reasoning 就用中文起头**（“先确认…”、“这里要看…”），
  不要先写英文再翻译；并说明“思考语言是最容易失守的一项，因为它不可见、
  没人当场纠正”。
- **规则 0 的反例清单扩充**：加入 `Reading tool details`（截图里实际出现过的过场）。
- **硬规则从五条扩到六条**（新增规则 0.5）；`interaction-rules.md` 也从四条扩到五条。
- `SKILL.md` 的 Procedure 开头从“贯穿全程的两条”改为“三条”（中文 / 计划 /
  调用前后双向说明）。
- `SKILL.md` 的 Verification 新增两项：每次调用后都小结过、多步任务先给过计划。
- `interaction-rules.md` §四的优先级表把“中文”提到第一位（原为“不猜”）。
- 版本 1.11.0 → 1.12.0。

## [1.11.0] - 2026-12-06

> 实测基础：`SAL_SaleOrder` 2026-11 全量与 `BD_MATERIAL` 209,102 行有分类的物料。

### Fixed

- **「销售类型默认不过滤」是错的，已改为强制排除换货订单。** 原文写
  「普通查询不按销售类型过滤」，且理由写成「换货订单的数量与价税合计均为 0，
  留着不影响求和结果」——**数量那半句是错的**。实测 2026-11：换货订单
  （`F_BGP_COMBO = '2'`）共 5,079 行，贡献 **9,374 件数量** 与仅 19,542.50 金额
  （其中 5,031 行金额为 0）。不计入排除，销量会虚高而金额几乎不变，错误极隐蔽。
  新规则：**只要统计数量或金额，就必须加 `F_BGP_COMBO <> '2'`**。
  同时补充：**不要**改用 `FAllAmount_LC = 0` 排除（会连带剔除 4,966 行正常订单）；
  另发现备货订单（`4`）金额 100% 为 0，但默认不排除，仅在数字与 ERP 界面不符时提示。
- **分类字典漏整个`视力保健`分支。** 上一版用 `F_BGP_TEXT_BCN4 <> ''` 作基础过滤，
  而 83,601 行（~40%）物料只有前三级、无四级值，导致漏掉一级 `视力保健` /
  二级与三级 `其他视力保健`。已改为 `F_BGP_TEXT_BCN <> ''` 重拉全量
  （209,102 行），基数从 4/6/32/114 修正为 **5/7/33/114**。
- **`this-deployment.example.md` 的取数模板同样改用 `BCN <> ''`**，避免其他部署照搬
  时重踩。

### Added

- **分类识别的四段阶梯（严格按优先级）。** 新增 `sales-business-rules.md` §6.2.1：
  值字典 → **四级 `BCN4` → 三级 `BCN3` → 二级 `BCN2` → 一级 `BCN`** →
  规格型号 `FSpecification like` → 商品名称 `FName like`，命中即停。
  实测每个语义层级的值只落在自己那一级（`非球面晶体`→仅三级、`A1-UV`→仅四级），
  所以逐级探测可靠。
- **大小写敏感性实测结论：不需要手工处理。** `=` 与 `like` 都大小写不敏感，
  `a1-uv` / `A1-uv` / `a1-UV` 均等同 `A1-UV`（均返回 471）；但首尾空格会失败。
- **跨级重名表（8 个值）。** `医用冷敷贴` 同时是二级/三级/四级，`其他视力保健`
  是二/三级，`动物晶体`/`动物粘弹剂`/`泪液分泌检测滤纸`/`硬性接触镜验配试纸`/
  `预装多焦TORIC`/`预装扩景深TORIC` 是三级+四级。遇到时必须**取并集**，
  否则只取最高优先级那级会漏数据。
- **回退口径的噪声实测。** `A1-UV`：四级分类 471 个物料 vs 规格型号 703 个
  （含`人工晶状体包装袋`等非成品）vs 商品名称 200 个 —— 降级到 ⑥⑦ 步时
  **必须在结论里声明“不是分类口径”**。

### Changed

- `SKILL.md` 规则 4 的「销售类型」「产品分类」两行重写为强制规定。
- `SKILL.md` Pitfalls 新增四条：换货排除、分类阶梯、跨级重名取并集、大小写不敏感。
- `SKILL.md` Verification 新增两项：`F_BGP_COMBO <> '2'` 是否存在、分类探测是否按序。
- 版本 1.10.0 → 1.11.0。

## [1.10.0] - 2026-12-06

> 全部结论来自 2026-12-06 在生产账套（`erp.ebmedical.com`）上的**只读实测**：
> `BillQuery` / `View` / `QueryBusinessInfo` 三种接口，覆盖 `SAL_SaleOrder`、
> `SAL_RETURNNOTICE`、`BGP_ReturnNotice`、`SAL_OUTSTOCK`、`PUR_PurchaseOrder`。

### Added

- **四级分类值字典（`this-deployment.md`，私有、不进分发包）。** 从 `BD_MATERIAL`
  分页拉全 125,501 行后去重，得到一级 4 个 / 二级 6 个 / 三级 32 个 / 四级 114 个
  取值（共 115 个四元组），按"三级 → 四级"分组列全。用途：用户报一个分类名时
  先查字典，命中即用，不必重新探测，也不会把它误判成物料名称。
  已交叉校验：字典 114 个四级值与 ERP 完全一致，**零遗漏、零错字**。
  同时记录两个实测异常：`AE2UL` 跨 `预装扩景深` / `焦深延长型` 两个三级；
  7 个四级值等于三级名（`动物晶体`、`医用冷敷贴`、`预装多焦TORIC` 等），
  说明该物料未录到末级。
- **`this-deployment.example.md` 新增分类值字典模板**，含取数方式（分页、单次约
  1 万行上限）与"值等于上级名"异常行的登记格式。
- **「一律中文」定为规则 0（最高优先级）。** 此前的技能没有任何语言约束，agent
  可能因为系统提示词/工具 schema 是英文而用英文思考与回复，导致用户在等待过程中
  看不到可理解的推理与调用意图。新规则要求：**思考过程、工具调用说明、中间结论、
  最终回答全用中文**；字段名/表单 ID/JSON 键保持原文不翻译；错误原文可原样引用
  但解读必须中文。完整反例/正例见 `interaction-rules.md` §零。
- **「调用前先说清楚」写入硬规则 2。** 原规则只要求“调用后留痜”，用户可以看完
  五个工具卡片后才发现方向错了。现将规则改为**先说明再调用**：每次调用前先用中文
  写清「为什么调 / 调哪个工具 / 传什么参数」，并显式禁止 `Used 2 tools` /
  `查询中…` 这类无信息量的过场写法。连续多步任务要逐步说明，不能只在开头说一次。
  `interaction-rules.md` 新增 §2.0；`SKILL.md` 的 Procedure 段落前加了
  「贯穿全程的两条」重申这一点。

- **`references/filter-string-forms.md`：`FilterString` 的字符串形式 vs JSON 数组形式。**
  同一批条件，写成**字符串**能成功，写成**数组**（`[{FieldName,Compare,Value,Left,Right,Logic}]`）
  会 500。实测能力边界：数组形式**不展开自定义引用属性**——`FMaterialId.FName`、
  `FMaterialId.FCategoryID`、`FMaterialId.F_BGP_TEXT_BCN*` 全部报
  `参数FilterString，第N行字段X不存在!`（MsgCode=11）；只有 `FMaterialId.FNumber`、
  `FSaleOrgId.FName` 等标准引用可用。新文件给出完整对照表、两种「不存在」的
  MsgCode 判据（9/6 = 名字错，11 = 形式问题）、选型决策树与「过滤是否真的生效」的
  四步反向验证法。
- **`filter-string-forms.md` §五：裸名 vs 前缀名（本轮第二个关键发现）。**
  四级分类字段写裸名（`F_BGP_TEXT_BCN*` 不带 `FMaterialId.`）**也能跑**，但能不能跑
  取决于 `FieldKeys` 里是否出现 `FMaterialId.*`——因为裸名不是「单据表上的列」，
  而是**隐式关联进来的 `BD_MATERIAL` 物理列**。实测：`FieldKeys` 带 `FMaterialId.*`
  时裸 `BCN2`/`BCN4` 可用，去掉后全部报「列名无效」；三级分类在两条路径下名字
  不同（裸名 `F_BGP_TEXT_BCN_S0H3` / 前缀 `F_BGP_TEXT_BCN3`）。已定论：
  **分类一律用 `FMaterialId.` 前缀**。
- **四级分类在单据明细上可直接取值 + 直接过滤（实测）。**
  `FMaterialId.F_BGP_TEXT_BCN` / `_BCN2` / `_BCN3` / `_BCN4` 在 `SAL_SaleOrder`、
  `SAL_RETURNNOTICE`、`BGP_ReturnNotice`、`SAL_OUTSTOCK`、`PUR_PurchaseOrder` 上
  **四个级别全部实测可用**（含过滤，非仅取值）。
- **退货单表单 ID 与字段全部实测回填。** `SAL_RETURNNOTICE`（退货通知单）、
  `BGP_ReturnNotice`（退货通知单新，「GSP退货通知单」），日期 `FDate`、数量 `FQty`、
  金额 `FAllAmount` / `FAllAmount_LC`、税额 `FEntryTaxAmount`、状态 `FDocumentStatus='C'`。
  原 §五「待实测后回填」的七项清单已全部关闭。

### Fixed

- **三级分类字段名写反了（影响 2 个文件、5 处）。** 原文称「三级分类的 FieldName 是
  `F_BGP_TEXT_BCN_S0H3`，写 `F_BGP_TEXT_BCN3` 会报字段不存在」——**完全相反**。
  实测：查询/过滤必须写 `F_BGP_TEXT_BCN3`；`F_BGP_TEXT_BCN_S0H3` 只是元数据的
  `FieldName`（库表物理列名），写进 `field_keys` / `filter_string` 会 500
  （`元数据中标识为F_BGP_TEXT_BCN_S0H3的字段不存在`）。已改为「查 `Key` 列，不是
  `FieldName` 列」的通用规则，并在 `sales-business-rules.md` §6.1.1 附实测对照。
- **「销售单据不能直接过滤四级分类、必须两阶段」已过期。**
  `sales-business-rules.md` §6.2 第四步与 `cross-form-material-lookup.md` 整篇原先
  都以「单据上没有分类字段」为前提。现改为：**优先直接过滤**，两阶段只在 ERP 端
  尚未关联该单据（症状：500「字段不存在」）时作兜底。
- **`cross-form-material-lookup.md` 的 `_S0H3` 用作查询键**（3 处：字段说明、
  `field_keys` 示例、`cat_map` 取值），全部改为 `F_BGP_TEXT_BCN3`。
- **退货单「符号规则」由推断改为实测。** 本部署退货数量/金额在 API 中是**正数**，
  净额必须主动相减；原文按「可能为负数红字」的两种形态并列，容易导致重复取负。
- **`SKILL.md` Pitfalls 补充硬结论**：`FilterString` 两种形式的能力差异、
  分类可直接过滤、**分类一律用 `FMaterialId.` 前缀且禁止裸名**、不再推荐
  `F_<PRE>_BaseProperty_xxx` 物理列。

### Changed

- **`SKILL.md` 四条硬规则 → 五条硬规则**（新增规则 0 一律中文）。
- **`interaction-rules.md` 三条硬规则 → 四条**（新增「一律中文」）。
- `SKILL.md` 的 `## Verification` 新增三项校验：全程中文、每次调用前都已说明、
  分类字段带 `FMaterialId.` 前缀。
- `sales-business-rules.md` §1.1 / §4.2 的退货单表单 ID 从「⚠️ 需验证」改为已实测值。
- `SKILL.md` 的 reference 路由表新增 `filter-string-forms.md`，
  `cross-form-material-lookup.md` 条目标注「仅作兜底」。
- 版本 1.8.0 → 1.10.0。

## [1.8.0] - 2026-12-05

### Added
- **`references/interaction-rules.md`：交互规范（澄清 / 留痕 / 文件交付）。**
之前 agent 遇到"这个客户查不到"会直接放弃或编一个名字；遇到文件导出会编造一个路径。
新文件规定：候选值只能来自真实查询（`ORG_Organizations` / `BD_Department` /
`BD_Customer` / `query_metadata` 的 `Extends`），空结果要说"没查到"而不是猜；每次
工具调用必须留痕五项（工具名、form_id、filter、返回行数、是否截断）；文件交付必须
给真实 `path` + `row_count` + 预览，禁止伪造链接。同时确立四条硬规则的优先级。
- **`references/sales-business-rules.md`：销售口径单一事实源。**
把散落在多个 workflow 里的销售统计口径收拢：默认只算已审核（`FDocumentStatus='C'`）、
字段映射（`FDate` / `FQty` / `FAllAmount_LC`）、**行级 vs 表头级判别法**（同一表头
多行取值相同即为表头级，需去重；不同则为行级，直接求和）、净销售三段公式与换货排除、
四级分类识别、退货单核验清单。
- **`SKILL.md` §四条硬规则**（不猜先问 / 调用留痕 / 文件真实可交付 / 销售固定口径），
置于文件最前，明确优先于其余内容。
- **销售类型字段 `F_BGP_COMBO` 已确认。** 记入 `verified-fields.md` 默认网格第 13 列
与 `sales-business-rules.md` §3.1，并附三向辨析表（`F_BGP_COMBO` 销售类型 vs
`FBillTypeID` 单据类型 vs `F_KDF_XSFS` 销售方式），避免把三者混用。
- **物料四级分类字段名确认（含最大的坑）。** 一级 `F_BGP_TEXT_BCN`、二级
`F_BGP_TEXT_BCN2`、**三级 `F_BGP_TEXT_BCN_S0H3`**、四级 `F_BGP_TEXT_BCN4`（均在
`BD_MATERIAL`）。三级是 `_S0H3` 而不是 `_BCN3`——只有它的 Key 才叫
`F_BGP_Text_bcn3`，按 Key 写会报字段不存在。
- **`org-structure.md` §五 持股性质与业务板块**，并补充母公司/板块归口信息。

- **`references/write-operations.md`：7 个写工具的完整使用指南**（本轮最大缺口）。
  此前 `save_bill` / `submit_bill` / `audit_bill` / `unaudit_bill` / `delete_bill` /
  `execute_operation` / `push_bill` 在全技能里合计只出现 1–4 次，只有一行
  `save_bill(form_id, model_data)` 示例，agent 实际上无法可靠执行写操作。新文件覆盖：
  动手前的三项前置检查（只读模式 / 写角色 / 单据状态）、入参总表（`numbers` 与 `ids`
  二选一、均为逗号分隔字符串）、`save_bill` 的 payload 构造流程（`query_metadata` →
  `view_bill` 取模板 → 写 → 回查）、批量动作的非原子性、`execute_operation` 的
  `op_number` 不可猜、`push_bill` 的规则与 `custom_params`、以及"写入成功必须回查"。
- **`SKILL.md` §返回值契约 + §错误形状速查**（`Quick Reference` 开头）。文档此前从未
  说明 15 个工具的返回值分几种形状，而这是最容易写错代码的地方。已按源码逐一核实并
  列表：5 个查询工具 + `count_bill` 返回信封（其中 `query_bill` 的 `rows` 是**二维
  数组**、只有值没有键），其余 9 个返回**金蝶原始响应**（无 `rows` 键）；`truncated`
  与 `exhausted` 分属不同工具；`query_bill_range` 内联模式另有 `truncated_chunks`。
  错误形状一节列出 `authentication_failed` / `insufficient_role` /
  `kd_username_missing` / 只读模式 / 参数校验五类自造信封。

### Changed
- 同步 MCP Server 1.4.2 的文件导出安全边界（来自上游 #17）：`output_path` 只传
  文件名，导出到 `KD_EXPORT_DIR` 或独立系统临时目录，不覆盖已有文件，使用返回的
  绝对 `path` 读取结果；并补充 MCP 1.x 升级说明。

- `SKILL.md` Procedure 第 7 步与 `常用操作速查` 的写操作小节改为指向
  `references/write-operations.md`，不再保留三行骨架示例。

### Fixed
- **`FAllAmount` 去重建议是严重错误（影响 5 个文件）。** 原文在
  `verified-fields.md`、`sales-analysis-workflow.md`、`daily-report-workflow.md`、
  `periodic-report-workflow.md`、`org-structure.md` 五处建议对 `FAllAmount` 去重后
  求和。但 `FAllAmount` 是**表体行级金额**，去重会把同金额的多行合并，静默低估
  200–300%，且不报任何错。现统一改为"行级金额直接求和，只有表头级字段才去重"，并
  补上两行取值对比的判别方法；`org-structure.md` 里那段可执行代码也已修正。
- **`verified-fields.md` 韩文字符污染**：`행级` → `行级`。
- **删除空的 `.markdownlint-cli2.jsonc`**（0 字节，导致 lint 完全失效）。

- **`max_rows` 语义纠正（重要）。** 原文称"超过 50 万行要按月分片"，暗示
  `max_rows` 是**总量**上限。源码与实测均表明它是**按调用/按分片**生效：
  `query_bill_range(output_path=...)` 把 `max_rows` 传给**每个日期分片**的内层流式写入，
  多个分片累加后文件总行数可以远超该值。已改写 `SKILL.md` 两处，并补上真正的风险：
  单个分片（一个月）行数逼近 500K 时会被静默截断，此时应收窄到 `chunk="week"`。
  （实测：两片各 `max_rows=5`，累计写入 10 行。）
- **`query_bill_range` 内联模式的截断信号写准**：`exhausted` 的定义是
  `truncated_chunks == 0`，出现 `truncated_chunks > 0` 时数据不完整。
- **`view_bill` / `query_metadata` 的返回形状不再硬断言。** 原稿一度写成固定的
  `Result.NeedReturnData[0]`，但两个仓库内无任何实测证据，已降级为"结构与接口/部署
  相关，先真实调用一次再取键"，只保留可确证的 `Result.ResponseStatus.IsSuccess` 与
  `Errors[]`。
- **`execute_operation` 的 `op_number` 表述收紧**：`Forbid` / `Enable` 仅见于工具
  docstring 的"常用值"，并非实测结论，改为"应来自该表单真实存在的业务操作标识"。
- **`view_bill` 的参数名**：明确是 `bill_id`，不是 `id`（原文一处写成"`id` 参数"）。
- **`query_bill_to_file` 没有 `order_string` 参数**（源码硬编码 `OrderString: ""`），
  需要排序时应在本地排序或改用 `query_bill_json`。已补入 Pitfalls。

## [1.7.0] - 2026-12-04

> 本版本起改为在 fork `libaoliang34/kingdee-k3cloud-skill` 上维护，上游无对应 tag，
> 故不设 compare 链接（会 404）。变更全文见本节。

### Security
- **删除「直连 ERP API 绕过 MCP 角色层」的建议**（`SKILL.md` §Prerequisites）。原
  文教模型在 `insufficient_role` 时直接用 `KD_APP_ID` / `KD_APP_SEC` 调
  `{server_url}/kingdee/BDP.WebApi.ServicesStub/{Service}.ashx`。三点都不成立：
  一是它绕过管理员刻意配置的 Keycloak 读写分离门禁；二是端点写错了——服务端经
  `k3cloud_webapi_sdk` 调的是
  `.../Kingdee.BOS.WebApi.ServicesStub.DynamicFormService.<Method>`（`BillQuery` /
  `ExecuteBillQuery` 等），不存在 `.ashx` 后缀的入口；三是签名、`data` 包裹层与
  token 身份都不在原文档描述里，照抄只会反复失败。现改为"不得绕过，找管理员补角色"。
- **修复发布包泄漏私有文件。** `release.yml` / `Makefile` 原先都是
  `cd kingdee-k3cloud && zip -r ../kingdee-k3cloud.skill .`，而 `.gitignore` 对 zip
  无效，导致 `references/this-deployment.md`（真实法人主体、私有导出目录、实测单号）
  会被打进公开 Release。新增 `scripts/package_skill.sh` 作为唯一打包入口，内置排除
  清单并在打包后反向校验，命中私有文件即删包失败。
- **移除两个本部署私有数据文件。** `kingdee-k3cloud/bill_numbers.json`（单据内码）与
  `kingdee-k3cloud/gl6602_mappings.json`（凭证分录 + 部门/费用项目名称）已从版本库
  移除并加入 `.gitignore`；二者此前无任何文件引用。仓库根目录仍保留本地副本，但
  `scripts/package_skill.sh` 会把它们排除在 `.skill` 之外。

### Fixed
- **`output_path` 契约按服务端 1.7.0 重写。** 原文多处仍描述旧行为：说相对路径可用、
  说未配置 `KD_EXPORT_DIR` 时"禁用落盘"、示例里传 `<KD_EXPORT_DIR>/xxx.ndjson`。实际
  自 1.7.0 起只接受**纯文件名**（含 `/` 一并拒绝为 `导出参数非法`），落点由
  `KD_EXPORT_DIR` 或实例私有临时目录决定，且**永不因未配置而禁用**。已统一
  `SKILL.md`、`export-and-pivot-workflow.md`、`sales-analysis-workflow.md`、
  `this-deployment.example.md` 四处。
- **消除跨文件自相矛盾：**
  - `FCustomerID`：原文在 `SKILL.md` 全局断言"不存在"，而 `verified-fields.md` /
    `order-tracking-workflow.md` 说 `SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` 正是用它。
    现按表单分别说明，并要求跨表单时用 `query_metadata` 确认。
  - `FAVBQty`：`SKILL.md` 称"可用量是 `FAVBQty`"，`verified-fields.md` 实测其为 0。
    现统一为"可用量属未验证字段，需对照 UI 确认"。
  - `GL_VOUCHER` 凭证编号：`gl-voucher-guide.md` 表头说用 `FBillNo`、示例用 `FNumber`、
    禁用表又说 `FBillNo` 不存在。现改为"两种部署各用一种，先 `query_metadata` 定"。
  - 其他入库/出库表单 ID：速查表原写 `STK_InStock` / `STK_OutStock`，与 `SKILL.md`
    正文"未验证"矛盾，且 `STK_OutStock` 已知会报业务对象不存在。现统一标为未验证。
  - 全年查询：`SKILL.md` 鼓励单次跨季度、`sales-analysis-workflow.md` 称必然 300s
    超时。现统一为"≤9 个月可单次；跨年必须按月分批"。
  - 低库存口径：`daily-report-workflow.md` 的 `FBaseQty < 50` 会把负库存算成低库存，
    现补上 `FBaseQty > 0` 下界，与 `inventory-analysis-workflow.md` 一致。
  - 应收单 ID：`AR_Receivable` 改为 `AR_receivable`，并注明大小写随部署而异。
- **`is_exact` 语义纠正。** 原文称 `is_exact:false` = "≥5000 行"；实际是
  `TopRowCount=5000` 探测 `FID` 得到的基础行数，**不含表体展开**，因此真实拉取行数
  可能高数倍。已在 `SKILL.md` 与 Procedure 第 3 步改准。
- **`PUR_ReceiveBill` 失败原因纠正**：由"返回空"改为"不是有效业务对象或返回空"。

### Changed
- **`SKILL.md` 去重（513 → ~470 行）。** 删除四段与前半部分重复的内容：
  `References 指引`、`表单ID速查表`、`字段命名规则`、`关键避坑提醒`（后者的有效条目
  已并入 `## Pitfalls`）。同时修掉了该表的 `- **x** | y` 断裂行、残留的孤立 `|` 与
  多余的代码围栏。
- **连接层/客户端故障移出主文件。** "工具名不存在"、"Server returned an error
  response"、401、缺环境变量等排查步骤移入 `references/common-errors.md` 新增的
  「错误9: 客户端 / 连接层故障」，`SKILL.md` 只保留分类指引。
- **部署私有内容下沉。** `SKILL.md` Pitfalls 中 `F_JR_*`、`F_BGP_*`、色号/缸号、
  具体部门名等单部署事实改为通用表述；`fnum-segment-mapping.md`、
  `cross-form-material-lookup.md`、`verified-fields.md` §六 顶部加了"仅本部署/需重验"
  的范围声明。
- **三个孤儿 reference 接入索引。** `gl-voucher-guide.md`、
  `cross-form-material-lookup.md`、`fnum-segment-mapping.md` 此前从 `SKILL.md` 完全
  不可达（引用计数 0），现已加入 `## How to Run` 的加载表，并同步到 `README.md` /
  `README.en.md` 的目录树。
- `README.md` 的 "SKILL.md（140 行）" 更正为约 470 行。

### Added
- `scripts/package_skill.sh`：打包 `.skill` 的唯一入口（含私有文件反向校验）。
- `.markdownlint-cli2.jsonc`：让 `make lint` / CI 与本地行为一致，并排除不提交的
  部署私有笔记。

### Removed
- `kingdee-k3cloud/bill_numbers.json`、`kingdee-k3cloud/gl6602_mappings.json`
  （本部署私有数据，见 Security）。

## [1.6.0] - 2026-11-17

> 未单独打 tag / 发布，内容随 `v1.7.0` 一并发布（下方 `[1.6.0]` 不设 compare 链接，
> 因为没有对应 tag，GitHub 会 404）。

### Added
- `references/org-structure.md`：**爱博诺德集团组织架构对照表**（254 个组织编码），把用户
  口中的**公司简称**（"天眼医药"、"爱博烟台"、"德益达美"）映射到金蝶里实际存储的
  **组织全称**。
  简称直接用于 `FSaleOrgId.FName` 过滤会**返回 0 行且不报错**，与"这个月真没数据"无法区分。
  文件还记录了编码层级规则（点号分隔、去尾段即父级）、三个非实体编码（`19.01` / `99` / `100`）、
  以及四处易错的主体变更：`10.10`→`10.17` 天眼医药主体承接、慕斯寇/慕斯蔻两种写法是**不同公司**、
  "（旧）"后缀为历史主体、已注销主体。
- `SKILL.md`：`When to Use` / 引用表 / `Pitfalls` 三处加入简称解析入口。

## [1.5.0] - 2026-09-02

### Changed
- **重写「错误3: 会话信息已丢失」整节**（`references/common-errors.md`）。经三轮实证测试
  （约 240 次只读请求，见 mcp 仓库 `docs/session-auth-experiments.md`）确认，该错误**不是
  会话过期，而是认证失败**（`MsgCode=1`）。原有指引与实测结论直接冲突，且其中一条有害：
  - 删除「自动重试：MCP 服务器应实现自动重连」——重试不可能修复凭据错误；
  - 删除「联系管理员**重启 MCP 服务**」——在改正配置**之前**重启会把偶发问题变成持续问题
    （凭据错误本可被一个仍有效的 SID 掩盖，新进程没有 SID 就必须走凭据校验）；
  - 改为四项凭据核对清单（`KD_USERNAME` / `KD_APP_ID` / `KD_APP_SEC` / `KD_LCID`），
    并区分「改金蝶端无需重启」与「改 .env 必须重启」两条生效路径；
  - 补充说明 `KD_ACCT_ID` 错误表现为 HTTP 非 200、`KD_ORG_NUM` 错误不产生该错误。
- 决策树第 4 条「会话是否过期？→ 重试操作」前提错误，已改为指向错误3 并明确不要重试、
  不要建议重启。
- 记录 MCP Server ≥ 1.4.0 会把该错误包成带诊断的 envelope
  （`{error, message, hint, original}`）。

## [1.4.0] - 2026-08-01

### Added
- `references/common-errors.md`: new "错误7: 权限不足 / 结果异常为空" entry documenting silent data-rule filtering (query succeeds but rows are filtered by the integration user's K3Cloud data permissions, with no error). Instructs the LLM not to assert "no data" on empty results without first checking for permission filtering.
- Troubleshooting checklist: new item for comparing row counts against the K3Cloud web UI when results seem permission-filtered.

## [1.3.1] - 2026-04-22

### Added
- `kingdee-k3cloud/LICENSE`: MIT-0 license file for ClawHub distribution bundle (ClawHub requires MIT-0 for all published skills)
- Dual-licensing note in README.md and README.en.md (Apache-2.0 source / MIT-0 ClawHub bundle)

## [1.3.0] - 2026-04-13

### Changed
- Decision tree updated to cover the four new MCP tools added in `kingdee-k3cloud-mcp` v1.3.0: `count_bill`, `query_bill_all`, `query_bill_to_file`, `query_bill_range`
- Pagination guidance updated to reflect automatic pagination strategies

## [1.2.0] - 2026-04-13

### Added
- Large-batch query decision tree: guidance on choosing between `query_bill_all`, `query_bill_to_file`, and `query_bill_range` based on data volume

## [1.1.1] - 2026-04-12

### Changed
- CI: upgraded `actions/checkout` to v5, opted in to Node.js 24

## [1.1.0] - 2026-04-11

### Changed
- Generalized business-specific data for open-source release
- Added scope annotations to `verified-fields.md` to prevent cross-form misreads
- Added `gl-voucher-guide.md` for `GL_VOUCHER` (accounting voucher) field reference
- Excluded `.claude/` directory from version control

## [1.0.0] - 2026-03-20

### Added
- Initial release: consolidated Kingdee K3Cloud ERP skill package
- `SKILL.md`: core principles, common form IDs, field rules, query decision tree
- `references/verified-fields.md`: verified fields for sales, purchase, inventory, materials, customers
- `references/daily-report-workflow.md`: 5-step optimal daily report query path
- `references/customer-query-guide.md`: customer query templates and ID mapping
- `references/common-errors.md`: common errors and solutions
- `references/sales-analysis-workflow.md`, `inventory-analysis-workflow.md`, `order-tracking-workflow.md`
- `references/periodic-report-workflow.md`, `customization-guide.md`
- GitHub Actions release workflow: packages `.skill` file on tag push

[1.27.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.26.1...v1.27.0
[1.26.1]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.26.0...v1.26.1
[1.26.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.25.0...v1.26.0
[1.25.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.24.0...v1.25.0
[1.24.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.23.0...v1.24.0
[1.23.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.22.0...v1.23.0
[1.22.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.21.0...v1.22.0
[1.21.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.20.0...v1.21.0
[1.20.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.19.0...v1.20.0
[1.16.0]: https://github.com/libaoliang34/kingdee-k3cloud-skill/compare/v1.15.0...v1.16.0
[1.8.0]: https://github.com/libaoliang34/kingdee-k3cloud-skill/releases
[1.5.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/releases/tag/v1.0.0
