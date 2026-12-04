# 销售分析工作流

按客户、业务员、产品等维度对销售数据进行多角度分析的标准流程。

> 所有字段均经 MCP 实测验证。FAllAmount 是行级字段，**必须按 FBillNo 去重后汇总**，详见 daily-report-workflow.md。

---

## 一、通用查询模板

所有销售分析的基础查询：

```
query_bill_json(
  form_id="SAL_SaleOrder",
  field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FSaleDeptId.FName,FAllAmount,FMaterialId.FName,FQty,FDocumentStatus,FCloseStatus",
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
  field_keys="FBillNo,FDate,FCustId.FName,FAllAmount",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FCustId.FNumber = 'EB.CUST04.01.0000001' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FBillNo 分组，每组 FAllAmount 求和 = 订单总额
2. 按 FCustId.FName 再次分组，汇总每个客户的订单总额和订单数
3. 按金额降序排列，输出 Top N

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
  field_keys="FBillNo,FDate,FSalerId.FName,FSaleDeptId.FName,FAllAmount",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FBillNo 去重得到订单级金额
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
  field_keys="FBillNo,FDate,FMaterialId.FName,FQty,FAllAmount",
  filter_string="FDate >= '2026-02-01' AND FDate < '2026-03-01' AND FDocumentStatus = 'C'",
  top_count=2000
)
```

### 处理逻辑
1. 按 FMaterialId.FName 分组（注意：这里直接按行汇总即可，不需要按 FBillNo 去重，因为每行是独立的产品明细）
2. 统计每种产品的总数量（FQty 之和）和总金额（FAllAmount 之和）
3. 按金额或数量降序排列

### ⚠️ FAllAmount 在产品分析中的特殊性
产品分析中，FAllAmount 是**行级金额**（该行产品的含税金额），直接按产品分组求和即可，无需按 FBillNo 去重。这与客户/业务员分析不同。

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
| 单日 | `query_bill_all(max_rows=2000)` | 不用 `top_count=200` 手动翻页：展开行膨胀会触发截断 |
| 单周 | `count_bill` → `is_exact: true` 用 `query_bill_all(max_rows=5000)` | |
| 单周 | `count_bill` → `is_exact: false` 用 `query_bill_range(chunk="day", output_path=...)` | |
| 单月 | `count_bill` → `is_exact: true` 用 `query_bill_all(max_rows=5000)`；否则 `query_bill_range(chunk="week", output_path=...)` | 跨月不落盘极易撞 50K 内联配额 |
| 跨季 | `query_bill_range(chunk="month", output_path=...)` | 自动分片 + 落盘；详见 SKILL.md 的跨度表 |
| 跨年 | 按月分批 + 合并去重 | ⚠️ 见下方超时警告 |

### ⚠️ 跨年数据：单次调用会超时

**边界很明确**：`query_bill_range(chunk="month")` 单次覆盖 **≤ 9 个月** 可以正常完成；
一旦落到**跨年/全年**（11-12 个月）就可能触发 **300 秒超时**（MCP call timed out），
`query_bill_to_file` 单次跨年同样会超时。**不是配置问题，是工具本身的执行限制。**

**正确做法：按月分片，优先落盘**

```
1. 先用 count_bill 确认总量
2. 每个月一次 query_bill_range(chunk="month", date_from=<月首>, date_to=<次月首>,
   output_path="sales_2025_m03.ndjson")，每批 3-4 个并行
3. 全部文件取回本地后合并：按 FBillNo 去重 → 客户维度聚合
```

> 每月通常 2-3 页即可拉完（展开行膨胀后 4000-6000+ 行）。11 个月 ≈ 22-33 页，需
> 串行或子代理并行。
> 合并时必须**先按 FBillNo 去重再按客户汇总**，不能对单个文件单独排名后取 Top 10
> 合并 —— Top 10 可能分散在不同文件/页面中。
> 只有在无法落盘时（如对 `output_path` 不可用的部署）才退回 `query_bill_json`
> 逐页 + spillover 解包，见下。

### 推荐做法（服务端 ≥ 1.4.2）— 仅限跨季度（≤ 9 个月）

`output_path` 只填文件名，保存到 `KD_EXPORT_DIR` 或服务实例的独立系统临时目录，
不覆盖已有文件。从 MCP 1.4.1 及更早版本升级时，把旧路径的目录配置为
`KD_EXPORT_DIR`；读取结果使用返回的绝对 `path`，不要自行拼接。

```python
import json
import pandas as pd

# 跨季度查询（≤ 9 个月可以一次完成；跨年必须按月分批）
result = json.loads(query_bill_range(
    form_id="SAL_SaleOrder",
    field_keys="FBillNo,FDate,FCustId.FName,FSalerId.FName,FAllAmount,FDocumentStatus",
    date_field="FDate",
    date_from="2025-01-01",
    date_to="2025-07-01",
    extra_filter="FDocumentStatus = 'C'",
    chunk="month",
    output_path="sales_h1_2025.ndjson"
))
if "error" in result:
    raise RuntimeError(result["error"])

# 用工具返回的 path（文件在服务端主机上，路径不可自行拼）
df = pd.read_json(result["path"], lines=True)
```

> `output_path` 只能是**纯文件名**（含 `/` 会被拒为 `导出参数非法`）；落点由服务端
> `KD_EXPORT_DIR` 决定，未配置时写本实例私有临时目录——不会禁用导出。文件在 **server
> 主机**上，Agent 在别处时需让运维取回。

### 跨年兜底做法 — 逐月分页

```python
# 伪代码：逐月分页 + 合并去重
all_bill_to_cust = {}    # bill_no → cust_name
all_bill_amounts = {}    # bill_no → total_amount

for month in 月份列表:
    page = 0
    while True:
        start_row = page * 2000
        result = query_bill_json(
            form_id="SAL_SaleOrder",
            field_keys="FBillNo,FDate,FCustId.FName,FAllAmount",
            filter_string=f"FDate >= '{month}-01' AND FDate < '{month+1}-01' AND FDocumentStatus = 'C'",
            top_count=2000,
            start_row=start_row
        )
        if not result["truncated"]:
            break  # 最后一页，完整
        page += 1

# 合并所有页后：
# 1. 按 bill_no 聚合金额
# 2. 按 cust_name 分组统计
# 3. 输出 Top N 排名
```

> **合并去重是必须的**：同一 FBillNo 可能出现在不同页面的不同行（分页切割），
> 直接对每页独立排名再合并会漏掉跨页大单。先合并所有页面的 bill_to_cust 和 bill_amounts，再全局排序。
>
> 超过 10 行结果建议输出到文件；大批量数据先在本地批量解析后汇总，不要逐页人工拼装。
