# FilterString 的两种形式：字符串 vs JSON 数组

> **本文件负责：** 过滤条件的**语法层**：字符串形式与 JSON 数组形式的能力差异、
> 运算符编码、裸名与前缀名、以及怎么验证一条过滤真的生效。
>
> **本文件不负责：** 业务口径（→ `references/rules/sales-business-rules.md`）、字段是否存在
> （→ `references/shared/field-reference.md`）、查询与导出策略（→ `references/shared/large-query-strategy.md`）。

`FilterString` 可以写成**字符串表达式**，也可以写成**条件对象数组**。两者**不等价**：
同一个字段，一个形式能用，另一个形式可能直接 500。

本文是「按逻辑条件过滤时该用哪种形式」的唯一判据来源。

> 全部结论来自 2026-12-06 在 `SAL_RETURNNOTICE` / `BGP_ReturnNotice` /
> `SAL_SaleOrder` / `SAL_OUTSTOCK` 上的实测（同一张单据、同一份数据、同一时刻）。
> 更换部署后需要重测，但**形式差异本身是引擎行为，不会随部署变化**。

---

## 一、两种形式的写法

### 字符串形式（推荐，能力最全）

```json
{
  "FormId": "SAL_RETURNNOTICE",
  "FieldKeys": "FBillNo,FDate,FMaterialId.F_BGP_TEXT_BCN4",
  "FilterString": "FDocumentStatus = 'C' AND FDate >= '2026-11-01' AND FDate < '2026-12-01' AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1-UV'",
  "OrderString": "",
  "TopRowCount": 0,
  "StartRow": 0,
  "Limit": 5
}
```

规则：

- 连接符必须是**大写** `AND` / `OR`
- 比较用 `>=` `<` `=` `like`；**不要**写 `ge` / `le`（会报「在应使用条件的上下文…」）
- 字符串值用**单引号**
- 日期写成 `'2026-11-01 00:00:00'`（`>=` 起 + `<` 止，左闭右开）

### 数组形式（条件 DSL）

```json
{
  "FormId": "SAL_RETURNNOTICE",
  "FieldKeys": "FBillNo,FDate",
  "FilterString": [
    {"FieldName": "FDocumentStatus", "Compare": "105", "Value": "C",
     "Left": "", "Right": "", "Logic": 0},
    {"FieldName": "FMaterialId.F_BGP_TEXT_BCN2", "Compare": "67", "Value": "人工晶状体",
     "Left": "", "Right": "", "Logic": 0}
  ],
  "OrderString": "",
  "TopRowCount": 0,
  "StartRow": 0,
  "Limit": 5,
  "SubSystemId": ""
}
```

- `Compare` 是运算符编码。本部署实测（`FCreateDate`，用真实边界值双向验证）：

  | 编码 | 语义 | 备注 |
  |---|---|---|
  | `32` | `<` 小于 | 用于**上界**（`FCreateDate < 2026-11-30 00:00:00`） |
  | `88` / `39` | `>` 大于 | 用于**下界**（`FCreateDate > 2026-11-01 00:00:00`） |
  | `67` | `=` 文本相等 |  |
  | `105` | `=` 枚举相等 | `FDocumentStatus = 'C'` |
  | `17` | `=` 数值/日期相等 |  |

  > 🔴 **方向容易记反，而且写反不报错。** 正确组合是
  > **`88`(> 下界) + `32`(< 上界)**。若把两个编码对调，会得到一个永远为假的
  > 条件，**返回 0 行而不报错**：
  >
  > ```text
  > 32@2026-11-30 + 88@2026-11-01  → 2189 行   ✅ 正确区间
  > 32@2026-11-01 + 88@2026-11-30  →    0 行   ❌ 方向反了
  > ```
  >
  > 其余编码（33–36、38、89）在本部署直接报错，不要使用。

- `Logic`：`0` = AND；其他值与前一条件连接
- `SubSystemId` 通常传 `""`

> **MCP 工具侧**：`query_bill_json` / `query_bill` 的 `filter_string` 参数是**字符串**，
> 走的就是上面的字符串形式。要发数组形式只能直接调 `BillQuery` API。

---

## 二、能力对照表（实测）

| 字段类型 | 例子 | 字符串形式 | 数组形式 |
|---|---|---|---|
| 表头普通字段 | `FDocumentStatus`、`FDate`、`FBillNo` | ✅ | ✅ |
| 基础资料（type 127）**取属性** | `FMaterialId.FNumber` | ✅ | ✅ |
| 基础资料（type 127）**取名称** | `FMaterialId.FName` | ✅ | ❌ `字段FMaterialId.FName不存在!` |
| 基础资料（type 127）**取分类** | `FMaterialId.FCategoryID` | ✅ | ❌ `字段FMaterialId.FCategoryID不存在!` |
| **自定义嵌套字段** | `FMaterialId.F_BGP_TEXT_BCN` ~ `_BCN4` | ✅ | ❌ `字段FMaterialId.F_BGP_TEXT_BCN4不存在!` |
| 组织引用 | `FSaleOrgId.FName` | ✅ | ✅（语法通过，值命不中返回空） |

