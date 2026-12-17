# 大数据量查询策略（跨度 → 工具 → 完整性校验）

> **本文件负责：** 按时间跨度选哪个工具、`page_size` / `max_rows` / `chunk` 怎么设、
> 以及**导出后拿什么判据确认数据完整**。
>
> **本文件不负责：** 返回值具体形状（→ `references/shared/mcp-result-contract.md`）、字段名
> （→ `references/shared/field-reference.md`）、业务口径（→ `references/rules/sales-business-rules.md`）。

---

## 一、唯一原则

**按跨度选工具，不按跨度拆查询。** 一个单据 + 一个时间范围 = 一次调用。

**时间跨度不是拆查询的理由**，只有"真的返回超时"才是。

---

## 二、跨度 → 工具

| 跨度 | 工具 | 说明 |
|---|---|---|
| 单日 | `query_bill_all(max_rows=20000)` | 自动翻页。`max_rows=2000` 太小：单日销售/出库明细实测 2,232 / 4,301 行，2000 会静默截断成 `exhausted: false`。 |
| **单周 / 单月 / 跨季 / 跨年，且要聚合** | **`query_bill_range(chunk="week")`**（落盘或内联） | **汇总类查询的唯一首选**。见 §三。 |
| 单周 / 单月 / 跨季，只列明细不聚合 | `query_bill_to_file` | 见 §三.2 的用途界定。 |
| 不确定量级 | `count_bill` → 按 `estimated_rows` 与 `is_exact` 分支 | |
| 取任意表单总行数 | `count_bill(form_id, filter_string, key_field=...)` | `key_field` 默认 `FID`（单据类）；`BD_MATERIAL` 传 `FMATERIALID`，`BD_Customer` 传 `FCUSTID`，否则报 `元数据中标识为FID的字段不存在`。 |
| `query_bill_range` 也真超时 | 缩小 `chunk` 至 `day`（再不行逐片拆日期） | 极少见。单片超 500K 行时必然如此。 |

---

## 三、选型细则

### 3.1 汇总类查询一律用 `query_bill_range`

净销售、按物料/客户/部门分组、月度汇总——这些场景**行数大且聚合结果直接依赖每行
数据**，用 `query_bill_range(chunk="week")` 按日期分片：

- 片与片**日期不相交**，同一单据不会跨片出现 → 片间不需要去重；
- 服务端**没有任何默认排序**（`OrderString` 恒为空），翻页靠 `StartRow` + `Limit`。

> ✅ **为什么 range 比 to_file 可靠**：日期分片让片与片**不相交**——同一张单据不会
> 一半落在这一片、一半落在下一片，所以片间既不会重复也不会漏。`query_bill_to_file`
> 是整段一条序列 `StartRow` 翻页，没有排序时一旦出现跨页错位，**漏掉的行事后无法
> 恢复**（去重只能修"重复"）。
>
> ⚠️ **剩余风险：片内没有 `ORDER BY`。** `query_bill_range` 每片仍是
> `StartRow` + `Limit` 翻页，服务端不保证同值行的跨页顺序。极端情况下某一行可能
> 在相邻两页各出现一次、或整行被跳过。这个风险与 `page_size` 大小无**因果**关系
> （v1.9.0 已修正"短页误判终止"，偏移按实得行数推进），所以不能靠调 `page_size`
> 消除。
>
> 对策按代价从低到高：
>
> 1. **导出后按 `references/shared/mcp-result-contract.md` §三 的判据做校验**（最实用）；
> 2. 与 `references/shared/account-facts.md` 的**定案基线**对账（行数 / 单数 / 数量 / 金额 / SKU 数）；
> 3. 需要严格有序时，在代码里按 `FBillNo` + 行内容排序后再比对。

```python
result = query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FSaleOrgId.FNumber,FMaterialId.FNumber,FMaterialId.FName,FQty,FAllAmount_LC,FAmount_LC,FTaxAmount_LC",
    date_field="FDate",
    date_from="2026-01-01",
    date_to="2026-04-01",
    chunk="week",
    extra_filter="FDocumentStatus = 'C' AND FSaleOrgId.FNumber IN ('10','10.01') "
                 "AND FMaterialId.F_BGP_TEXT_BCN4 = 'A1UL' AND F_BGP_COMBO <> '2'",
    output_path="sale_a1ul_2026Q1.ndjson",
)
```

**入参要点：**

- 业务过滤写进 **`extra_filter`**（不是 `filter_string`）；服务端以
  `(extra_filter) AND <日期条件>` 拼接。
- `output_path` 只填**纯文件名**（见 `references/workflows/export-and-pivot-workflow.md` Step 0）。
- `query_bill_range` **没有** `format` / `order_string` / `max_rows` 参数；落盘永远是
  ndjson，行数上限是服务端硬编码的 **500,000 / 片**。
- 留空 `output_path` = 内联返回，此时受 20,000 行/片、50,000 行总量、400 片三道闸门
  约束（见 `references/shared/mcp-result-contract.md` §一），超了就是**数据不完整**。
- **内联数据写入 spillover 文件后有 2 MB 硬上限**：超过即被截断，读取时 `json.loads` 抛
  `Invalid control character` 或解析失败。当 `count_bill` 预估行数 × 每行字段数 × 字符数
  超过 2 MB（**本账套实测 6,500 行销售订单明细即可触及**）时，必须传 `output_path` 落盘，
  不要赌内联能完整返回。

