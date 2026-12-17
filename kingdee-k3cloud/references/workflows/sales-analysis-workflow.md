# 销售分析工作流

> **本文件负责：** 按客户 / 业务员 / 产品 / 期间对比这四个分析维度的查询组合与
> 输出形态。
>
> **本文件不负责：** 销售口径（→ `references/rules/sales-business-rules.md`）、跨度选型与完整性校验
> （→ `references/shared/large-query-strategy.md`、`references/shared/mcp-result-contract.md`）、周报/月报模板
> （→ `references/workflows/periodic-report-workflow.md`）。

按客户、业务员、产品等维度对销售数据进行多角度分析的标准流程。

> 所有字段均经 MCP 实测验证。金额一律**三项一组**：价税合计 `FAllAmount_LC`、不含税
> `FAmount_LC`、税额 `FTaxAmount_LC`，均为**本位币·行级**，**直接求和**即可；不要用
> 原币 `FAllAmount` / `FAmount` / `FEntryTaxAmount`（口径见
> `references/rules/sales-business-rules.md` §2.2）。只有表头级字段（`FBill*` 前缀）才需要按 `FBillNo`
> 去重，两套字段名见 `references/shared/field-reference.md` §十三。

---

## 一、通用查询模板

所有销售分析的基础查询：

```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FSaleDeptId.FName,FAllAmount_LC,FAmount_LC,FTaxAmount_LC,FMaterialId.FName,FQty,FDocumentStatus,FCloseStatus",
  filter_string="FDate >= '起始日期' AND FDate < '结束日期' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

> 加 `FDocumentStatus = 'C'` 只统计已审核订单，避免草稿和待审核干扰金额统计。

---

## 二、按客户分析

### 目标
Top N 客户排名、客户销售额分布

### 步骤一：获取客户编号
如果用户给出的是客户名称（如"XX公司"），先用 `BD_Customer` 查 FNumber：
```
query_bill_json(
  form_id="BD_Customer",
  field_keys="FName,FNumber",
  filter_string="FName like '%XX公司%'",
  top_count=10
)
```
得到编号如 `EB.CUST04.01.0000001`。

> ⚠️ **不要用 `FCustId.FName like '%…%'` 直接过滤销售订单** — 嵌套引用的 `like` 可能因 scope 返回 0 行且不报错。先用客户表拿到 FNumber，用等号过滤，可靠。

### 步骤二：按客户查询订单
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FAllAmount_LC,FAmount_LC,FTaxAmount_LC",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FCustId.FNumber = 'EB.CUST04.01.0000001' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FBillNo 分组，每组三项金额分别求和 = 订单额（价税合计 / 不含税 / 税额）
2. 按 FCustId.FName 再次分组，汇总每个客户的订单额与订单数
3. 按金额降序排列（默认按价税合计），输出 Top N；三项金额同表或同列组

> 排名用哪个金额要跟用户确认：销售口默认价税合计，财务口默认不含税。
> 三个金额都算出来后再排序，避免被追问时重跑。

### 全客户月度 Top-N（大数据量，落盘版）

不限定单个客户、统计整月所有客户排名时（单月可达 2 万单 / 6 万行），按下面顺序做：

1. `count_bill` 按周（忙月按 4~5 天）分片拿**精确**表头单数——注意过滤串全是表头字段时
   数的是单据数，不是明细行数（核对式见 `references/shared/account-facts.md` 第 1 条）。
2. 每个时间片一次 `query_bill_to_file`（`max_rows` 省略用默认 500,000），
   `field_keys="FBillNo,FDate,FCustId.FNumber,FCustId.FName,FQty,FAllAmount_LC,FAmount_LC,FTaxAmount_LC,FSaleOrgId.FNumber"`。
3. **合并全部分片后再排名**——按片单独取 Top-N 会漏跨片客户。
4. 分组键用 `FCustId.FNumber`（编码为主键、名称为辅），三项金额行级直加，
   订单数按 `FBillNo` 去重；结果核对：文件去重 `FBillNo` == 各片 `count_bill` 之和。

### 推荐输出
```
📊 2026年2月客户销售排名（已审核订单）

| 排名 | 客户 | 订单数 | 价税合计 | 不含税 | 税额 |
|------|------|--------|----------|--------|------|
| 1 | XX客户 | 15 | ¥128,000 | ¥113,274 | ¥14,726 |
| 2 | YY客户 | 8 | ¥85,000 | ¥75,221 | ¥9,779 |
| ... | ... | ... | ... | ... | ... |
合计：XX 个客户，YY 笔订单，价税合计 ¥ZZ / 不含税 ¥ZZ′ / 税额 ¥ZZ″
```

> 排名默认按价税合计降序。若用户是财务口径，改用不含税排序并把不含税放第一列，
> 但要保留三列——只给一个数字会被另一侧的人质疑。

---

## 三、按业务员分析

### 查询
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FSalerId.FName,FSaleDeptId.FName,FAllAmount_LC,FAmount_LC,FTaxAmount_LC",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 三项金额分别**直接求和**（均为行级）；订单数按 `FBillNo` 去重
2. 按 FSalerId.FName 分组，统计每人的订单数和金额（价税合计 / 不含税 / 税额）
3. 可同时按 FSaleDeptId.FName 做部门级汇总

### 推荐输出
```
📊 2026年2月业务员业绩排名

