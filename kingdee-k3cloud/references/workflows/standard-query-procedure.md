# 标准取数流程（0 → 8 步）

任何「查数、统计、出报表」任务都走这条链路。**这是流程图，不是知识库** —— 每一步只
说「做什么、用什么工具、去哪拿细节」，具体口径与陷阱在 `references/` 的各层文件里。

> **本文件负责：** 一次取数任务的**执行顺序**与每步的准入条件。入口文件 `SKILL.md`
> 的 Procedure 一节直接指向这里。
>
> **本文件不负责：** 业务口径（→ `references/rules/`）、字段能不能用（→
> `references/shared/field-reference.md`）、查询参数怎么拼（→
> `references/shared/large-query-strategy.md`）、某类问题的查法（→ 本目录下的
> 专项 workflow）。

---

## 贯穿全程的三条

每一步都要做，不是只在开头做一次：

1. **全程中文** —— 思考、说明、结论都用中文（`SKILL.md` 规则 0）。**思考也要中文**，
   第一句就中文起头。
2. **开工前先给计划块** —— 多步任务先列「几步 / 每步什么工具 / 怎么算」，用户看过再
   动手（规则 1）；格式与消息节律见 `SOUL.md` §2.3–§2.4。
3. **每一步先写 `执行块`（`N️⃣` 标题 + `🏃` 行）、再发调用、再补一句中文小结** ——
   展示格式见 `SOUL.md` §2.5–§2.6；金蝶工具是延迟工具，调用必须经 `tool_call` 桥接
   （规则 2）。**不要只写 `Used 2 tools` 这类无信息量的过场。**
   结果块里的业务信息（行数 / `is_exact` / 完整性）见
   `references/shared/delivery-rules.md` §一。

---

## 0. 先澄清，再查询

Check every condition the answer depends on：时间范围、业务对象（哪张单据）、
组织/部门/客户、口径（含税?本位币?扣不扣退货?）。

任何一项缺失或不确定，**先给用户真实候选项让他选**，不要开工。销售类问题同时读
`references/rules/sales-business-rules.md` 确认默认口径。
见 `references/shared/clarification-rules.md` §一。

---

## 1. 确认 `form_id`

三处查 ID，按可靠性排序，**命中即停**：

1. `references/shared/account-facts.md`「表单 ID 权威写法」—— 本账套已验证过的；
2. `references/objects/index.md` —— 本账套全量对象总表（1750 个），按中文名搜；
3. `SKILL.md` 的 Form IDs 表 —— 跨账套常见值，**必须**再用一次 `query_metadata` 确认。

从同一行抄下**日期键与状态键的拼法**（规则 4.5），以及**排序键**（第 4 步要用）。

三个标记的含义：

| 标记 | 含义 | 该怎么做 |
|---|---|---|
| `✅` | 实测验证过的 `form_id` | 直接用 |
| `⚠️` | 实测**查不到**（多半插件未部署） | **换一张单或问用户**，不要硬试 |
| 无 | 按表名推导，未实测 | 用之前先 `query_metadata` 确认 |

这些文件都可缺失：`account-facts.md` 是本地私有，`objects/` 是账套私有导出。
**缺失时就地 `query_metadata`，不要报错，也不要凭 Form IDs 表硬上。**

### 1.1 要写 `field_keys` / 过滤串时，先开字段清单

`references/objects/fields/<form_id>.md`。它按**实体**分节 —— 第 1 节是单据头，
之后是单据体 / 子单据体（**明细字段在这里**）。

- 组织、客户、日期在**单据头**；物料、数量、单价、金额、税额在**单据体**。
- **不要用别的单据的字段名套** —— 跨表单同名不同义、甚至不存在，都用 500 或 0 行结账。
- 字段清单是**元数据声明**，不含「哪些会 500」。禁用字段与隐蔽失败查
  `references/shared/field-reference.md` §十一/§十二。

### 1.2 提到分类名时，先查分类值字典

`A1-UV`、`AT1BH`、`NOR定制片`、`离焦镜` … 先查
`references/shared/account-facts.md` 的「分类值字典」。

本账套的分类值既有编码也有中文名，**不能从字面形态判断** —— `A1-UV` 看起来像产品
代号，实际是四级分类值 `手术产品/人工晶状体/非球面晶体/A1-UV`。字典命中就直接用，
不要重新推断，更不要改成 `FMaterialId.FName like` 去查物料名称。

### 1.3 报「业务对象不存在」时

不要连猜三个名字。去 `references/objects/index.md` 按中文名搜候选，再
`query_metadata` 取返回的 `Id`。

**换大小写救不回来** —— 名称匹配是大小写不敏感的，报错说明名字本身错（本账套
`T_AR_RECEIVABLE` 的权威值是 `AR_receivable`，与表名候选不同，但大写写法同样能查到）。

