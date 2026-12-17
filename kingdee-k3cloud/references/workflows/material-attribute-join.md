# 跨表取物料属性（两阶段回查）

> **本文件负责：** 当单据上没有直接关联物料属性时，怎么用「单据 → 物料编号 →
> `BD_MATERIAL` → 回连」的两阶段流程把属性补回来，以及这样做的代价与陷阱。
>
> **本文件不负责：** 分类字段名与过滤语法（→ `references/rules/sales-business-rules.md` §六、
> `references/shared/filter-string-forms.md`）、字段是否存在（→ `references/shared/field-reference.md`）、
> 账套内的物料编码分段（→ `references/workflows/material-code-segments.md`）。
>
> **先读这条：多数情况下你不需要本文的两阶段流程。**
>
> 单据明细行上可以通过 `FMaterialId.<属性字段>` **直接取值并过滤**物料的自定义属性，
> 包括四级分类（`FMaterialId.F_BGP_TEXT_BCN` / `_BCN2` / `_BCN3` / `_BCN4`）。
> 已在 `SAL_SaleOrder` / `SAL_RETURNNOTICE` / `BGP_ReturnNotice` / `SAL_OUTSTOCK` /
> `PUR_PurchaseOrder` 上实测通过（2026-12-06）。见 `references/rules/sales-business-rules.md` §6.2 第四步。
>
> **先试直接过滤；只有在它因 ERP 未关联而报「字段不存在」时，才用本文的两阶段兜底。**
>
> **Scope.** The two-stage *workflow* below is universal (bill form → material numbers →
> `BD_MATERIAL` → join back). The concrete custom field names (`F_BGP_TEXT_BCN*`) and the
> file sizes quoted are from one deployment — resolve your own keys with
> `query_metadata("BD_MATERIAL")` first, and treat the shell snippets as a fallback for
> when the export file is too large to process in memory.

## When the two-stage workflow is actually needed

Use it only for the cases direct filtering cannot cover:

- 单据上确实没有关联该分类（`query_bill_json` 直接写 `FMaterialId.F_BGP_TEXT_BCN4`
  返回 500「字段不存在」）—— ERP 端需要先做关联；
- 要取的是**物料上其他未被关联的自定义属性**（如仅在 `BD_MATERIAL` 维护的字段）；
- 需要「先按分类算出物料集合，再用它做其他单据的交叉统计」这类跨表口径分析。

---

## Scenario: 物料属性不在单据上时的两阶段回退

User asks for 一级分类 / 二级分类 / 三级分类 / 四级分类 from a bill form's data,
and the form has no associated classification fields.

The fields live on `BD_MATERIAL`。**注意这里是查 `BD_MATERIAL` 表单本身**，
字段直接写在 `field_keys` / `filter_string` 里，**不加 `FMaterialId.` 前缀**：

| 级别 | 查 `BD_MATERIAL` 时写 | 元数据 `Key` |
|---|---|---|
| 一级分类 | `F_BGP_TEXT_BCN` | `F_BGP_Text_bcn` |
| 二级分类 | `F_BGP_TEXT_BCN2` | `F_BGP_Text_bcn2` |
| 三级分类 | `F_BGP_TEXT_BCN3` | `F_BGP_Text_bcn3` |
| 四级分类 | `F_BGP_TEXT_BCN4` | `F_BGP_Text_bcn4` |

> 🔴 **两种上下文，两种写法，不要混淆：**
>
> | 查询对象 | 写法 |
> |---|---|
> | 单据明细（`SAL_SaleOrder` 等） | **必须** `FMaterialId.F_BGP_TEXT_BCN*` |
> | 物料主数据（`BD_MATERIAL`） | 直接 `F_BGP_TEXT_BCN*`（表单本身就是物料表） |
>
> 在单据上**禁止**用裸名——裸名会依赖隐式关联，见 `references/shared/filter-string-forms.md` §五。
>
> 三级分类在两处都写 `F_BGP_TEXT_BCN3`。`F_BGP_TEXT_BCN_S0H3` 只是库表物理列名，
> 除调试 SQL 外不要使用。

### Procedure

1. **Extract unique material numbers** from the source bill form.
   - Use `query_bill_to_file` with `field_keys="FMaterialId.FNumber"` — one call for the
     whole date range; the server pages internally. Do **not** shard by quarter/month.
   - Only if it returns a real 300s timeout, fall back to `query_bill_range` with the
     business filter in `extra_filter` (it has no `filter_string` parameter).
   - For monthly queries under a few thousand estimated rows, `query_bill_all(max_rows=20000)`
     works too.

