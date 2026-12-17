# MCP 返回值契约、完整性判据与金额核对

> **本文件负责：** 15 个工具各自返回什么形状、错误信封长什么样、**怎么判定一次查询
> 的数据是完整的**、**汇总金额的三项核对（§3.4，交付前必跑）**、以及 **CSV 落盘
> 文件的单元格约定**（BOM 与公式前缀转义）。
>
> **本文件不负责：** 跨度与工具怎么选（→ `references/shared/large-query-strategy.md`）、错误怎么归因
> 修复（→ `references/shared/common-errors.md`）、字段名叫什么（→ `references/shared/field-reference.md`）。

---

## 一、五种返回形状

15 个工具的返回值**不是同一种形状**。混着用会写出取错字段的代码——这是最容易
「看起来成功、其实拿到的是别的东西」的地方。

| 返回形状 | 工具 | 怎么读 |
|---|---|---|
| 信封 `{"rows", "row_count", "truncated", "next_start_row"?, "hint"?}` | `query_bill_json` | `rows` 是**对象数组**，键就是 `field_keys` 里的原样字符串（含点号），如 `rows[0]["FCustId.FName"]`。 |
| 信封，同上但 `rows` 是**二维数组** | `query_bill` | 只有值、没有键：`rows[0][0]` 是 `field_keys` 的**第 1 个**字段。要按键取值就用 `query_bill_json`。 |
| 信封 `{"rows", "row_count", "exhausted", "next_start_row"?, "hint"?}` | `query_bill_all` | 注意是 `exhausted`，**不是** `truncated`。 |
| 信封 `{"estimated_rows", "is_exact", "hint"?}` | `count_bill` | 没有行数据，只有计数。 |
| 信封 `{"path", "row_count", "bytes", "format", "chunks"?}` | `query_bill_to_file` / `query_bill_range`（带 `output_path`） | 没有行数据，数据在文件的 `path` 里。 |
| 信封 `{"rows", "row_count", "chunks", "exhausted", "truncated_chunks"?, "hint"?}` | `query_bill_range`（不带 `output_path`） | 内联模式。`exhausted` 的定义就是 `truncated_chunks == 0`；看到 `truncated_chunks > 0` 即**数据不完整**。**没有 `next_start_row`**：到顶不是"翻页"而是"改参数重来"。 |
| `{"path", "row_count": 0, "bytes": 0, "empty": true}` | `query_bill_to_file` 查询结果为空 | **不是错误**：0 行、且不留空文件。不要当失败重试，也不要去找 `path`。 |
| `{"error": "...", "row_count"?, "bytes"?, "chunks"?}` | 任意工具的**参数校验或闸门中止**（非法 `format`、`page_size<=0`、`max_rows<=0`、非法日期、分片数/累计行数超内联闸门） | 键是 `error` 而不是 `rows`。看到 `error` 就说明这次调用没产生完整数据，改参数再试。 |
| **金蝶原始响应，无信封** | `view_bill`、`query_metadata`、`save_bill`、`submit_bill`、`audit_bill`、`unaudit_bill`、`delete_bill`、`execute_operation`、`push_bill` | 原样透传。失败时是 `{"Result": {"ResponseStatus": {"IsSuccess": false, "Errors": [{"Message": "..."}]}}}`。**成功时的嵌套结构随接口和部署变化**（`View` 的行数据与 `Save` 的实体回执不在同一层）——先真实调用一次看返回，不要照抄别的接口的路径。 |

由此推出的三条规则：

1. **只有 5 个工具返回行数据信封**（`query_bill`、`query_bill_json`、`query_bill_all`、
   `query_bill_to_file`、`query_bill_range`）加上 `count_bill` 的计数信封。其余 9 个
   一律是金蝶原始响应——对它们调 `resp["rows"]` 一定拿到 `undefined` / `KeyError`。
2. **`truncated` 和 `exhausted` 是两个不同的键**：`query_bill` / `query_bill_json` 用
   `truncated` + `next_start_row`；`query_bill_all` / `query_bill_range` 用 `exhausted`。
   不要写一个通用的 `if resp["truncated"]` 去处理所有查询工具。
3. **业务错误不是异常**。字段名写错时工具**正常返回**一个
   `{"Result":{"ResponseStatus":{"ErrorCode":500,"MsgCode":9,"Errors":[...]}}}`，
   `rows` 里不会有数据。判定"查到了 0 行"之前，先确认这不是错误响应。

### 内联模式的三道闸门

`query_bill_range` 不带 `output_path` 时，服务端有三道**互相独立**的闸门，任一命中
都意味着数据不完整：

