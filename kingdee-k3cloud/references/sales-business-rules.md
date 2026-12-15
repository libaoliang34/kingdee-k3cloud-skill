# 销售业务口径（状态 / 字段 / 净销售 / 分类）

本文件是**销售类问题唯一的口径来源**：单据状态默认值、销售订单的字段映射、净销售
的计算公式、产品分类的层级识别。

> ⚠️ **可信度分级。** 本文每个字段名都标了来源：
>
> | 标记 | 含义 |
> |---|---|
> | ✅ 已实测 | 在本仓库 `verified-fields.md` 有实测记录，可直接用 |
> | ⚠️ 需验证 | 业务语义明确但**本部署的字段名/表单 ID 尚未实测**，用前必须 `query_metadata` 确认 |
>
> **标 ⚠️ 的绝不允许直接写进 `filter_string` 或 `field_keys`。** 先用一次
> `query_metadata(form_id)` 核对，把结果记到 `deployment-notes.md` 后再用。

---

## 一、单据状态的默认规则

### 1.1 默认 = 已审核

对下列单据，用户**没有明确指定状态**时，默认只查 **已审核**：

| 单据 | 默认状态过滤 |
|---|---|
| 销售订单 `SAL_SaleOrder` | `FDocumentStatus = 'C'` ✅ 已实测 |
| 退货通知单 | `FDocumentStatus = 'C'`（表单 ID `SAL_RETURNNOTICE`，见 §五） |
| 退货通知单新 | `FDocumentStatus = 'C'`（表单 ID `BGP_ReturnNotice`，见 §五） |

`FDocumentStatus` 的编码（✅ 已实测）：`Z` 暂存 / `A` 创建 / `B` 审核中 /
`C` 已审核 / `D` 随表单而异（`SAL_SaleOrder` 是"重新审核"，应收单是"作废"）。

### 1.2 默认不等于唯一

- 用户明确要"未审核 / 暂存 / 已关闭"时，按用户说的来，不要强行加 `'C'`。
- 如果该表单的状态字段**不叫** `FDocumentStatus`，以 `query_metadata` 返回的为准，
  **不要替换成别的字段**（换字段等于换口径，结果不可解释）。
- 状态的枚举值必须取 `query_metadata` 的 `Extends`，不要用猜的中文。

### 1.3 一定要在结论里写明状态口径

> 「统计口径：`FDocumentStatus = 'C'`（已审核），未包含暂存与审核中单据。」

这一句不能省——否则用户无法判断你的数字和他在 UI 上看到的是否同一口径。

---

## 二、销售订单的字段映射

| 业务用途 | 必须使用的字段 | 状态 |
|---|---|---|
| 日期过滤 | `FDate`（销售日期） | ✅ 已实测 |
| 销售数量 | `FQty`（表体数量） | ✅ 已实测 |
| 销售金额 | `FAllAmount_LC`（价税合计·本位币） | ✅ 已实测（`IsViewVisible=false` 但可查） |
| 默认状态 | `FDocumentStatus = 'C'` | ✅ 已实测 |

### 2.1 日期必须用 `FDate`

`FDate` 是**销售日期**（业务日期，手填）。**不得**用下列字段替代：

- `FCreateDate` —— 创建时间（系统写入数据库的时刻）
- `FApproveDate` —— 审核日期
- `FDeliveryDate` —— 交货日期

三者与"销售日期"语义不同、数值不同，混用会让区间边界上的单据多算或漏算。
半开区间写法：`FDate >= 'YYYY-MM-01' AND FDate < 'YYYY+1-01'`（大写 `AND`）。

### 2.2 金额必须用 `FAllAmount_LC`，不能换

| 字段 | 含义 | 能不能用于"销售金额"统计 |
|---|---|---|
| `FAllAmount_LC` | 价税合计（本位币） | ✅ **唯一正确选择** |
| `FAllAmount` | 价税合计（原币/行级） | ❌ 非本位币，多币种时不可直接相加 |
| `FAmount` / `FAmount_LC` | 金额（未税） | ❌ 不含税，口径不同 |
| `FTaxAmount` / `FTaxAmount_LC` | 税额 | ❌ 只是税 |

**为什么强调本位币**：订单一多币种时，原币金额相加没有意义。`_LC` 后缀是
Local Currency，金蝶已按汇率折算成本位币。

### 2.3 数量用 `FQty`

- `FQty` 是**表体行数量**（销售单位）。
- 不要用 `FBaseQty`（基本单位，受换算率影响）替代销售数量。
- 不要用 `FAllQty`——该字段在 `SAL_SaleOrder` 不存在。

### 2.4 行级 vs 表头级：最容易出错的一处

`SAL_SaleOrder` 的查询返回的是**行级展开**数据：一张订单有 N 行商品就返回 N 行。

| 场景 | 正确做法 |
|---|---|
| 统计**数量** | 直接对 `FQty` 求和（每行是独立明细） |
| 统计**金额** | 对 `FAllAmount_LC` 求和（它本身就是行级金额，直接加） |
| 统计**订单数** | 必须按 `FBillNo` 去重（`len(set(FBillNo))`） |

