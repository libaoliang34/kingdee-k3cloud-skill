# 导出 + 透视分析工作流（销售订单）

> **本文件负责：** 「把销售订单导成文件 + 做透视汇总 + 要 Excel 时怎么转」这一套
> 确定性配方：选哪个落盘工具、csv 还是 ndjson、29 列表头怎么改、透视版式怎么排。
>
> **本文件不负责：** 跨度选型与完整性校验（→ `references/shared/large-query-strategy.md`、
> `references/shared/mcp-result-contract.md`）、29 列的字段名定义（→ `references/shared/field-reference.md`）、
> 文件交付与 `MEDIA:`（→ `references/shared/delivery-rules.md`）。

用户经常一口气提三件事：把一段时间的销售订单按默认 29 列导成文件，然后像 Excel
数据透视图那样按 存货类别 × 销售部门 汇总 数量。本文是确定性配方：用哪个工具落盘、
透视需要哪些列、以及如何在不打开 Excel 的情况下复现
（行=存货类别, 列=销售部门, 值=求和:数量, 带分类汇总行）。

## Step 0 — 导出目录不是你随便挑的

`query_bill_to_file` / `query_bill_range` 传了 `output_path` 时，文件写在 **MCP server
所在主机**上，且**只接受纯文件名**（`orders.ndjson`）。服务端不接受任何目录成分：

- `/tmp/orders.ndjson`、`exports/orders.ndjson`、`C:\\tmp\\orders.ndjson` 一律返回
  `导出参数非法`；
- 落点由服务端决定：配置了 `KD_EXPORT_DIR` 就写该目录，**未配置则写本实例私有临时
  目录**（`kingdee-export-*`）。导出功能不会因 `KD_EXPORT_DIR` 缺失而关闭，只是位置
  变成不可预期的临时目录；
- 同名文件**不会被覆盖**，重名要换一个文件名。

因为文件在 **server 主机**上，Agent 与服务端不在同一台机器时无法直接读取：向运维
要向 `KD_EXPORT_DIR` 的路径，或让他们把文件取回来。

## Step 1 — 导出 29 列网格

- `field_keys`：用 [`references/shared/field-reference.md`](`references/shared/field-reference.md`)
  §「销售订单默认 29 列网格」里那串可直接粘贴的 29 列，**原样使用**。不要"为了效率"裁剪：
  用户口径是"问销售订单且未指定字段时返回这一整套网格"。
- 工具选择（与 `references/shared/large-query-strategy.md` 一致，本文件只看交付需求）：
  - **要 csv 交付 → `query_bill_to_file(format="csv")`**。这是它最主要的正当用途：
    导原始明细给用户看，不聚合。跨度一个月、一个季度还是一整年都是**一次调用，
    不按时间拆片**。
  - **透视/汇总（Step 3）→ `query_bill_range(chunk="week")`**，汇总类查询不要用
    `query_bill_to_file`（**必须传 `order_string`**，否则翻页可能重行漏行）。它只写 ndjson，把文件取回本地
    再转 csv。
  - 业务过滤：`query_bill_to_file` 用 `filter_string`；`query_bill_range` 只能用
    `extra_filter`（没有 `filter_string` 参数，传错条件会被静默忽略）。
- `format`：只有 `query_bill_to_file` 支持 `format="csv"`；`query_bill_range`
  **没有 `format` 参数**，永远写 ndjson。
- `filter_string`：半开区间 + 大写 `AND` —
  `FDate >= '2026-10-01' AND FDate < '2026-11-01'`。
  先跟用户确认口径（自然月 vs 最近 30 天）再定日期。
- 返回 `{"path", "row_count", "bytes", "format"}`。把 `row_count` 回报给用户；
  `row_count == 0` 可能是"过滤条件没命中"，也可能是 `field_keys` 拼错导致静默丢数据，
  先核对键名再下结论。

## Step 2 — 把表头重命名成用户口径

CSV 表头是 `FBillTypeID.FName,FBillNo,...` —— 对 API 正确，对人不可读。把第 1 行改写成
29 个中文列名，顺序保持不变（即 `references/shared/field-reference.md` 映射表的"用户口径"列顺序）。
交付物里**不要**留下原始字段名当表头。

## Step 3 — 透视：行=存货类别, 列=销售部门, 值=求和:数量

这是 Excel 数据透视图的常见版式：外层按存货类别分组，组内列出各销售部门的
求和项:数量，每组后跟一行 `<类别> 汇总`，最后加总计行。两个口径决定数字对不对：

- **按表体行求和，不做单据去重。** `FQty` 和存货类别都是表体字段
  （`FSaleOrderEntry`）：一行 = 一个明细行。按 `FBillNo` 去重的规则**仅适用于表头
  金额字段**（`FBill*` 前缀），绝不能套到 数量 上。行级金额字段（`FAllAmount_LC` /
  `FAmount_LC` / `FTaxAmount_LC`）也是直接求和，见 `references/shared/field-reference.md` §十三。
- **分组键：** 存货类别 = `FMaterialId.FCategoryID`（本身已返回分类显示名），
  销售部门 = `FSaleDeptId.FName`。部门为空是数据的一部分：像 Excel 那样保留成
  `(空白)` 分组，不要把这些行丢掉。

用标准库聚合即可（不需要 pandas）：

```python
import csv
from collections import defaultdict

totals = defaultdict(float)          # (存货类别, 销售部门) -> 数量
with open(src, encoding="utf-8") as f:
    for row in csv.DictReader(f):
        qty = float(row["数量"] or 0)
        totals[(row["存货类别"] or "(空白)", row["销售部门"] or "(空白)")] += qty
```

输出顺序：类别按各自汇总值降序（与 Excel 默认排序一致），类别内部的部门同样降序，
每组后跟汇总行，最后总计。汇报时把口径写在表旁边：日期范围、行数、
"按表体行、未去重"、是否过滤了单据状态。

## Step 4 — 要求 Excel 时交付真正的工作簿

MCP 工具**只能写 `csv` / `ndjson`**，没有 `.xlsx` 导出。"写入 excel"的实际做法是：
先导出 CSV，再用 `openpyxl` 在本地生成工作簿。一个文件三张表：

1. `销售订单明细` — 重命名后的 29 列网格，冻结表头，开启自动筛选。
2. `透视表` — 按截图版式渲染成普通行：
   `A=存货类别, B=销售部门, C=求和项:数量`，汇总行加粗并在 A 列标 `<类别> 汇总`，
   最后一行总计。
3. （可选）`交叉表` — 类别 × 部门矩阵，仅在用户明确要矩阵视图时生成；
   默认用上面的分组列表，因为它和用户的示例一致。

`openpyxl` 无法在无头环境生成**真正的 Excel 透视表对象**；渲染出来的 `透视表` 工作表
是等价替代——用一句话说明这一点，不要暗示嵌入了可交互的透视表。
只要 CSV 时，把透视结果写成同级目录下的第二个 `.csv`。

## 口径对照 — 用户怎么说 vs 该跑什么

| 用户说 | 执行 |
|---|---|
| 写入 csv / 导出 csv | Step 1（`format="csv"`）+ Step 2，交付文件路径 |
| 写入 excel / xlsx | Step 1 + Step 2 + Step 4（openpyxl 工作簿） |
| 透视图 / 透视表 / 按 X 分析 Y | Step 3，默认版式：行=第一个维度, 列=第二个维度, 值=求和:数量 |
| 汇总 / 合计 / 排名 | 只跑 Step 3，不要倒 29 列原始数据 |
