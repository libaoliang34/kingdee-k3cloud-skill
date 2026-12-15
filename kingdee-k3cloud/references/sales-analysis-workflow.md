# 销售分析工作流

按客户、业务员、产品等维度对销售数据进行多角度分析的标准流程。

> 所有字段均经 MCP 实测验证。金额一律用本位币字段 `FAllAmount_LC`（**行级**，
> **直接求和**即可）；不要用 `FAllAmount` / `FAmount`（口径见
> `sales-business-rules.md` §2.2）。只有表头级字段才需要按 `FBillNo` 去重，
> 判断方法见 `verified-fields.md` §「什么时候才需要按 FBillNo 去重」。

---

## 一、通用查询模板

所有销售分析的基础查询：

```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FSaleDeptId.FName,FAllAmount_LC,FMaterialId.FName,FQty,FDocumentStatus,FCloseStatus",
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
  field_keys="FBillNo,FDate,FCustId.FName,FAllAmount_LC",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FCustId.FNumber = 'EB.CUST04.01.0000001' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FBillNo 分组，每组 FAllAmount_LC 求和 = 订单总额
2. 按 FCustId.FName 再次分组，汇总每个客户的订单总额和订单数
3. 按金额降序排列，输出 Top N

### 全客户月度 Top-N（大数据量，落盘版）

不限定单个客户、统计整月所有客户排名时（单月可达 2 万单 / 6 万行），按下面顺序做：

1. `count_bill` 按周（忙月按 4~5 天）分片拿**精确**表头单数——注意过滤串全是表头字段时
   数的是单据数，不是明细行数（核对式见 `deployment-notes.md` 第 1 条）。
2. 每个时间片一次 `query_bill_to_file`（`max_rows` 省略用默认 500,000），
   `field_keys="FBillNo,FDate,FCustId.FNumber,FCustId.FName,FQty,FAllAmount_LC,FSaleOrgId.FNumber"`。
3. **合并全部分片后再排名**——按片单独取 Top-N 会漏跨片客户。
4. 分组键用 `FCustId.FNumber`（编码为主键、名称为辅），`FAllAmount_LC` 行级直加，
   订单数按 `FBillNo` 去重；结果核对：文件去重 `FBillNo` == 各片 `count_bill` 之和。

### 推荐输出
```
📊 2026年2月客户销售排名（已审核订单）

| 排名 | 客户 | 订单数 | 含税金额 |
|------|------|--------|----------|
| 1 | XX客户 | 15 | ¥128,000 |
| 2 | YY客户 | 8 | ¥85,000 |
| ... | ... | ... | ... |
合计：XX 个客户，YY 笔订单，¥ZZ 总额
```

---

## 三、按业务员分析

### 查询
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FSalerId.FName,FSaleDeptId.FName,FAllAmount_LC",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 对 `FAllAmount_LC` **直接求和**（行级金额）；订单数按 `FBillNo` 去重
2. 按 FSalerId.FName 分组，统计每人的订单数和总金额
3. 可同时按 FSaleDeptId.FName 做部门级汇总

### 推荐输出
```
📊 2026年2月业务员业绩排名

| 排名 | 业务员 | 部门 | 订单数 | 含税金额 |
|------|--------|------|--------|----------|
| 1 | 业务员A | 销售部 | 42 | ¥168,000 |
| 2 | 业务员B | 销售部 | 38 | ¥145,000 |
```

---

## 四、按产品分析

### 查询
```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FMaterialId.FName,FQty,FAllAmount_LC",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FMaterialId.FName 分组（注意：这里直接按行汇总即可，不需要按 FBillNo 去重，因为每行是独立的产品明细）
2. 统计每种产品的总数量（FQty 之和）和总金额（FAllAmount_LC 之和）
3. 按金额或数量降序排列

