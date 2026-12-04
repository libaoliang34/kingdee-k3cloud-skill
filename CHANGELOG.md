# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- 同步 MCP Server 1.4.2 的文件导出安全边界（来自上游 #17）：`output_path` 只传
  文件名，导出到 `KD_EXPORT_DIR` 或独立系统临时目录，不覆盖已有文件，使用返回的
  绝对 `path` 读取结果；并补充 MCP 1.x 升级说明。

### Added
- **`references/write-operations.md`：7 个写工具的完整使用指南**（本轮最大缺口）。
  此前 `save_bill` / `submit_bill` / `audit_bill` / `unaudit_bill` / `delete_bill` /
  `execute_operation` / `push_bill` 在全技能里合计只出现 1–4 次，只有一行
  `save_bill(form_id, model_data)` 示例，agent 实际上无法可靠执行写操作。新文件覆盖：
  动手前的三项前置检查（只读模式 / 写角色 / 单据状态）、入参总表（`numbers` 与 `ids`
  二选一、均为逗号分隔字符串）、`save_bill` 的 payload 构造流程（`query_metadata` →
  `view_bill` 取模板 → 写 → 回查）、批量动作的非原子性、`execute_operation` 的
  `op_number` 不可猜、`push_bill` 的规则与 `custom_params`、以及"写入成功必须回查"。
- **`SKILL.md` §返回值契约 + §错误形状速查**（`Quick Reference` 开头）。文档此前从未
  说明 15 个工具的返回值分几种形状，而这是最容易写错代码的地方。已按源码逐一核实并
  列表：5 个查询工具 + `count_bill` 返回信封（其中 `query_bill` 的 `rows` 是**二维
  数组**、只有值没有键），其余 9 个返回**金蝶原始响应**（无 `rows` 键）；`truncated`
  与 `exhausted` 分属不同工具；`query_bill_range` 内联模式另有 `truncated_chunks`。
  错误形状一节列出 `authentication_failed` / `insufficient_role` /
  `kd_username_missing` / 只读模式 / 参数校验五类自造信封。

### Fixed
- **`max_rows` 语义纠正（重要）。** 原文称"超过 50 万行要按月分片"，暗示
  `max_rows` 是**总量**上限。源码与实测均表明它是**按调用/按分片**生效：
  `query_bill_range(output_path=...)` 把 `max_rows` 传给**每个日期分片**的内层流式写入，
  多个分片累加后文件总行数可以远超该值。已改写 `SKILL.md` 两处，并补上真正的风险：
  单个分片（一个月）行数逼近 500K 时会被静默截断，此时应收窄到 `chunk="week"`。
  （实测：两片各 `max_rows=5`，累计写入 10 行。）
- **`query_bill_range` 内联模式的截断信号写准**：`exhausted` 的定义是
  `truncated_chunks == 0`，出现 `truncated_chunks > 0` 时数据不完整。
- **`view_bill` / `query_metadata` 的返回形状不再硬断言。** 原稿一度写成固定的
  `Result.NeedReturnData[0]`，但两个仓库内无任何实测证据，已降级为"结构与接口/部署
  相关，先真实调用一次再取键"，只保留可确证的 `Result.ResponseStatus.IsSuccess` 与
  `Errors[]`。
- **`execute_operation` 的 `op_number` 表述收紧**：`Forbid` / `Enable` 仅见于工具
  docstring 的"常用值"，并非实测结论，改为"应来自该表单真实存在的业务操作标识"。
- **`view_bill` 的参数名**：明确是 `bill_id`，不是 `id`（原文一处写成"`id` 参数"）。
- **`query_bill_to_file` 没有 `order_string` 参数**（源码硬编码 `OrderString: ""`），
  需要排序时应在本地排序或改用 `query_bill_json`。已补入 Pitfalls。

### Changed
- `SKILL.md` Procedure 第 7 步与 `常用操作速查` 的写操作小节改为指向
  `references/write-operations.md`，不再保留三行骨架示例。