**一句话记法：数组形式只展开一部分标准引用字段，自定义引用属性一律不展开。**

### 这条最容易踩

`FMaterialId.FNumber` 在两种形式下都能用，于是很容易推断「嵌套字段都支持」——
但 `FMaterialId.FName` 在数组形式下就已经失败了，自定义的 `F_BGP_TEXT_BCN*` 更是全部失败。

```text
数组形式实测（Compare=67，SAL_RETURNNOTICE）：
  FMaterialId.FNumber            → OK
  FMaterialId.FName              → ❌ 第1行字段FMaterialId.FName不存在!
  FMaterialId.FCategoryID        → ❌ 第1行字段FMaterialId.FCategoryID不存在!
  FMaterialId.F_BGP_TEXT_BCN     → ❌ 第1行字段FMaterialId.F_BGP_TEXT_BCN不存在!
  FMaterialId.F_BGP_TEXT_BCN2    → ❌ 第1行字段FMaterialId.F_BGP_TEXT_BCN2不存在!
```

---

## 三、两种错误不要混为一谈

数组形式报的「不存在」有两种含义完全不同的情况，判据看 **MsgCode**：

| 场景 | 返回 | 含义 | 处理 |
|---|---|---|---|
| 字段真的不存在 | MsgCode 9/6，`元数据中标识为X的字段不存在` / `列名 'X' 无效` | 名字错 | 核对 `Key`（不是 `FieldName`） |
| 字段存在但形式不支持 | MsgCode 11，`参数FilterString，第N行字段X不存在!` | **形式问题** | 换字符串形式，不要改字段名 |

`参数FilterString，第N行字段X不存在!` 里的「第N行」是**条件序号**，不是行号——它指向
「数组里第 N 个对象」，用来定位是哪一条条件触发了问题。

---

## 四、选型决策

```text
需要过滤的字段里含有「点号」吗？
├─ 没有（纯表头字段，如 FDocumentStatus / FDate / FBillNo）
│   └─ 两种形式都可以。数组形式更易由程序拼装。
└─ 有（FMaterialId.XXX、FSaleOrgId.FName 等）
    ├─ 是 FMaterialId.FNumber / 标准引用 → 两种都行
    └─ 是 FName / FCategoryID / 自定义属性
        └─ 必须用字符串形式
```

**默认建议：一律用字符串形式。** 它没有已知的表达能力缺口，而数组形式有一个
隐含的、随字段类型变化的支持边界——排查它的成本远高于手写条件字符串。

另外数组形式还有两个额外负担：日期区间必须用 `32`/`88` 编码且方向容易记反
（见 §一），写错时**返回 0 行而不报错**；而字符串形式写错会直接报语法错误，
定位成本低得多。

---

## 五、裸名 vs 前缀名：分类字段一律带 `FMaterialId.` 前缀

四级分类（`一级/二级/三级/四级分类`）**在任何单据上都必须写成
`FMaterialId.F_BGP_TEXT_BCN*`，禁止使用裸名**（不带 `FMaterialId.` 的写法）。

这不是风格偏好——两种写法走的是**不同的解析路径**，裸名会在某些情况下
「碰巧能跑」，从而掩盖问题。

### 5.1 实测：裸名能不能用，取决于 `FieldKeys`

同一张 `SAL_RETURNNOTICE`、同一份数据、同一时刻，只改 `FieldKeys`：

```text
FieldKeys = "FBillNo,...,FMaterialId.F_BGP_TEXT_BCN,...,FMaterialId.F_BGP_TEXT_BCN4"
  裸 F_BGP_TEXT_BCN2   → OK
  裸 F_BGP_TEXT_BCN3   → ❌ 列名 'F_BGP_TEXT_BCN3' 无效
  裸 F_BGP_TEXT_BCN4   → OK

FieldKeys = "FBillNo"          （完全不含 FMaterialId.*）
  裸 F_BGP_TEXT_BCN2   → ❌ 列名 'F_BGP_TEXT_BCN2' 无效
  裸 F_BGP_TEXT_BCN3   → ❌ 列名 'F_BGP_TEXT_BCN3' 无效
  裸 F_BGP_TEXT_BCN4   → ❌ 列名 'F_BGP_TEXT_BCN4' 无效
```

同一个裸名，**上一组能跑、下一组报错**，唯一差别是 `FieldKeys` 里有没有
`FMaterialId.*`。这说明裸名并不是「单据表上的列」，而是**当引擎把 `BD_MATERIAL`
关联进来之后，在关联表里被解析**——关联是否存在，由 `FieldKeys` 决定。

### 5.2 为什么恰好是三级失败

`BD_MATERIAL` 上四个分类字段的「元数据 `Key`」与「物理列名」只在一处不同：