---

## 2. 定答案形态

A list/detail question gets the column grid；汇总/分析/排名/趋势/对比 的问题要的是
**算出来的结果和它的依据**。用户问一个数，不要回 29 列。

---

## 3. 估量

跨度超过一周时先 `count_bill(form_id, filter_string)`。

**one form + one date range = one call，不管跨度多长。** 不要按月拆。
`is_exact: false` → 收窄**过滤条件**，绝不重拆再累加。

例外：`estimated_rows` 恰好等于 5000 是**封顶**而非真实量级（大跨度必然如此），
此时不要拆月累加、也不要反复重试，直接进第 4 步落盘，事后用基线对账。

---

## 4. 取数

按 `references/shared/large-query-strategy.md` 的跨度表选工具：

| 场景 | 工具 |
|---|---|
| 小结果、要即时算 | `query_bill_json` |
| **汇总类** | `query_bill_range(chunk="week")` |
| 不聚合的明细列表 | `query_bill_to_file` |

跨度不是拆查询的理由。

**同时传 `order_string`（规则 5 第 6 条）** —— 主键从
`references/objects/index.md` 的「排序键」列抄，常见单据就是 `FID ASC`。
漏传时翻页会重行/漏行且不报错。

---

## 5. 处理截断

`truncated: true` 带 `next_start_row` —— 从那里继续，或收窄范围。
`exhausted: false` 在批量工具上是同一个意思。判据见
`references/shared/mcp-result-contract.md` §三。

**`row_count: 0` 先核 `order_string`**：写错的排序键返回
`{"Result": ...列名无效...}`，外层没有 `rows`，会被误当成「确实没数据」。

---

## 6. 下钻单张单据

`view_bill(form_id, number=...)` 拿一张单的完整结构。

---

## 7. 写操作

先读 `references/workflows/write-operations.md` —— 7 个写工具需要从 `view_bill` 拿模板、
动手前查状态。然后 `save_bill` → `submit_bill` → `audit_bill`（`numbers` 或 `ids`，
均为逗号分隔字符串）；`push_bill` 下推；`execute_operation` 跑命名操作（禁用/反禁用）。

---

## 8. 交付

在代码里聚合，按 `SOUL.md` §2.7 的格式出最终报告（统计口径 / 执行结果 / 验证情况 /
遗留问题 / 生成文件表格）。**超过约 20 行就写文件**，不要倒在对话里。

金蝶报表的必填分期口径（跨度 ≥ 2 个月必填月度分析）与一份完整范例见
`references/workflows/report-example.md`。

报告必须带：

- 口径说明（日期字段、状态过滤、统计字段、是否扣退货 —— 规则 4）；
- 每个导出文件的行数、真实 `path` 与落盘目录（`references/shared/delivery-rules.md` §三）；
- `MEDIA:` 只写工具返回的绝对路径，**绝不伪造**（`SOUL.md` §2.8）。

---

## 与其他 workflow 的分工

本文件是**通用主干**。遇到下列具体场景，在对应步骤里插入专项流程：

| 场景 | 插入位置 | 专项文件 |
|---|---|---|
| 经营日报 | 第 1 步起整条替换 | `references/workflows/daily-report-workflow.md` |
| 周报 / 月报 / 同环比 | 第 2–3 步之间 | `references/workflows/periodic-report-workflow.md` |
| 销售分析（客户/业务员/产品） | 第 2 步 | `references/workflows/sales-analysis-workflow.md` |
| 库存总览 / 预警 / 呆滞 | 第 1 步（单据换成 `STK_Inventory`） | `references/workflows/inventory-analysis-workflow.md` |
| 采购链路 / 在途 / 到货 | 第 1 步（链路是多张单） | `references/workflows/purchase-to-instock-workflow.md` |
| 订单全生命周期 | 第 4 步（要跨多张单串） | `references/workflows/order-tracking-workflow.md` |
| 逐单对账（外部 Excel） | 第 5 步之后 | `references/workflows/reconciliation-workflow.md` |
| 导出 CSV/Excel + 透视 | 第 8 步 | `references/workflows/export-and-pivot-workflow.md` |
| 客户档案 / 生日 / 客户类别 | 第 1 步（单据换成 `BD_Customer`） | `references/workflows/customer-query-guide.md` |
| 凭证 / 借贷分录 | 第 1 步（单据换成 `GL_VOUCHER`） | `references/workflows/gl-voucher-guide.md` |
| 跨表取物料属性 | 第 1.1 步之后 | `references/workflows/material-attribute-join.md` |
| 物料编码 → 产品线 | 第 1.2 步之后 | `references/workflows/material-code-segments.md` |
| 写操作（保存/提交/审核） | 第 7 步 | `references/workflows/write-operations.md` |