## [1.7.0] - 2026-12-04

### Security
- **删除「直连 ERP API 绕过 MCP 角色层」的建议**（`SKILL.md` §Prerequisites）。原
  文教模型在 `insufficient_role` 时直接用 `KD_APP_ID` / `KD_APP_SEC` 调
  `{server_url}/kingdee/BDP.WebApi.ServicesStub/{Service}.ashx`。三点都不成立：
  一是它绕过管理员刻意配置的 Keycloak 读写分离门禁；二是端点写错了——服务端经
  `k3cloud_webapi_sdk` 调的是
  `.../Kingdee.BOS.WebApi.ServicesStub.DynamicFormService.<Method>`（`BillQuery` /
  `ExecuteBillQuery` 等），不存在 `.ashx` 后缀的入口；三是签名、`data` 包裹层与
  token 身份都不在原文档描述里，照抄只会反复失败。现改为"不得绕过，找管理员补角色"。
- **修复发布包泄漏私有文件。** `release.yml` / `Makefile` 原先都是
  `cd kingdee-k3cloud && zip -r ../kingdee-k3cloud.skill .`，而 `.gitignore` 对 zip
  无效，导致 `references/this-deployment.md`（真实法人主体、私有导出目录、实测单号）
  会被打进公开 Release。新增 `scripts/package_skill.sh` 作为唯一打包入口，内置排除
  清单并在打包后反向校验，命中私有文件即删包失败。
- **移除两个本部署私有数据文件。** `kingdee-k3cloud/bill_numbers.json`（单据内码）与
  `kingdee-k3cloud/gl6602_mappings.json`（凭证分录 + 部门/费用项目名称）已从版本库
  移除并加入 `.gitignore`；二者此前无任何文件引用。仓库根目录仍保留本地副本，但
  `scripts/package_skill.sh` 会把它们排除在 `.skill` 之外。

### Fixed
- **`output_path` 契约按服务端 1.7.0 重写。** 原文多处仍描述旧行为：说相对路径可用、
  说未配置 `KD_EXPORT_DIR` 时"禁用落盘"、示例里传 `<KD_EXPORT_DIR>/xxx.ndjson`。实际
  自 1.7.0 起只接受**纯文件名**（含 `/` 一并拒绝为 `导出参数非法`），落点由
  `KD_EXPORT_DIR` 或实例私有临时目录决定，且**永不因未配置而禁用**。已统一
  `SKILL.md`、`export-and-pivot-workflow.md`、`sales-analysis-workflow.md`、
  `this-deployment.example.md` 四处。
- **消除跨文件自相矛盾：**
  - `FCustomerID`：原文在 `SKILL.md` 全局断言"不存在"，而 `verified-fields.md` /
    `order-tracking-workflow.md` 说 `SAL_OUTSTOCK` / `SAL_DELIVERYNOTICE` 正是用它。
    现按表单分别说明，并要求跨表单时用 `query_metadata` 确认。
  - `FAVBQty`：`SKILL.md` 称"可用量是 `FAVBQty`"，`verified-fields.md` 实测其为 0。
    现统一为"可用量属未验证字段，需对照 UI 确认"。
  - `GL_VOUCHER` 凭证编号：`gl-voucher-guide.md` 表头说用 `FBillNo`、示例用 `FNumber`、
    禁用表又说 `FBillNo` 不存在。现改为"两种部署各用一种，先 `query_metadata` 定"。
  - 其他入库/出库表单 ID：速查表原写 `STK_InStock` / `STK_OutStock`，与 `SKILL.md`
    正文"未验证"矛盾，且 `STK_OutStock` 已知会报业务对象不存在。现统一标为未验证。
  - 全年查询：`SKILL.md` 鼓励单次跨季度、`sales-analysis-workflow.md` 称必然 300s
    超时。现统一为"≤9 个月可单次；跨年必须按月分批"。
  - 低库存口径：`daily-report-workflow.md` 的 `FBaseQty < 50` 会把负库存算成低库存，
    现补上 `FBaseQty > 0` 下界，与 `inventory-analysis-workflow.md` 一致。
  - 应收单 ID：`AR_Receivable` 改为 `AR_receivable`，并注明大小写随部署而异。