> ⚠️ 早期文档里有一句「金额必须按 FBillNo 去重后求和」——那针对的是**表头级**金额字段
> （`FAmount`、`FTaxAmount` 这类在每行重复出现的表头值）。`FAllAmount_LC` 是**行级**
> 字段，**不要去重**，否则会漏掉多行订单的其余行。
> 判断方法：`query_bill_json` 返回两行同一 `FBillNo`、两个不同的 `FQty` 和两个不同的
> `FAllAmount_LC` → 就是行级，直接加。
> 若两个 `FAllAmount_LC` 完全相同（且等于订单总额）→ 是表头级，必须去重。

---

## 三、销售类型：**统计数量/金额时必须排除换货订单**

### 3.1 铁律

**只要在统计「销售数量」或「销售金额」，就必须加 `F_BGP_COMBO <> '2'`。**

> 🔴 **适用范围：这条排除只用于销售类单据（`SAL_SaleOrder` 等）。两类退货通知单不要加
> `F_BGP_COMBO` 条件**——换货（`2`）/备货（`4`）退货行是真实的退货入库，ERP 界面的
> 退货合计包含它们；退货侧过滤会少行少件，用户会报「退货通知单的数对不上」
>（实测：131 行 / 259 片被误报成 120 行 / 241 片）。净销量公式里退货项 = 全量退货。

原因是换货订单的金额几乎恒为 0，但**数量照常计入**。不过滤会导致：

- **销售数量偏高** —— 换货把旧货退回、新货换出，两次数量都被算成"新销售"；
- 销售金额基本不受影响（金额本就近 0），所以错误很隐蔽；
- 用户拿到的"销量"与 ERP 界面对不上。

> **本部署实测（2026-11，已审核）：**
>
> | 销售类型 | 行数 | 金额=0 的行 | 数量合计 | 金额合计 |
> |---|---:|---:|---:|---:|
> | `1` 普通订单 | 61,703 | 4,966 | 3,777,781 | 79,374,774.29 |
> | `2` 换货订单 | 5,079 | **5,031** | **9,374** | **19,542.50** |
> | `4` 备货订单 | 235 | 235 | 548 | 0.00 |
>
> 63 行非 0 的换货订单说明"金额恒为 0"是**近似**而非绝对——所以按**类型**排除，
> 不要按 `FAllAmount_LC = 0` 排除（那会把 4,966 行正常订单也一并剔除）。

### 3.2 销售类型字段：`F_BGP_COMBO`

本部署的「销售类型」是**自定义下拉字段**，位于销售订单**表头**：

| 中文名 | 查询用 | Key | 所在表 |
|---|---|---|---|
| 销售类型 | `F_BGP_COMBO`（全大写） | `F_BGP_Combo` | `SAL_SaleOrder` 表头 |

**本部署实测枚举值（`query_metadata` 的 `Extends`）：**

| 值 | 含义 |
|---|---|
| `1` | 普通订单 |
| **`2`** | **换货订单** ← 统计数量/金额时排除 |
| `3` | 退货 |
| `4` | 备货订单 |

> ⚠️ **备货订单（`4`）的金额 100% 为 0**（2026-11 实测 235/235 行）。
> 用户问"销售额"时通常也不该算备货单，但**默认不排除**——先按用户问的口径走，
> 如果数字与 ERP 界面不符，再提示可能是备货单。

### 3.3 标准过滤串

```text
FDocumentStatus = 'C'
AND FDate >= '<起>' AND FDate < '<止>'
AND F_BGP_COMBO <> '2'
```

单据侧（明细字段）再加分类条件时：

```text
AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1-UV'
```

> 用 `<>` 而不是 `not in (...)`：只需排除换货，`3`（退货）与 `4`（备货）按用户
> 口径决定。**不要**顺手把 `3` 也排除——退货单在销售订单里出现时通常已是红字冲销，
> 是否计入取决于用户问的是"销售额"还是"净销售额"（见 §四）。

### 3.4 三个容易混淆的字段

| 字段 | 中文含义 | 用途 |
|---|---|---|
| `F_BGP_COMBO` | **销售类型** | 统计数量/金额时排除换货（`<> '2'`） |
| `FBillTypeID.FName` / `.FNumber` | **单据类型** | 区分标准单/其他单据类型 |
| `F_KDF_XSFS.FDataValue` | **销售方式**（辅助资料） | 零售/批发等销售渠道 |

用户说"销售类型"对应**第一个**，不是单据类型也不是销售方式。

### 3.5 换部署 / 字段不存在时的处理

`F_BGP_COMBO` 是客户自定义字段，别的部署可能没有。两条退路：

1. **换部署时**：`query_metadata("SAL_SaleOrder")` 找名称含「销售类型」的字段，
   读它的 `Extends` 拿换货对应的值（**不要猜值**，猜错会静默过滤掉正常订单）。
2. **字段不存在**：退回用 `FBillTypeID` 识别单据类型：

   ```
   query_bill_json(form_id="BOS_BillType", field_keys="FNumber,FName",
                   filter_string="FName like '%换货%'", top_count=20)
   ```

   然后用 `FBillTypeID.FNumber <> '<换货单类型编码>'` 排除。