| 级别 | 元数据 `Key`（前缀路径用） | 物理列名（裸名路径用） |
|---|---|---|
| 一级分类 | `F_BGP_Text_bcn` | `F_BGP_TEXT_BCN` |
| 二级分类 | `F_BGP_Text_bcn2` | `F_BGP_TEXT_BCN2` |
| **三级分类** | `F_BGP_Text_bcn3` → 写成 **`F_BGP_TEXT_BCN3`** | **`F_BGP_TEXT_BCN_S0H3`** |
| 四级分类 | `F_BGP_Text_bcn4` | `F_BGP_TEXT_BCN4` |

- **前缀形式走元数据 `Key`** → 三级写 `FMaterialId.F_BGP_TEXT_BCN3`
- **裸名走物理列名** → 三级必须写 `F_BGP_TEXT_BCN_S0H3`

一、二、四级两套命名恰好相同，所以裸名「看起来也能用」；三级两套不同，
于是裸名写 `F_BGP_TEXT_BCN3` 就报「列名无效」。

`F_BGP_TEXT_BCN_S0H3` 反过来也不能用于前缀形式——会报
「元数据中标识为FMaterialId的字段上的引用字段F_BGP_TEXT_BCN_S0H3不存在」。

### 5.3 三写法的实际结果（同一 `FieldKeys` 含 `FMaterialId.*`）

```text
FilterString 全裸名                     → ❌ 列名 'F_BGP_TEXT_BCN3' 无效
FilterString 混写（三级带前缀）          → ✅ 返回：手术产品 | 人工晶状体 | 非球面晶体 | A1-UV
FilterString 全前缀（推荐）              → ✅ 返回：手术产品 | 人工晶状体 | 非球面晶体 | A1-UV
FilterString 全裸名 + _S0H3              → ✅ 返回：手术产品 | 人工晶状体 | 非球面晶体 | A1-UV
```

三种成功的写法返回**完全相同的数据**，证明它们指向同一列。差别只在
「是否依赖隐式关联」和「三级用哪个名字」。

**混写之所以能跑，是顺序耦合**：前缀条件先建立了关联，后面的裸名才解析成功。
删掉带前缀的那一条、或调换条件顺序，就可能失败——这种写法不能留。

### 5.4 结论与推荐写法

```json
{
  "data": {
    "FormId": "SAL_RETURNNOTICE",
    "FieldKeys": "FBillNo,FDocumentStatus,FDate,FCreateDate,FMaterialId.F_BGP_TEXT_BCN,FMaterialId.F_BGP_TEXT_BCN2,FMaterialId.F_BGP_TEXT_BCN3,FMaterialId.F_BGP_TEXT_BCN4",
    "FilterString": "FDocumentStatus = 'C' AND FCreateDate >= '2026-11-01 00:00:00' AND FCreateDate < '2026-11-30 00:00:00' AND FMaterialId.F_BGP_TEXT_BCN2 = '人工晶状体' AND FMaterialId.F_BGP_TEXT_BCN3 = '非球面晶体' AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1-UV'",
    "OrderString": "",
    "TopRowCount": 0,
    "StartRow": 0,
    "Limit": 5,
    "SubSystemId": ""
  }
}
```

四个理由：

1. **前缀形式是显式的**——走元数据 `Key`，不依赖 `FieldKeys` 里是否碰巧建立了关联；
2. **裸名依赖隐式关联**，一旦精简 `FieldKeys` 就全部失效（§5.1 已实证）；
3. 前缀形式下三级用**统一的名字 `BCN3`**，不需要记 `_S0H3` 这个例外；
4. 裸名走物理列名，属于绕过元数据的实现细节；换部署时列名可能变，`Key` 更稳定。

> ⚠️ **不要用 `F_<前缀>_BaseProperty_xxx` 这类「基础资料属性」物理列来过滤分类。**
> 它们后缀随机、按单据不同、不能跨单据复用，且 `QueryBusinessInfo` 与 `View`
> 都不返回，只能从 BOS 设计器或单据列表页 F12 猜出来。四级分类只需要
> `FMaterialId.F_BGP_TEXT_BCN*` 这一种写法。

---

## 六、验证形式是否生效（避免"静默忽略"的假结论）

过滤写错不会总是报错——某些条件可能被忽略而返回全量。测试时必须做**反向对照**：

```text
① 不写过滤                       → 得到总行数 N
② 同一个字段换成一个肯定不存在的值 → 必须 0 行
③ 换成一个真实存在的值            → 必须 >0 且 <= N
④ 再加一个矛盾条件（如同时等于两个不同值）→ 必须 0 行
```

三条都对，才能说「这个过滤条件生效」。只测 ② 或只测 ③ 都可能被"条件被忽略"骗过。

---

## 七、与其他文件的分工

| 关注点 | 去哪 |
|---|---|
| 四级分类的正确字段名（`BCN3` 不是 `_S0H3`） | `references/rules/sales-business-rules.md` §6.1.1 |
| 分类的识别流程与直接过滤写法 | `references/rules/sales-business-rules.md` §6.2 |
| 单据没关联分类时的两阶段回退 | `references/workflows/material-attribute-join.md` |
| 500 / 字段不存在 / 业务对象不存在 | `references/shared/common-errors.md` |
| 已验证字段清单 | `references/shared/field-reference.md` |