- **`is_exact` 语义纠正。** 原文称 `is_exact:false` = "≥5000 行"；实际是
  `TopRowCount=5000` 探测 `FID` 得到的基础行数，**不含表体展开**，因此真实拉取行数
  可能高数倍。已在 `SKILL.md` 与 Procedure 第 3 步改准。
- **`PUR_ReceiveBill` 失败原因纠正**：由"返回空"改为"不是有效业务对象或返回空"。

### Changed
- **`SKILL.md` 去重（513 → ~470 行）。** 删除四段与前半部分重复的内容：
  `References 指引`、`表单ID速查表`、`字段命名规则`、`关键避坑提醒`（后者的有效条目
  已并入 `## Pitfalls`）。同时修掉了该表的 `- **x** | y` 断裂行、残留的孤立 `|` 与
  多余的代码围栏。
- **连接层/客户端故障移出主文件。** "工具名不存在"、"Server returned an error
  response"、401、缺环境变量等排查步骤移入 `references/common-errors.md` 新增的
  「错误9: 客户端 / 连接层故障」，`SKILL.md` 只保留分类指引。
- **部署私有内容下沉。** `SKILL.md` Pitfalls 中 `F_JR_*`、`F_BGP_*`、色号/缸号、
  具体部门名等单部署事实改为通用表述；`fnum-segment-mapping.md`、
  `cross-form-material-lookup.md`、`verified-fields.md` §六 顶部加了"仅本部署/需重验"
  的范围声明。
- **三个孤儿 reference 接入索引。** `gl-voucher-guide.md`、
  `cross-form-material-lookup.md`、`fnum-segment-mapping.md` 此前从 `SKILL.md` 完全
  不可达（引用计数 0），现已加入 `## How to Run` 的加载表，并同步到 `README.md` /
  `README.en.md` 的目录树。
- `README.md` 的 "SKILL.md（140 行）" 更正为约 470 行。

### Added
- `scripts/package_skill.sh`：打包 `.skill` 的唯一入口（含私有文件反向校验）。
- `.markdownlint-cli2.jsonc`：让 `make lint` / CI 与本地行为一致，并排除不提交的
  部署私有笔记。

### Removed
- `kingdee-k3cloud/bill_numbers.json`、`kingdee-k3cloud/gl6602_mappings.json`
  （本部署私有数据，见 Security）。

## [1.6.0] - 2026-11-17

> 未单独打 tag / 发布，内容随 `v1.7.0` 一并发布（下方 `[1.6.0]` 不设 compare 链接，
> 因为没有对应 tag，GitHub 会 404）。

### Added
- `references/org-structure.md`：**爱博诺德集团组织架构对照表**（254 个组织编码），把用户
  口中的**公司简称**（"天眼医药"、"爱博烟台"、"德益达美"）映射到金蝶里实际存储的
  **组织全称**。
  简称直接用于 `FSaleOrgId.FName` 过滤会**返回 0 行且不报错**，与"这个月真没数据"无法区分。
  文件还记录了编码层级规则（点号分隔、去尾段即父级）、三个非实体编码（`19.01` / `99` / `100`）、
  以及四处易错的主体变更：`10.10`→`10.17` 天眼医药主体承接、慕斯寇/慕斯蔻两种写法是**不同公司**、
  "（旧）"后缀为历史主体、已注销主体。
- `SKILL.md`：`When to Use` / 引用表 / `Pitfalls` 三处加入简称解析入口。

## [1.5.0] - 2026-09-02