---

## 四、净销售额 / 净销售数量的计算

### 4.1 什么时候用这套公式

用户说：净销售额、净销售数量、实际销售额、实际销售数量、扣除退货后的销售、
"这个月到底卖了多少"（隐含扣退货）—— 用本公式。

用户只说：销售额、销售金额、卖了多少、订单量 —— **不要**扣退货。

两者的区别必须在回复里讲清楚（见 §4.5）。

### 4.2 三个数据源

| 步骤 | 单据 | 取什么 | 状态 |
|---|---|---|---|
| 1 | 销售订单 `SAL_SaleOrder` | `FQty`、`FAllAmount_LC`、`FDate`、`F_BGP_COMBO` | ✅ 已实测 |
| 2 | 退货通知单 `SAL_RETURNNOTICE` | `FQty`、`FAllAmount_LC`、`FDate`、`FDocumentStatus` | ✅ 已实测 |
| 3 | 退货通知单新 `BGP_ReturnNotice` | 同左 | ✅ 已实测 |

### 4.3 第一步：销售订单（必须排除换货）

```
form_id = "SAL_SaleOrder"
field_keys = "FBillNo,FDate,FQty,FAllAmount_LC,F_BGP_COMBO,FMaterialId.FNumber,FMaterialId.FName"
filter_string = "FDate >= '<起>' AND FDate < '<止>' AND FDocumentStatus = 'C'
                 AND F_BGP_COMBO <> '2'"
```

**为什么排除换货（与旧文档相反，以本节为准）**：换货订单的**金额**几乎恒为 0，
但**数量照常计入**。不排除会导致**销售数量虚高**（本部署 2026-11 实测：换货订单
贡献了 9,374 件数量），而金额几乎不受影响，所以错误很隐蔽。详见 §三。

### 4.4 第二步 / 第三步：两类退货通知单

本部署的两张退货单 ID 与字段**均已实测**（2026-12-06），可直接使用：

```
退货通知单：   form_id = "SAL_RETURNNOTICE"
退货通知单新： form_id = "BGP_ReturnNotice"     # 名称「GSP退货通知单」
```

两单的取数模板相同（与销售订单几乎一致）：

```
field_keys   = "FBillNo,FDate,FQty,FAllAmount,FAllAmount_LC,FMaterialId.FNumber,FMaterialId.FName"
filter_string = "FDate >= '<起>' AND FDate < '<止>' AND FDocumentStatus = 'C'"
```

换部署时的确认流程（不要跳过）：

```
1. 确定表单 ID
   - 候选：SAL_RETURNNOTICE（标准）、BGP_ReturnNotice（自定义 GSP 退货通知）
   - 用 query_metadata 逐个试；报"业务对象不存在"就排除

2. 确认数量字段与金额字段
   query_metadata("<退货单表单ID>")
   在返回的字段里找：
   - 数量：名称含"数量"，且实体是表体（Entry）
   - 金额：名称含"价税合计"且带本位币；没有 _LC 时确认币种口径

3. 确认状态字段与枚举
   找 FDocumentStatus 的 Extends，确认"已审核"对应哪个值

4. 确认退货的符号规则（关键！见 §五）

5. 把确认结果写进 references/deployment-notes.md，之后复用
```

**如果上述任一步无法确认，必须停下来问用户**，说明"退货单据的表单/字段未确认，
无法给出净销售额"。**不要**用销售订单的字段名套到退货单上。

### 4.5 计算公式

```
净销售数量 = Σ销售订单.FQty − Σ退货通知单.数量 − Σ退货通知单新.数量
净销售额   = Σ销售订单.FAllAmount_LC − Σ退货通知单.金额 − Σ退货通知单新.金额
```

规则：

- 退货**只能做减法**，永远不要把退货金额/数量当成正向销售相加。
- 三个数据源的**时间范围必须一致**，且都用各自的"业务日期"字段（不要一个用创建日期）。
- 三个数据源的状态口径必须一致（都用已审核）。
- 三个数据源都必须**分页拉完 / `exhausted: true`**（见 `interaction-rules.md` §2.1 完整性口径）。

### 4.6 符号规则：本部署实测为**正数存储**

退货单据的金额符号**因部署而异**（红字部署为负数）。本部署实测：

```
SAL_RETURNNOTICE / BGP_ReturnNotice，FDocumentStatus='C'：
  FQty          = 1.0000000000      （正数）
  FAllAmount    = 242.5000000000    （正数）
  FAllAmount_LC = 242.5000000000    （正数）
```

| 存储形态 | 正确算法 |
|---|---|
| **正数（本部署）** | `净额 = 销售 − 退货` |
| 负数（红字部署） | `净额 = 销售 + 退货合计`（退货合计本身为负） |

> ⚠️ **真正的坑是"再取一次负"**。若退货是 `-5000`，而你又写
> `销售 - abs(退货)` 或先 `× -1` 再减，就会变成额外变换。

