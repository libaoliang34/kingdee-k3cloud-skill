# Cross-form Material Attribute Lookup

> **Scope.** The *workflow* below (bill form → material numbers → `BD_MATERIAL` → join
> back) is universal. The concrete custom field names (`F_BGP_Text_bcn*`) and the
> file sizes quoted are from one deployment — resolve your own keys with
> `query_metadata("BD_MATERIAL")` first, and treat the shell snippets as a fallback for
> when the export file is too large to process in memory.

When a query needs material attributes (category levels, specifications, custom fields)
that exist on **BD_MATERIAL** but the primary data is on a bill form like **SAL_SaleOrder**
— the bill form does NOT expose BD_MATERIAL's custom fields.

This document covers the standard workflow to bridge that gap.

---

## Scenario: Sales Order → Material Category Hierarchy

User asks for 一级分类 / 二级分类 / 三级分类 / 四级分类 from sales order data.
The fields (`F_BGP_Text_bcn`, `F_BGP_Text_bcn2`, `F_BGP_Text_bcn3`, `F_BGP_Text_bcn4`)
are **only on BD_MATERIAL**. SAL_SaleOrder entries have `FMaterialId.FNumber` but
not the category hierarchy.

### Procedure

1. **Extract unique material numbers** from the source bill form.
   - Use `query_bill_range` (date-sharded for spans > 1 month) with `field_keys` =
     `FMaterialId.FNumber` to export all rows to files.
   - Shard by quarter to avoid the 300s timeout (each quarter is ~350K-400K rows).
   - For monthly queries under 5000 estimated rows, `query_bill_all(max_rows=20000)` works.

2. **Deduplicate material numbers** in shell.
   ```bash
   # From multiple quarterly ndjson files, extract unique material numbers
   grep -oP '"FMaterialId\.FNumber":\s*"[^"]*"' q1.ndjson q2.ndjson q3.ndjson q4.ndjson | \
       grep -oP '"[^"]*"$' | \
       sort -u > all_material_numbers.txt
   ```

3. **Query BD_MATERIAL** for the category fields, exporting all to a file.
   ```
   query_bill_to_file(
       form_id="BD_MATERIAL",
       field_keys="FNumber,FName,F_BGP_Text_bcn,F_BGP_Text_bcn2,F_BGP_Text_bcn3,F_BGP_Text_bcn4",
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
           cat_map[num] = (row.get('F_BGP_Text_bcn', ''),
                           row.get('F_BGP_Text_bcn2', ''),
                           row.get('F_BGP_Text_bcn3', ''),
                           row.get('F_BGP_Text_bcn4', ''))
   # Now cat_map has {material_number: (level1, level2, level3, level4)}
   # Join with sales data in code or present the deduplicated categories
   "
   ```

5. **Join and aggregate** in code: load material numbers from sales + cat_map from step 4
   to enrich each sales row, then aggregate as needed (dedup by 四级分类, group by levels, etc.).

### Pitfalls

- **Custom fields on BD_MATERIAL are NOT on SAL_SaleOrder.** Always verify with
  `query_metadata("SAL_SaleOrder")` first. If the field key is absent from the entry
  entity, it's on the material form — use the cross-form workflow above.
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