2. **Deduplicate material numbers** in shell.
   ```bash
   # From multiple quarterly ndjson files, extract unique material numbers
   grep -oP '"FMaterialId\.FNumber":\s*"[^"]*"' q1.ndjson q2.ndjson q3.ndjson q4.ndjson | \
       grep -oP '"[^"]*"$' | \
       sort -u > all_material_numbers.txt
   ```

3. **Query BD_MATERIAL** for the category fields, exporting all to a file.
   （这里是查 `BD_MATERIAL` 表单本身，所以**不加** `FMaterialId.` 前缀）
   ```
   query_bill_to_file(
       form_id="BD_MATERIAL",
       field_keys="FNumber,FName,F_BGP_TEXT_BCN,F_BGP_TEXT_BCN2,F_BGP_TEXT_BCN3,F_BGP_TEXT_BCN4",
       output_path="materials_with_4level.ndjson"
   )
   ```

4. **Filter material file** using shell `grep -F -f` (much faster than Python json loop
   for 90MB+ files and 50K+ material numbers):
   ```bash
   # Build exact-match patterns for grep
   python3 -c "
   import re
   with open('all_material_numbers.txt') as f:
       nums = re.findall(r'\"([^\"]*)\"', f.read())  # strip quotes from JSON extraction
   with open('grep_patterns.txt', 'w') as f:
       for n in nums:
           f.write('\"FNumber\": \"' + n + '\"' + '\n')
   "
   # Filter and join
   grep -F -f grep_patterns.txt materials_with_4level.ndjson | python3 -c "
   import sys, json
   cat_map = {}
   for line in sys.stdin:
       row = json.loads(line.strip())
       num = row.get('FNumber', '')
       if num not in cat_map:
           cat_map[num] = (row.get('F_BGP_TEXT_BCN', ''),
                           row.get('F_BGP_TEXT_BCN2', ''),
                           row.get('F_BGP_TEXT_BCN3', ''),
                           row.get('F_BGP_TEXT_BCN4', ''))
   # Now cat_map has {material_number: (level1, level2, level3, level4)}
   # Join with sales data in code or present the deduplicated categories
   "
   ```

5. **Join and aggregate** in code: load material numbers from sales + cat_map from step 4
   to enrich each sales row, then aggregate as needed (dedup by 四级分类, group by levels, etc.).

### Pitfalls

- **先别默认两阶段。** 单据上是否已关联，用一次 `query_bill_json` 写
  `FMaterialId.F_BGP_TEXT_BCN4` 就能判定：返回数据或空字符串 = 已关联；
  500「字段不存在」= 未关联，才走本文流程。
- **已关联时的过滤必须用字符串形式的 `FilterString`。** 数组
  （`[{FieldName,Compare,...}]`）形式不展开自定义引用属性，会报
  「参数FilterString，第N行字段...不存在!」。详见 `references/shared/filter-string-forms.md`。
- **单据上用 `FMaterialId.` 前缀，`BD_MATERIAL` 上用裸名。** 这是两个不同的查询
  上下文。在单据上写裸名 `F_BGP_TEXT_BCN*` 会依赖隐式关联，`FieldKeys` 一变就失效
  （见 `references/shared/filter-string-forms.md` §五）。
- **`F_BGP_TEXT_BCN_S0H3` 是库表物理列名，不是查询用的名字。** 元数据里它的 `Key`
  是 `F_BGP_Text_bcn3`，写进 `field_keys` / `filter_string` 一律用 `F_BGP_TEXT_BCN3`。
- **grep -oP preserves JSON quotes.** When extracting values from `"FMaterialId.FNumber": "4.001.006.0001.0057"`,
  the extracted string is `"4.001.006.0001.0057"` (with quotes). Must strip them before
  matching against BD_MATERIAL where `FNumber` has no surrounding quotes.
- **grep -F does exact substring matching**, not regex. If material numbers are prefixes of each other
  (e.g. `1.001.001` vs `1.001.001.0001.0057`), this is safe because the grep pattern
  includes the full `\"FNumber\": \"X.X.X.X.X\"` context, so no false matches occur.
- **Python json.loads per-line on 90MB+ files is slow.** Use `grep -F -f` for the initial
  filter pass, then only parse the matched lines (typically 10-20% of the file).

### Alternative: query_bill_json with IN clause

For smaller datasets (< 500 materials), you can batch-query BD_MATERIAL with IN clauses:

```
# Split material numbers into batches of ~300 (IN clause limit)
# Then query:
filter_string="FNumber in ('4.001.001.0001.0001','4.001.001.0001.0002',...)"
```

This avoids the grep+file approach but is impractical for > 500 materials.