**换部署时的做法**：

1. 先 `query_bill_json` 取 1–3 条退货单据，**看实际符号**；
2. 负数 → 相加；正数 → 相减；
3. **在结论里写明**符号规则（如"退货金额为正数存储，净额 = 销售 − 退货"）。

### 4.7 展示计算过程

净销售场景**必须**给出分步表，不能只给最终数字：

```markdown
| 统计项目 | 数量 | 金额（本位币） |
|---|---:|---:|
| 销售订单（已审核，已排除换货） | 1,000 | 500,000.00 |
| 退货通知单（已审核） | 10 | 5,000.00 |
| 退货通知单新（已审核） | 5 | 2,000.00 |
| **净销售** | **985** | **493,000.00** |
```

并附口径说明：

- 各单据的查询范围（日期起止 + 状态过滤 + 是否排除换货）
- 使用的日期字段（三张单据都用 `FDate`）
- 使用的统计字段（`FQty` / `FAllAmount_LC`）
- 退货单据的实际表单 ID（`SAL_RETURNNOTICE` / `BGP_ReturnNotice`）与字段名
- 退货符号规则（本部署为正数，见 §4.6）

### 4.8 用户报「数对不上」——差异探测流程

**先做差异探测，不要先换字段、换日期、换表单。** 用户指某张单据数字与界面不符时：

1. 用同一基准 `filter_string`，对**自己额外添加的每个条件**做带/不带配对 `count_bill`
   （头号嫌疑是习惯性加的 `F_BGP_COMBO <> '2'`），定位差值来源；
2. 对疑似判别字段按取值逐个 `count_bill`（`='2'` / `='3'` / `='4'` / `=''`），拿到
   行数与数量/金额分布，直接在报告里列给用户；
3. 按 ERP 界面全量口径重新导出（`output_path` 不覆盖已有文件，换 `*_v2` 新文件名），
   核对 `row_count` 与 `count_bill` 精确值一致；
4. 最终报告给出差异分解（如「差 11 行 = 换货退货行，18 片、金额 0」），并声明采用的口径，
   让用户能一步指出剩余出入。

---

## 五、退货单据（表单 ID 与字段已实测）

| 项 | 退货通知单 | 退货通知单新 | 状态 |
|---|---|---|---|
| 表单 ID | `SAL_RETURNNOTICE` | `BGP_ReturnNotice`（名称「GSP退货通知单」） | ✅ 已实测 |
| 日期字段 | `FDate` | `FDate` | ✅ |
| 状态字段 | `FDocumentStatus`（`C`=已审核） | 同左 | ✅ |
| 数量字段 | `FQty` | `FQty` | ✅ |
| 金额字段 | `FAllAmount` / `FAllAmount_LC` | 同左 | ✅ |
| 税额字段 | `FEntryTaxAmount` | 同左 | ✅ |
| 物料字段 | `FMaterialId.FNumber` | 同左 | ✅ |
| 四级分类 | `FMaterialId.F_BGP_TEXT_BCN`~`BCN4` | 同左 | ✅ |
| 金额符号 | **正数**（不用靠符号区分） | **正数** | ✅ 实测 1–3 条转正 |

> ⚠️ **净销售的符号规则**：这两张单据的数量/金额在 API 里都是**正数**，
> 所以净额必须由查询方**主动相减**，不要指望字段自带负号：
>
> `净销售额 = Σ销售订单.FAllAmount_LC − Σ退货通知单.FAllAmount_LC − Σ退货通知单新.FAllAmount_LC`

**两条易错点（均实测）：**

1. **`BGP_ReturnNotice` 的明细实体不叫 `FEntity`。** `View` 返回里实体 key 是
   `SAL_RETURNNOTICEENTRY`（复用了标准退货通知单的实体名）。取明细时按 `View`
   实际返回的 key 走，不要硬写 `FEntity`。
2. **一级分类在「退货通知单」上目前可能为空**（ERP 端尚未关联完整）。空字符串是
   **数据缺失**，不是字段名错；字段名错的唯一判据是 500「不存在」。

### 5.1 净销售口径的固定回答格式

```
用户：统计 2026 年 11 月净销售额

Agent：
- 销售订单（已审核）：FAllAmount_LC 合计 = X
- 退货通知单 SAL_RETURNNOTICE（已审核，FDate 在区间内）= Y
- 退货通知单新 BGP_ReturnNotice（已审核，FDate 在区间内）= Z
- 净销售额 = X − Y − Z = …

口径说明：三张单据均只取 FDocumentStatus='C'（已审核）；退货单据金额在 API 中为正数，
本结果已主动相减。
```

**不允许**：直接给出一个"净销售额"数字而不说明退货来源与符号处理。

---

## 六、产品分类：先定层级，再过滤

### 6.1 问题本质

用户说"A1-UV 分类"时，"分类"可能指**多个不同维度**：