| 闸门 | 上限 | 命中后的表现 |
|---|---:|---|
| 单片行数 `INLINE_CHUNK_CAP` | 20 000 行/片 | `truncated_chunks` 计数 +1，结果里回显 |
| 累计行数 `INLINE_TOTAL_CAP` | 50 000 行 | 返回 `{"error": ...}` + 已取行数 |
| 分片数 `INLINE_MAX_CHUNKS` | 400 片 | 返回 `{"error": ...}`，**未执行任何查询** |

另有 MCP 传输层的 1 MB 返回限制。要明细就落盘，不要在对话里拉。

---

## 二、错误形状速查

除金蝶原始响应外，工具还会返回以下几种**自造信封**。共同特征是顶层有一个 `error` 键：

| 形状 | 触发 | 依据（服务端代码） |
|---|---|---|
| `{"error": "authentication_failed", "message", "hint", "original"}` | 金蝶凭据/授权错误（原始文案是误导性的「会话信息已丢失」） | `kdsdk.auth_error_envelope` |
| `{"error": "insufficient_role", "tool", "hint", "required_any_of"}` | Keycloak token 缺角色 | `auth.require_roles` |
| `{"error": "kd_username_missing", "tool", "hint"}` | token 缺 `kd_username` claim | `auth.require_kd_username` |
| `{"error": "只读模式：写入操作已禁用"}` | 服务端 `--mode readonly` / `MCP_MODE=readonly` | `runtime.write_guard` |
| `{"error": "..."}` | 参数校验失败 / 内联闸门中止 | `tools.results.error_response` |

> `--mode readonly` **不会**隐藏写工具：它们仍然出现在工具列表里、仍然可以调用，
> 只是返回上面那条错误。所以「工具列表里有 `save_bill`」不代表这个部署允许写入。

各错误的根因与修复动作见 `references/shared/common-errors.md`；本节只负责"长什么样"。

---

## 三、完整性判据、基线对账与金额核对

### 3.1 判据取决于过滤串形态（关键：`count_bill` 与导出行数不是同一个量）

**同一份过滤条件下，`count_bill` 数的行和导出的行可能不等，且这是正常的。**

判据取决于过滤串里**有没有表体字段**：

| `filter_string` 形态 | `count_bill` 数的是 | 导出文件 `row_count` | 正确的完整性判据 |
|---|---|---|---|
| 含表体字段（`FMaterialId.*`、`FQty` 等） | **明细展开行** | 与它**应相等** | 分片 `row_count` 之和 == `count_bill` 精确值 |
| 纯表头字段（`FDate` / `FDocumentStatus` / `FSaleOrgId` / `F_BGP_COMBO`） | **单据表头数** | 是它的数倍（一行单据展开成多行分录） | ① 文件内去重 `FBillNo` 数 == 各片 `count_bill` 之和；② 各片 `row_count` 远小于 `page_size`（无翻页截断） |

> 🔴 **纯表头过滤时用 `row_count == estimated_rows` 判完整性必然"失败"**，因为导出
> 值本来就更大。按上表选判据，不要套错。
>
> 反例记录（`references/shared/account-facts.md` #1）：2026-06 全客户口径下五片 `count_bill` 之和
> 20,254 = 文件去重 `FBillNo` 数，而明细导出 59,887 行（约 2.96 行/单）。

### 3.2 其余必须一起看的完整性信号

- `is_exact: false`（`count_bill`）→ **实际行数 > `estimated_rows`**（值偏小）。服务端
  的判据是「从 `StartRow=N` 额外探 1 行，取不到才算精确」，与任何固定上限无关。
  **唯一补救是缩小过滤条件**，绝不按月/季重新分片累加，也不许输出「≥N 行」「约 N 行」。
- `truncated: true`（`query_bill*`）→ 带 `next_start_row` 继续，或缩小范围。
- `exhausted: false`（`query_bill_all` / `query_bill_range`）→ **数据不完整**。
- `truncated_chunks > 0`（`query_bill_range` 内联）→ 某些分片触到单片上限。
- 落盘返回 `{"error": "查询中途遇到错误", "row_count": N}` → 文件里只有前 N 行。

### 3.3 汇总类查询的额外校验（无法事后修复的那类错误）

无排序的 OFFSET 翻页可能**同时**产生重复行与漏行——行数对得上、去重前后差为 0，
数量合计仍可能偏离基线。这类错误的唯一可靠判据是**与定案基线对账**：

- 汇总结果必须能与 `references/shared/account-facts.md` 里的基线逐项核对（行数 / 单数 / 数量 /
  金额 / SKU 数）；
- 对不上时先按"ERP 侧回改"解释，再怀疑过滤条件，**最后**才怀疑翻页错位；
- 详见 `references/shared/large-query-strategy.md` §四。