### Changed
- **重写「错误3: 会话信息已丢失」整节**（`references/common-errors.md`）。经三轮实证测试
  （约 240 次只读请求，见 mcp 仓库 `docs/session-auth-experiments.md`）确认，该错误**不是
  会话过期，而是认证失败**（`MsgCode=1`）。原有指引与实测结论直接冲突，且其中一条有害：
  - 删除「自动重试：MCP 服务器应实现自动重连」——重试不可能修复凭据错误；
  - 删除「联系管理员**重启 MCP 服务**」——在改正配置**之前**重启会把偶发问题变成持续问题
    （凭据错误本可被一个仍有效的 SID 掩盖，新进程没有 SID 就必须走凭据校验）；
  - 改为四项凭据核对清单（`KD_USERNAME` / `KD_APP_ID` / `KD_APP_SEC` / `KD_LCID`），
    并区分「改金蝶端无需重启」与「改 .env 必须重启」两条生效路径；
  - 补充说明 `KD_ACCT_ID` 错误表现为 HTTP 非 200、`KD_ORG_NUM` 错误不产生该错误。
- 决策树第 4 条「会话是否过期？→ 重试操作」前提错误，已改为指向错误3 并明确不要重试、
  不要建议重启。
- 记录 MCP Server ≥ 1.4.0 会把该错误包成带诊断的 envelope
  （`{error, message, hint, original}`）。

## [1.4.0] - 2026-08-01

### Added
- `references/common-errors.md`: new "错误7: 权限不足 / 结果异常为空" entry documenting silent data-rule filtering (query succeeds but rows are filtered by the integration user's K3Cloud data permissions, with no error). Instructs the LLM not to assert "no data" on empty results without first checking for permission filtering.
- Troubleshooting checklist: new item for comparing row counts against the K3Cloud web UI when results seem permission-filtered.

## [1.3.1] - 2026-04-22

### Added
- `kingdee-k3cloud/LICENSE`: MIT-0 license file for ClawHub distribution bundle (ClawHub requires MIT-0 for all published skills)
- Dual-licensing note in README.md and README.en.md (Apache-2.0 source / MIT-0 ClawHub bundle)

## [1.3.0] - 2026-04-13

### Changed
- Decision tree updated to cover the four new MCP tools added in `kingdee-k3cloud-mcp` v1.3.0: `count_bill`, `query_bill_all`, `query_bill_to_file`, `query_bill_range`
- Pagination guidance updated to reflect automatic pagination strategies

## [1.2.0] - 2026-04-13

### Added
- Large-batch query decision tree: guidance on choosing between `query_bill_all`, `query_bill_to_file`, and `query_bill_range` based on data volume

## [1.1.1] - 2026-04-12

### Changed
- CI: upgraded `actions/checkout` to v5, opted in to Node.js 24

## [1.1.0] - 2026-04-11

### Changed
- Generalized business-specific data for open-source release
- Added scope annotations to `verified-fields.md` to prevent cross-form misreads
- Added `gl-voucher-guide.md` for `GL_VOUCHER` (accounting voucher) field reference
- Excluded `.claude/` directory from version control

## [1.0.0] - 2026-03-20

### Added
- Initial release: consolidated Kingdee K3Cloud ERP skill package
- `SKILL.md`: core principles, common form IDs, field rules, query decision tree
- `references/verified-fields.md`: verified fields for sales, purchase, inventory, materials, customers
- `references/daily-report-workflow.md`: 5-step optimal daily report query path
- `references/customer-query-guide.md`: customer query templates and ID mapping
- `references/common-errors.md`: common errors and solutions
- `references/sales-analysis-workflow.md`, `inventory-analysis-workflow.md`, `order-tracking-workflow.md`
- `references/periodic-report-workflow.md`, `customization-guide.md`
- GitHub Actions release workflow: packages `.skill` file on tag push

[Unreleased]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.7.0...HEAD
[1.7.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.5.0...v1.7.0
[1.5.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.4.0...v1.5.0
[1.4.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.3.1...v1.4.0
[1.3.1]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.1.1...v1.2.0
[1.1.1]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/adamzhang1987/kingdee-k3cloud-skill/releases/tag/v1.0.0