| 可能含义 | 对应的东西 | 过滤方式 |
|---|---|---|
| 存货类别 | `FMaterialId.FCategoryID` | ⚠️ 可查，但见 §6.1.2（字符串形式才能过滤） |
| 业务分类（大类） | 自定义字段，如 `F_BGP_BigClass.FName` | ⚠️ 仅本部署 |
| **四级分类体系** | `FMaterialId.F_BGP_TEXT_BCN` / `_BCN2` / `_BCN3` / `_BCN4`（**在单据明细上可直接用**） | ✅ 已实测，见 §6.1.1 |
| 物料名称/规格里含这个字符串 | `FMaterialId.FName like '%A1-UV%'` | 名称匹配，不是分类 |

> 🔴 **先查 `deployment-notes.md` 的分类值字典，不要凭"看起来像产品代号"就下判断。**
>
> 本部署实测（2026-12-06）：**`A1-UV` 是四级分类的值**，不是产品代号 ——
> 完整链路 `手术产品 / 人工晶状体 / 非球面晶体 / A1-UV`。
> 类似地 `A1UL`、`AT1BH`、`AM3T1UXL`、`NOR定制片`、`RGP试戴片`、`欣乐阅离焦镜`、
> `一次性使用眼科手术用刀` 这些**看起来像编码或产品名的字符串，全部是四级分类值**。
>
> 本部署的四级分类值里**既有形如 `A1-UV` 的编码**，也有形如 `导入头`、
> `囊袋张力环` 的中文名，**无法从字面形态判断**。判断方法只有两种：
> ① 查 `deployment-notes.md` 的分类值字典；② 实际查 `BD_MATERIAL` 验证。

### 6.1.1 四级分类的字段名（一律带 `FMaterialId.` 前缀）

这四个字段在 **`BD_MATERIAL`（商品主数据）** 上定义，单据明细行通过
`FMaterialId.` 前缀引用（见 §6.2 第四步）。

| 中文名 | 查询/过滤用（`field_keys` 与 `filter_string`） | `BD_MATERIAL` 上的元数据 `Key` |
|---|---|---|
| 一级分类 | `FMaterialId.F_BGP_TEXT_BCN` | `F_BGP_Text_bcn` |
| 二级分类 | `FMaterialId.F_BGP_TEXT_BCN2` | `F_BGP_Text_bcn2` |
| 三级分类 | `FMaterialId.F_BGP_TEXT_BCN3` | `F_BGP_Text_bcn3` |
| 四级分类 | `FMaterialId.F_BGP_TEXT_BCN4` | `F_BGP_Text_bcn4` |

> 🔴 **一律使用 `FMaterialId.` 前缀，禁止使用裸名**（`F_BGP_TEXT_BCN*` 不带前缀）。
>
> **不要**改用 `F_<前缀>_BaseProperty_xxx` 这类「基础资料属性」物理列来过滤分类 ——
> 它们后缀随机、按单据不同、不能跨单据复用，且元数据与 `View` 都查不到。
>
> 裸名**不是「短写法」**，它走另一条解析路径，能不能用取决于 `FieldKeys` 里是否
> 出现 `FMaterialId.*`；而且三级分类在两条路径下名字不同（裸名要
> `F_BGP_TEXT_BCN_S0H3`，前缀要 `F_BGP_TEXT_BCN3`）。完整实测与原理见
> `filter-string-forms.md` §五。
>
> ⚠️ 这些都是 `F_BGP_` 前缀的自定义字段，换部署后几乎一定不同。
> 用 `query_metadata("BD_MATERIAL")` 按名称含「分类」筛一遍再确认。

### 6.1.2 过滤语法：字符串形式 vs 数组形式（决定成败）

同一个嵌套字段，**写进 `FilterString` 的格式不同，结果可能一个是成功、一个是 500**。

| `FilterString` 形式 | 自定义嵌套字段<br>`FMaterialId.F_BGP_TEXT_BCN*` | 标准嵌套字段<br>`FMaterialId.FNumber` |
|---|---|---|
| **字符串**（`"A = 'x' AND B = 'y'"`） | ✅ 支持 | ✅ 支持 |
| **JSON 数组**（`[{FieldName,Compare,...}]`） | ❌ 报「字段不存在」 | ⚠️ 部分支持 |

**结论：过滤四级分类时，`FilterString` 必须用字符串形式。**

数组形式里 `FMaterialId.FName`、`FMaterialId.FCategoryID`、`FMaterialId.F_BGP_TEXT_BCN*`
全部报 `参数FilterString，第N行字段X不存在!`（MsgCode=11）—— 这不是字段名错，
而是该解析链路不展开自定义引用属性。完整对照与判据见 `filter-string-forms.md`。

```json
// ✅ 正确：字符串形式的 FilterString
{
  "FormId": "SAL_RETURNNOTICE",
  "FieldKeys": "FBillNo,FDate,FMaterialId.F_BGP_TEXT_BCN,FMaterialId.F_BGP_TEXT_BCN2,FMaterialId.F_BGP_TEXT_BCN3,FMaterialId.F_BGP_TEXT_BCN4",
  "FilterString": "FDocumentStatus = 'C' AND FCreateDate >= '2026-11-01 00:00:00' AND FCreateDate < '2026-11-30 00:00:00' AND FMaterialId.F_BGP_TEXT_BCN3 = '非球面晶体' AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1-UV'",
  "TopRowCount": 0,
  "StartRow": 0,
  "Limit": 5
}
```