### ⚠️ FAllAmount_LC 在产品分析中的特殊性
产品分析中，FAllAmount_LC 是**行级金额**（该行产品的含税金额），直接按产品分组求和即可，无需按 FBillNo 去重。这与客户/业务员分析不同。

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
| 含税总额 | ¥580,000 | ¥450,000 | +28.9% | ¥380,000 | +52.6% |
| 客户数 | 45 | 38 | +18.4% | 32 | +40.6% |
```

---

## 六、排除规则

- **内部采购单**：如有内部调拨/自购客户，追加过滤条件 `AND FCustId.FName not like '%内部客户关键词%'`（替换为实际的内部客户名称特征）
- **未审核单据**：始终加 `FDocumentStatus = 'C'` 仅统计已审核
- **关闭状态**：如只统计有效订单，追加 `AND FCloseStatus = 'A'`（未关闭）

---

## 七、数据量控制

| 时间跨度 | 建议做法 | 备注 |
|----------|---------|------|
| 单日 | `query_bill_all(max_rows=20000)` | 不用 `top_count=200` 手动翻页：展开行膨胀会触发截断；2000 也偏小 |
| 单周 / 单月 / 跨季 / 跨年 | **`count_bill` + 一次 `query_bill_to_file`**，整段一次调用 | 服务端自己翻页、流式落盘；**不按时间拆片**（`SKILL.md` 规则 5） |
| 只在 `query_bill_to_file` 真报超时后 | 缩小过滤条件重试；仍失败才用 `query_bill_range(chunk=…)`，业务条件写进 `extra_filter` | 详见 `SKILL.md` §大数据量查询流程 |

> 旧的"按月分批 / 单月 `query_bill_range(chunk='week')`"写法已废弃：`count_bill` 不再
> 有 5000 行上限，`query_bill_to_file` 也不再需要外部拆片。真超时会在错误里明确写
> `MCP call timed out after 300.0s`——指不出这条信息就不要拆片。

### 真超时时的兜底（不是首选）

只有在 `query_bill_to_file` 返回真实超时错误、且缩小过滤条件后仍复现时，才考虑按
时间切片。此时：

```
1. 先用 count_bill 确认总量（一次调用，不分片）
2. 按季度或半年切一次 query_bill_range(chunk="month", extra_filter="<业务条件>",
   date_from=<起>, date_to=<止>, output_path="sales_2025.ndjson")
3. 落盘后合并聚合（不要先按 FBillNo 去重）
```

> ⚠️ **不要按 `FBillNo` 去重**：`FAllAmount_LC` 是行级金额，去重会只保留每单第一行，
> 把多行订单的其余金额丢掉。只有**订单数**需要按 `FBillNo` 去重统计。
> 多个文件必须**把所有行并在一起再聚合**——按文件单独取 Top-N 再合并会漏跨文件客户。

`output_path` 只填文件名，保存到 `KD_EXPORT_DIR` 或服务实例的独立系统临时目录，
不覆盖已有文件。从 MCP 1.4.1 及更早版本升级时，把旧路径的目录配置为
`KD_EXPORT_DIR`；读取结果使用返回的绝对 `path`，不要自行拼接。

```python
import json

# 首选：整个跨度一次 query_bill_to_file（含业务过滤，不拆片）
result = json.loads(query_bill_to_file(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FAllAmount_LC,FDocumentStatus",
    filter_string="FDocumentStatus = 'C' AND FDate >= '2025-01-01' AND FDate < '2026-01-01'",
    output_path="sales_2025.ndjson",
))
if "error" in result:
    raise RuntimeError(result["error"])

# 用工具返回的 path（文件在服务端主机上，路径不可自行拼）
rows = [json.loads(line) for line in open(result["path"], encoding="utf-8") if line.strip()]
```

> 只有在上面这一步**返回真实超时错误**、缩小过滤条件后仍复现，才改用
> `query_bill_range(chunk="month", extra_filter="FDocumentStatus = 'C'", ...)`。
> 注意 `query_bill_range` 没有 `filter_string` 参数，业务条件必须进 `extra_filter`，
> 否则会被静默忽略、取回全量数据。
>
> `output_path` 只能是**纯文件名**（含 `/` 会被拒为 `导出参数非法`）；落点由服务端
> `KD_EXPORT_DIR` 决定，未配置时写本实例私有临时目录——不会禁用导出。文件在 **server
> 主机**上，Agent 在别处时需让运维取回。

### 最后的兜底 — 手写逐页翻页

`query_bill_all` / `query_bill_to_file` 在服务端 ≥ 1.2.0 均可用，正常情况下不需要手写
翻页。仅在 bulk 工具不可用的环境才用：

```python
start = 0
while True:
    result = query_bill_json(
        form_id="SAL_SaleOrder",
        field_keys="FBillNo,FDate,FCustId.FName,FAllAmount_LC",
        filter_string="FDate >= '2025-01-01' AND FDate < '2026-01-01' AND FDocumentStatus = 'C'",
        top_count=2000,
        start_row=start,
    )
    # result["rows"] → 本页数据，按行累加
    if not result["truncated"]:
        break
    start = result["next_start_row"]
```

> **跨页合并必须保留所有行**：同一 `FBillNo` 的多行会分散在不同页面，
> 必须把全部行拼起来再聚合 —— 对每页独立排名再合并会漏掉跨页大单。
> ⚠️ 注意区分两件事：**金额要累加所有行**，**订单数才按 `FBillNo` 去重**。
> 把「去重」套到金额上会让总额偏低，且不会报错。
>
> 超过 10 行结果建议输出到文件；大批量数据先在本地批量解析后汇总，不要逐页人工拼装。