### 3.4 🔴 汇总后的金额核对（交付前最后一道闸门，不可跳过）

> **本节是「汇总金额算得对不对」的唯一定义处。** `SKILL.md` Verification、
> `references/rules/sales-business-rules.md` §2.2.6、`references/shared/delivery-rules.md`、各 workflow 提到金额核对时
> 都是引用本节。

行数对得上，**不代表金额对得上**。OFFSET 翻页无排序，可能同时重复与漏行；
字段层次搞混（把表头级当行级累加）会按行数倍算。两种错误都**不会报错**。

**任何汇总了金额的结果，报给用户之前必须跑完下面三项，全过才能出结论。**

| # | 校验项 | 判据 | 不成立说明什么 |
|---|---|---|---|
| 1 | **单行恒等式** | `价税合计 = 不含税 + 税额`（容差 ±0.02），逐行检查 | 字段取错、或混了行级/表头级 |
| 2 | **汇总恒等式** | `Σ价税合计 = Σ不含税 + Σ税额` | 三项汇总所用的**行集不同**（如某项漏了一批行） |
| 3 | **行集一致性** | 三项金额是在**同一批行**上求和的（行数相同） | 分别查询再相加会让行集漂移 |

**代码模板（stdlib，三项一次算完再断言）：**

```python
TOL = 0.02
s_all = s_net = s_tax = 0.0
bad = 0
for r in rows:
    a = float(r["FAllAmount_LC"] or 0)   # 价税合计（本位币）
    n = float(r["FAmount_LC"]    or 0)   # 不含税（本位币）
    t = float(r["FTaxAmount_LC"] or 0)   # 税额（本位币）
    s_all += a; s_net += n; s_tax += t
    if abs(a - (n + t)) > TOL:
        bad += 1                          # 单行不成立 → 先修数据再谈汇总

assert bad == 0, f"{bad} 行单行恒等式不成立"
assert abs(s_all - (s_net + s_tax)) <= TOL * max(1, len(rows)), "汇总恒等式不成立"
```

**不成立时怎么办（按顺序排查，不要直接换字段）：**

1. 先确认三项金额取的是**同一层次**（都用行级 `F*Amount_LC`，不要混 `FBill*`）；
2. 再确认三项是在**同一次查询结果**上求和（不要一项用 `query_bill_json`、另一项
   用导出文件）；
3. 再确认没有把表头级字段逐行累加（表头字段每行重复，累加会按行数倍算）；
4. 仍不成立 → 该单据可能**没有三金额结构**（收款单/付款单，见
   `references/shared/field-reference.md` §13.3），此时只报总额并说明不适用校验。

**校验结果要写进结果的「执行情况」一行**，例如：
`金额核对：单行 12,480/12,480 通过，汇总 40,750,000.00 = 36,061,946.90 + 4,688,053.10 ✅`。
没写就等于没做——用户无从判断数字是否可信。

---

## 四、CSV 落盘文件的单元格约定

`query_bill_to_file(format="csv")` 写出的文件不是"原样值"，读回时必须知道两件事，
否则会得到看起来损坏或类型错乱的数据。

### 4.1 UTF-8 BOM

文件第一个字节是 `\ufeff`（U+FEFF）。

- **为什么**：没有它，Excel 在中文 Windows 上按系统代码页（GBK）打开，中文列全乱码。
- **读回注意**：用 `encoding="utf-8"` 读会得到首列带 `\ufeff` 的表头（如
  `"\ufeffFBillNo"`）。用 `encoding="utf-8-sig"` 读会自动吃掉它。

### 4.2 公式前缀转义（文本单元格会被加 `'`）

**只对 `str` 生效**：若去掉前导空白后以 `=` `+` `-` `@` `\t` `\r` 开头，服务端会在
值前加一个单引号 `'`。

```text
客户名 "-测试客户"   →  CSV 里是  '-测试客户
```

- **为什么**：业务字段（客户名、摘要）由外部人员填写，CSV 的第一消费者是 Excel，
  不加转义就是「打开文件即执行任意公式」。
- **数字不受影响**：负数 `-5` 是 `int`/`float` 时原样输出，不会被加 `'`；
  只有**字符串**形态的 `"-5"` 才会被转义。
- **读回注意**：做数值比较 / 字符串相等时，先剥掉可能的前导 `'`，或直接改用
  `ndjson`（`format="ndjson"` 无任何单元格转义）。

> **想避开这两个问题就用 ndjson**：`query_bill_to_file` 默认就是 ndjson，只有
> 明确需要交给 Excel / 人工看时才选 csv。