```json
// ❌ 同样的条件写成数组，第 4 个条件就会 500
{
  "FormId": "SAL_RETURNNOTICE",
  "FieldKeys": "FBillNo",
  "FilterString": [
    {"FieldName": "FDocumentStatus", "Compare": "105", "Value": "C", "Left": "", "Right": "", "Logic": 0},
    {"FieldName": "FMaterialId.F_BGP_TEXT_BCN4", "Compare": "67", "Value": "A1-UV", "Left": "", "Right": "", "Logic": 0}
  ]
}
```

### 6.2 识别流程（四步，必须走完）

**第一步：先查值字典，不要从字面形态推断**

先查 `deployment-notes.md` 的「分类值字典」。**命中就直接用，不要重新推断**：

```
若值在字典里 → 直接得到 (一级, 二级, 三级, 四级)，跳到第四步
若字典里没有 → 走 §6.2.1 的阶梯
```

本部署的分类值既有编码（`A1-UV`、`AT1BH`、`AM3T1UXL`），也有中文名
（`导入头`、`囊袋张力环`、`欣乐阅离焦镜`）—— **不要从字面形态判断**。
`A1-UV` 看着像产品代号，实际是四级分类值。

> ⚠️ **不要因为"看着不像分类"就跳过分类去查物料名称。** 这是本技能踩过最贵的坑：
> agent 曾把 `A1-UV` 判成"物料名称里的产品代号"，改用 `FMaterialId.FName like`
> 只查到 1 行，而实际分类口径下有 471 个物料。

### 6.2.1 分类识别的四段阶梯（严格按顺序）

用户给一个词（可能是 `A1-UV`、`非球面晶体`、`人工晶状体`、`手术产品`，
也可能是大小写混写如 `a1-uv` / `A1-Uv`），按下面顺序逐段尝试，
**命中即停，不要跳级**：

```text
① 值字典（deployment-notes.md）  → 命中，直接用，最省 token
② 四级分类 F_BGP_TEXT_BCN4  =
③ 三级分类 F_BGP_TEXT_BCN3  =
④ 二级分类 F_BGP_TEXT_BCN2  =
⑤ 一级分类 F_BGP_TEXT_BCN   =
⑥ 规格型号 FSpecification like '%词%'
⑦ 商品名称 FName like '%词%'
```

#### 大小写：不需要手工处理

**本部署的 `=` 与 `like` 都是大小写不敏感的。** 实测（`BD_MATERIAL`）：

```text
F_BGP_TEXT_BCN4 = 'A1-UV'   → 471
F_BGP_TEXT_BCN4 = 'a1-uv'   → 471    ← 完全相同
F_BGP_TEXT_BCN4 = 'A1-uv'   → 471
F_BGP_TEXT_BCN4 = 'a1-UV'   → 471
F_BGP_TEXT_BCN4 like '%a1-uv%' → 471
```

所以 `A1-UV` / `a1-uv` / `A1-Uv` **都直接可用，不必做大小写转换**。
但**首尾空格会失败**，用户输入要先 `strip()`。

> 仍然建议：用户给的词**先按字面用**，不要自作主张改大小写 —— 因为把大小写"修正"
> 成另一个真实值（`AT1BH` → `AT1Bh`）反而可能误导后续判断。大小写不敏感是
> 引擎行为，交给引擎处理。

#### 逐级探测的实测效果

```text
非球面晶体  → 只在 BCN3 命中(2443)，其余级别 0
A1-UV       → 只在 BCN4 命中(471)，其余级别 0
人工晶状体  → 只在 BCN2 命中，其余级别 0
手术产品    → 只在 BCN1 命中，其余级别 0
```

**每个语义层级的值在本部署只落在自己那一级**，所以逐级探测是可靠的。

> ⚠️ **但有 8 个例外**（见 `deployment-notes.md` 的「跨级重名」表）：
> `医用冷敷贴`（二级+三级+四级）、`其他视力保健`（二级+三级）、
> `动物晶体` / `动物粘弹剂` / `泪液分泌检测滤纸` / `硬性接触镜验配试纸` /
> `预装多焦TORIC` / `预装扩景深TORIC`（三级+四级）。
>
> **遇到这些值时，把各级命中的物料编号取并集再统计**，不要只取优先级最高那级。

#### 具体探测写法（查 `BD_MATERIAL`，字段写裸名）

```
# ② 四级（先试这个：114 个四级值，绝大多数产品代号都在这里）
query_bill_json(form_id="BD_MATERIAL",
                field_keys="FNumber,FName,F_BGP_TEXT_BCN4",
                filter_string="F_BGP_TEXT_BCN4 = 'A1-UV'", top_count=5)

# ③ 三级（无结果时换这个）
filter_string="F_BGP_TEXT_BCN3 = '非球面晶体'"

# ④ 二级
filter_string="F_BGP_TEXT_BCN2 = '人工晶状体'"

# ⑤ 一级
filter_string="F_BGP_TEXT_BCN = '手术产品'"
```