### 3.2 `query_bill_to_file` 的正当用途

`query_bill_to_file` 同样是 `StartRow` 翻页且**没有排序参数**，因此：

| 用它 | 不要用它 |
|---|---|
| 导出**明细列表**给用户下载（不聚合，错了用户能看出来） | 汇总 / 分组 / 排名 / 月度汇总 |
| 逐单**对账**（比对逐单金额，单内行少一行会立刻暴露） | 任何"行数少几行也算不出错"的场景 |
| 需要 **`format="csv"`**（`query_bill_range` 只出 ndjson） | 需要跨片合并后求和的场景 |

**`max_rows` 陷阱**：默认 **500,000**（不是 50,000）。传 `max_rows=50000` 会在 5 万行
静默截断**且仍报成功**（响应没有 truncated 标记），总额可低 200–300%。
**省略它**或显式写 `500000`。该参数只约束**这一次调用**。

### 3.3 服务端机制事实（与部署无关，任何实例都成立）

- **服务端单请求有约 1 万行的硬顶。** 所以任一页返回的行数可能**少于** `page_size`
  却仍不是最后一页。**不要用"短页 = 取完"自行判断**——服务端 `iter_pages` 已改用
  「**空页**才终止」并按住实得行数推进偏移。自己写翻页循环时必须照做，否则 25 000
  行的表只拿到 10 000 行，而 `exhausted` 还会报 `true`。
- **`count_bill` 不再有 5000 行上限**（第一段请求 `TopRowCount=0` + `Limit=0`）。一个
  单据 + 一组过滤 = 一次调用。
- **`is_exact` 的含义是"没有更多行"，不是"没到某个上限"。** 服务端在取到 N 行后，
  额外从 `StartRow=N` 探 1 行：**取不到才是 `is_exact: true`**。
  所以 `is_exact: false` 表示**实际行数 > `estimated_rows`**（值偏小），补救方式是
  缩小过滤条件，绝不按月分片累加。
- **展开行膨胀**：过滤串含表体字段时，`count_bill` 的基数行数 × 行/单 = 实际导出
  行数。规划容量用放大后的估算，不要用 `estimated_rows` 直接当导出行数。
- **`query_bill_to_file` / `query_bill_range` 都没有 `order_string` 参数。**
  签名里只有 `form_id, field_keys, filter_string, output_path, format, page_size,
  max_rows`（`range` 则是 `extra_filter` + 日期三参）。想让结果有序，只能取回后
  在代码里排。
- **调大 `page_size` 不会消除分页。** 即使 `page_size` 大于总行数，服务端也不会单次
  取完，`StartRow` 仍会推进。别指望「一次请求 = 无 OFFSET」这条出路。
- **`FSeq` 类分录序号在多数部署取不到**（写进 `field_keys` 报
  `元数据中标识为X的字段不存在`，并让落盘退化成 `row_count: 0`）。因此「主键 +
  分录序号」这种去重键往往不可用，去重只能按整行内容列。

> 以上是**服务端行为**，不是某个部署的数据特征 —— 所以它们在这里，不在
> `references/shared/account-facts.md`。实例笔记只记「本部署数值」（基线、ID 大小写、字典）。

---

## 四、完整性校验（导出后必须做）

导出只是第一步，**没有校验的导出等于没有导出**。

### 4.1 判据唯一来源

**完整判据（按过滤串是否含表体字段分流）见 `references/shared/mcp-result-contract.md` §三**，本节
不复制。只强调一句：

> ⚠️ **纯表头过滤时写「`row_count` 必须等于 `count_bill`」是错的** —— 导出是明细
> 展开行，必然数倍于表头数。这是本技能最容易写反的一条判据。

### 4.2 汇总类查询的定案对账

行数对得上仍可能数量对不上（重复行与漏行互相抵消）。所以汇总类查询还要：

1. 与该部署的**基线**逐项核对（行数 / 单数 / 数量 / 金额 / SKU 数）；
2. 基线在 `references/shared/account-facts.md`，且**带导出日期**；
3. 对不上时的排查顺序：**先按 ERP 侧回改解释 → 再查过滤条件 → 最后才怀疑翻页错位**。

### 4.3 超时不等于失败

`MCP call timed out after 300.0s` 时服务端很可能已把文件写完。先 `ls -la` 导出目录核对
mtime 与大小，完整就直接用，不要盲目重跑（全量导出一次要几分钟）。

---

## 五、代码侧约束

- **`execute_code` 只有 stdlib**（无 `pandas` / `numpy`）：用 `json` + `csv` +
  `collections.defaultdict` 手写 group-by。
- 需要 `pandas` 时用 `terminal` 跑已落盘的 `.py` 脚本（heredoc 可能被拦）。
- **`scripts/read_mcp_result.py` 是 CLI 脚本**，用 `terminal` 调用，不要 import。
- **`csv.DictWriter` 的合计行键名必须与 `fieldnames` 逐字一致**（把
  `净单价(元/片)` 写成 `净单价(元)/片` 会抛 `ValueError`，整次写盘作废）。
  写合计行时用 `dict.fromkeys(COLS, "")` 打底再逐列赋值，不要手敲中文括号键名。
- 聚合时**行级字段直接求和**（`FAllAmount_LC` / `FAmount_LC` / `FTaxAmount_LC` / `FQty`），
  只有表头级字段（`FBill*` 前缀）才按 `FBillNo` 去重——两套字段名见
  `references/shared/field-reference.md` §十三。