| 排名 | 业务员 | 部门 | 订单数 | 价税合计 | 不含税 | 税额 |
|------|--------|------|--------|----------|--------|------|
| 1 | 业务员A | 销售部 | 42 | ¥168,000 | ¥148,673 | ¥19,327 |
| 2 | 业务员B | 销售部 | 38 | ¥145,000 | ¥128,319 | ¥16,681 |
```

---

## 四、按产品分析

### 查询
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FMaterialId.FName,FQty,FAllAmount_LC,FAmount_LC,FTaxAmount_LC",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FMaterialId.FName 分组（每行是独立的产品明细，直接按行汇总）
2. 统计每种产品的总数量（FQty 之和）和三项金额各自之和
3. 按金额或数量降序排列

### ⚠️ 金额三项在产品分析中的一致性
产品/客户/业务员三个维度用的都是同一组行级字段（`FAllAmount_LC` / `FAmount_LC` /
`FTaxAmount_LC`），均**直接分组求和**，任何维度都不按 `FBillNo` 去重。
只有**订单数**这个指标才按 `FBillNo` 去重。字段层次见 `references/shared/field-reference.md` §十三。

---

## 五、期间对比分析

### 环比（本月 vs 上月）

分两次查询，分别统计后对比：

```
# 本月
filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'"

# 上月
filter_string="FDate >= '2026-01-01' AND FDate < '2026-02-01' AND FDocumentStatus = 'C'"
```

### 同比（本月 vs 去年同月）

```
# 本月
filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'"

# 去年同月
filter_string="FDate >= '2025-02-01' AND FDate < '2025-03-01' AND FDocumentStatus = 'C'"
```

### 对比计算
- **环比增长率** = (本期 - 上期) / 上期 × 100%
- **同比增长率** = (本期 - 去年同期) / 去年同期 × 100%

### 推荐输出
```
📊 2026年2月销售对比分析

| 指标 | 本月 | 上月 | 环比 | 去年同月 | 同比 |
|------|------|------|------|----------|------|
| 订单数 | 120 | 98 | +22.4% | 85 | +41.2% |
| 价税合计 | ¥580,000 | ¥450,000 | +28.9% | ¥380,000 | +52.6% |
| 不含税 | ¥513,274 | ¥398,230 | +28.9% | ¥336,283 | +52.6% |
| 税额 | ¥66,726 | ¥51,770 | +28.9% | ¥43,717 | +52.6% |
| 客户数 | 45 | 38 | +18.4% | 32 | +40.6% |
```

> 三项金额的环比/同比数字应一致（税率不变时），不一致就说明某一项取错了字段。
> 用 `价税合计 = 不含税 + 税额` 循环校验每一期。

---

## 六、排除规则

- **内部采购单**：如有内部调拨/自购客户，追加过滤条件 `AND FCustId.FName not like '%内部客户关键词%'`（替换为实际的内部客户名称特征）
- **未审核单据**：始终加 `FDocumentStatus = 'C'` 仅统计已审核
- **关闭状态**：如只统计有效订单，追加 `AND FCloseStatus = 'A'`（未关闭）

---

## 六之二、分析结论出袋前的金额核对（必做）

排名/分组/对比类分析天然会汇总金额，所以**每份分析结果都要过
`references/shared/mcp-result-contract.md` §3.4 的三道校验**：

1. 逐行 `价税合计 = 不含税 + 税额`；
2. 汇总 `Σ价税 = Σ不含税 + Σ税额`；
3. 三项在同一批行上求和。

典型陷阱：按客户排名时只导出了 `FAllAmount_LC`，事后再单独查一次不含税——
两次查询的行集可能不同（日期边界、状态过滤不一致），汇总等式就不成立。
**三项必须在同一次 `field_keys` 里一起取。**

核对结果写进「执行情况」：`金额核对：单行 N/N 通过，汇总 X = Y + Z ✅`。

---

## 七、数据量控制

**唯一口径见 `references/shared/large-query-strategy.md`，本节不复述跨度表。** 与本文件相关的四条：

1. **汇总类分析（按客户/业务员/物料分组、排名、月度汇总）一律用
   `query_bill_range(chunk="week")`**，业务条件写进 `extra_filter`；一个单据 + 一个
   时间范围 = 一次调用，**不要按时间拆成多次调用**。
2. **不要用 `query_bill_to_file` 做汇总**：它没有排序参数，单页放不下时 `StartRow`
   翻页会同时产生重复行与漏行，去重也修不了漏掉的那部分。它只适合"导出明细列表给
   用户下载"。
3. **落盘后必须对账，判据见 `references/shared/mcp-result-contract.md` §三**（按过滤串是否含表体
   字段分两种算法，写反会误判"数据不完整"）。
4. **忙月降粒度**：若某周行数超 `page_size`（默认 2000），把 `chunk` 降到 `"day"`。

> ⚠️ **金额不要按 `FBillNo` 去重**：三项金额都是行级，去重会只保留每单第一
> 行。只有**订单数**需要按 `FBillNo` 去重。多个分片必须**把所有行并在一起再聚合**
> ——按分片单独取 Top-N 再合并会漏跨片客户。

```python
import json

# 汇总类：按周分片，整段一次调用
result = json.loads(query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FQty,FAllAmount_LC,FAmount_LC,FTaxAmount_LC",
    date_field="FDate",
    date_from="2025-01-01",
    date_to="2026-01-01",
    chunk="week",
    extra_filter="FDocumentStatus = 'C'",
    output_path="sales_2025.ndjson",
))
if "error" in result:
    raise RuntimeError(result["error"])

rows = [json.loads(line) for line in open(result["path"], encoding="utf-8") if line.strip()]
```

> `query_bill_range` 没有 `filter_string` 参数，业务条件必须进 `extra_filter`，
> 否则会被静默忽略、取回全量数据。
> `output_path` 只能是**纯文件名**（含 `/` 会被拒为 `导出参数非法`）；落点由服务端
> `KD_EXPORT_DIR` 决定。文件在 **server 主机**上，Agent 在别处时需让运维取回。