#### ⑥ 规格型号回退（分类全都没命中时）

```
query_bill_json(form_id="BD_MATERIAL",
                field_keys="FNumber,FName,FSpecification",
                filter_string="FSpecification like '%A1-UV%'", top_count=20)
```

> 🔴 **这一步会混入非成品物料，必须向用户说明。** 实测 `A1-UV`：
>
> | 口径 | 物料数 |
> |---|---:|
> | 四级分类 `= 'A1-UV'` | **471** |
> | 规格型号 `like '%A1-UV%'` | 703 |
> | 商品名称 `like '%A1-UV%'` | 200 |
>
> 规格型号命中的多为**包装袋、标签盒**（如 `人工晶状体包装袋`，
> 规格 `A1-UV 100*190mm`）。所以 ⑥ 只能用于"分类里找不到"的场景，
> 且**结论里必须写"按规格型号模糊匹配，可能含包装material"**。

#### ⑦ 商品名称回退（最后手段）

```
query_bill_json(form_id="BD_MATERIAL",
                field_keys="FNumber,FName",
                filter_string="FName like '%A1-UV%'", top_count=20)
```

同样要声明"按商品名称匹配，不是分类口径"。

> 🔴 **两种查询上下文，两种字段写法：**
>
> | 查询对象 | 分类字段写法 |
> |---|---|
> | 单据明细（`SAL_SaleOrder` 等） | **必须** `FMaterialId.F_BGP_TEXT_BCN*` |
> | 物料主数据（`BD_MATERIAL`） | 直接 `F_BGP_TEXT_BCN*`（表单本身就是物料表） |
>
> 换部署时先用 `query_metadata("BD_MATERIAL")` 找自己的分类字段 ——
> `F_BGP_` 是客户自定义前缀，别的部署一定不同。**取元数据的 `Key` 列，不是
> `FieldName` 列**（三级分类两者不同，见 §6.1.1）。

**第四步：按分类过滤单据（直接过滤，不要再走两阶段）**

单据明细行上可以直接用 `FMaterialId.<分类字段>` 过滤，**不需要**先导出物料编号集合：

```
query_bill_json(
    form_id="SAL_RETURNNOTICE",     # 或 BGP_ReturnNotice / SAL_SaleOrder / SAL_OUTSTOCK
    field_keys="FBillNo,FDate,FMaterialId.F_BGP_TEXT_BCN,FMaterialId.F_BGP_TEXT_BCN2,"
               "FMaterialId.F_BGP_TEXT_BCN3,FMaterialId.F_BGP_TEXT_BCN4",
    filter_string="FDocumentStatus = 'C' "
                  "AND FDate >= '2026-11-01' AND FDate < '2026-12-01' "
                  "AND FMaterialId.F_BGP_TEXT_BCN3 = '非球面晶体' "
                  "AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1-UV'",
    top_count=5000)
```

已实测可用（2026-12-06，本部署；四个级别 × 四张单据全部返回正确数据）：

| 单据 | `FMaterialId.F_BGP_TEXT_BCN`~`BCN4` 取值 | 同上四字段过滤 |
|---|---|---|
| `SAL_SaleOrder` 销售订单 | ✅ | ✅ |
| `SAL_RETURNNOTICE` 退货通知单 | ✅ | ✅ |
| `BGP_ReturnNotice` 退货通知单新 | ✅ | ✅ |
| `SAL_OUTSTOCK` 销售出库单 | ✅ | ✅ |
| `PUR_PurchaseOrder` 采购订单 | ✅ | ✅ |

⚠️ 两个前提，缺一会失败：

1. **`FilterString` 必须是字符串形式**（数组形式不支持自定义嵌套字段，见 §6.1.2）。
2. **ERP 端必须已把分类关联到该单据**。未关联时症状就是
   `字段FMaterialId.F_BGP_TEXT_BCN4不存在!`；此时才退回
   `cross-form-material-lookup.md` 的两阶段方案。

判读提示：分类字段返回**空字符串**表示该行物料未维护该级分类，**不是**字段名错。
字段名错的唯一判据是 500 + 「不存在」。

⚠️ 仍然**不要用 `IN (...)` 一次传几千个物料编号** —— 金蝶 API 会截断或超时。
这条限制属于「按物料编号批量查」，与本节「直接按分类过滤」无关；后者由 ERP 侧
执行，不受该限制影响。详见 `SKILL.md` 的「按存货类别查销售：两阶段模式」。

### 6.3 分类统计的硬约束

1. **先查值字典**（`deployment-notes.md`）；没命中才走 §6.2.1 阶梯。
2. **严格按 四级 → 三级 → 二级 → 一级 顺序探测**，不要跳级直接查名称。
3. **不要**把分类名当产品名去 `FName like` —— 只有 ⑥⑦ 两步回退时才可以，
   且必须在结论里声明“按规格型号/商品名称模糊匹配，不是分类口径”。
4. **跨级重名时取并集**（见 `deployment-notes.md` 的「跨级重名」表）。
5. **分类名重名时**，必须用编码或父级分类进一步确认。
6. 结果要说明“按哪个分类维度、哪一级、多少物料、多少单据行”。
7. **统计数量/金额时必须同时排除换货订单**（`F_BGP_COMBO <> '2'`，见 §三）。
   单独说“某分类的物料有哪些”时可以不加。

### 6.4 分类 + 净销售

用户要"某分类的净销售额"时，§4 和 §6 **叠加**生效：

- 先在物料侧确定该分类的物料集合
- 三个数据源（销售订单 + 两类退货）都要按**同一物料集合**过滤
- 退货单据的物料字段名可能不同，需分别确认
- **销售与退货必须按同一产品口径匹配**，否则净额无意义
- **多组织口径下，某组织在该分类上 0 行要能区分"真的没卖"和"过滤没生效"。**
  做法：先用 `count_bill` 在**去掉分类条件**的情况下探一次该组织（配对探针），
  有行就说明组织有销售、是分类条件把它筛掉了；两探都是 0 行才叫零动销。
  不要只看一次 0 行就下结论。

  ```text
  ① count_bill(form, "FDocumentStatus='C' AND FDate∈区间 AND 组织=X")            → N1
  ② count_bill(form, "FDocumentStatus='C' AND FDate∈区间 AND 组织=X AND 分类=Y")  → N2
  N1>0 且 N2=0 → 该组织该期间卖过货，但这个分类确实没有
  N1=0 且 N2=0 → 该组织该期间零动销（与分类无关）
  ```

  示例：`A1-UV` 在组织 `10.01` 上 2026-Q2 是 0 行，配对探针显示 `10.01` 同期有 479
  张已审核销售单——所以结论是"爱博科技不卖 A1-UV"，不是"过滤条件写错"，也不是
  "系统没数据"。这类结论必须写进报告，否则用户会怀疑数字。

---

## 七、四个概念不可混淆

| 概念 | 定义 | 是否扣退货 | 用哪些数据 |
|---|---|---|---|
| 销售额 | 销售订单的价税合计（本位币） | ❌ | 仅销售订单 |
| 净销售额 | 销售额 − 退货金额 | ✅ | 销售订单 + 两类退货 |
| 销售数量 | 销售订单的数量合计 | ❌ | 仅销售订单 |
| 净销售数量 | 销售数量 − 退货数量 | ✅ | 销售订单 + 两类退货 |

默认（用户只说"销售额"）走**不扣退货**那一列。要扣必须用户明说"净"或"实际"，
或上下文明确在讨论退货后的净额。

**在每次输出的口径说明里写清楚走的是哪一列。**

---

## 八、常见字段名陷阱（容易凭直觉写错的 Lookup 字段）

Lookup 字段（组织、部门、客户、业务员等）的字段名**不遵循统一命名模式**，
不能靠猜测 `F*OrgId` 来拼凑——不同实体的同义字段有不同的精确名称。

| 业务含义 | SAL_SaleOrder 上的精确字段名 | 常见错误写法 |
|---|---|---|
| 销售组织 | `FSaleOrgId.FNumber` | ~~`FBaseOrgId.FNumber`~~、`FOrgId` |
| 销售部门 | `FSaleDeptId.FNumber` | ~~`FDeptId`~~、`FSaleOrgId` |
| 销售员 | `FSalerId.FNumber` | ~~`FSalesId`~~、`FSaleDeptId` |
| 客户 | `FCustId.FName`（销售订单） | ~~`FCustomerID`~~（那是 `SAL_OUTSTOCK` 的） |

**规则：** 凡是涉及 Lookup 字段（`F*Id` 形式的下拉/关联字段），**必须**通过
`query_metadata(form_id)` 确认，不要凭直觉猜字段名。

- **错误症状：** 报 500「无法绑定由多个部分组成的标识符」「字段X不存在」。
- **静默失败：** 如果字段名拼出来恰好被金蝶忽略（不是 500 而是返回空结果），
  那就更危险了——查不到数据，以为是"这个月没销售"。
- **正确做法：** `query_metadata("SAL_SaleOrder")` 查找名称含"销售组织"/"组织"
  的字段，读取它的 `Key` 列值作为 `field_keys` 和 `filter_string` 中的字段名。

## 九、与其他文件的分工

| 关注点 | 去哪 |
|---|---|
| 先澄清、过程透明、文件交付 | `interaction-rules.md` |
| 字段是否真实存在、禁用字段清单 | `verified-fields.md` |
| **`FilterString` 字符串 vs 数组形式** | **`filter-string-forms.md`** |
| 组织简称 → 全称、持股性质、业务板块 | `org-structure.md` |
| 跨表取物料属性（仅在单据未关联分类时） | `cross-form-material-lookup.md` |
| 导出成 CSV / 透视 / Excel 的配方 | `export-and-pivot-workflow.md` |
| 大跨度查询的切片与超时 | `SKILL.md` §大数据量查询流程 |
| 分页 / 截断 / 错误响应语义 | `SKILL.md` §返回值契约、`common-errors.md` |
