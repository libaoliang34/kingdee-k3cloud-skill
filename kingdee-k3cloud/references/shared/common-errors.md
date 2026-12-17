# 常见错误及解决方案

> **本文件负责：** 报错原文 → 根因 → 下一步动作。包括金蝶业务错误（字段不存在、
> 业务对象不存在、状态不允许、必录缺失）、认证/角色错误、客户端与传输层故障。
>
> **本文件不负责：** 正确的字段名叫什么（→ `references/shared/field-reference.md`）、业务口径怎么算
> （→ `references/rules/sales-business-rules.md`）、怎么取数/导出（→ `references/shared/large-query-strategy.md`
> 与 `references/shared/delivery-rules.md`）。

---

## 错误1: 元数据中标识为 XXX 的字段不存在（500）

**错误信息：**
```json
{"ErrorCode": 500, "Message": "元数据中标识为FCustomerID的字段不存在"}
```

**原因：** 字段名拼写错误、大小写错误或该表中不存在此字段

**解决方案：**
1. 查阅 `references/shared/field-reference.md` 确认正确字段名
2. 确保大小写正确（金蝶字段以 F 开头，驼峰命名）
3. 关联字段必须加 `.FName` 或 `.FNumber` 后缀

**高频错误字段汇总：**

| 错误写法 | 正确写法 | 所属表 |
|---------|---------|-------|
| `FCustomerID` / `FCustomerId` | `FCustId.FName` | SAL_SaleOrder |
| `FSaleAmount` / `FTotalAmount` | `FAllAmount`（行级） | SAL_SaleOrder |
| `FApproveStatus` | `FDocumentStatus` | 所有单据 |
| `FNumber`（库存表中） | `FMaterialId.FNumber` | STK_Inventory |
| `FStockQty` | `FBaseQty` | STK_Inventory |
| `FMinStockQty` / `FLowStockQty` | 不存在，需手动设阈值 | STK_Inventory |
| `FCustId.FName`（出库单中） | 本部署用 `FCustomerID.FName`；换部署先 `query_metadata` | SAL_OUTSTOCK |
| `FAllQty`（出库单中） | 不存在 | SAL_OUTSTOCK |
| `FContact` / `FPhone` | 不存在，联系人/电话在自定义字段中（用 query_metadata 确认） | BD_Customer |
| `FIsArchive` / `FSaleOrgId` / `FID` | 不存在 | BD_Customer |

---

## 错误2: 业务对象不存在（500）

**错误信息：**
```json
{"ErrorCode": 500, "Message": "业务对象不存在"}
```

**原因：** 表单ID 错误

**常见错误对照：**

| 业务场景 | 错误ID | 正确ID |
|---------|--------|--------|
| 销售出库单 | `STK_OutStock` | `SAL_OUTSTOCK` |
| 采购入库 | `PUR_ReceiveBill`（不是有效业务对象/返回空） | `STK_InStock` |
| 其他入库 / 其他出库 | 任何猜测的相邻 ID | 无已验证 ID，先 `query_metadata` 或问用户 |

---

## 错误3: 会话信息已丢失，请重新登录（实为**认证失败**）

**错误信息：**
```json
{"ErrorCode": 500, "MsgCode": 1, "Message": "会话信息已丢失，请重新登录"}
```

MCP Server ≥ 1.4.0 会把它包成带诊断的 envelope：
```json
{"error": "authentication_failed", "message": "...", "hint": "...", "original": {...}}
```

**⚠️ 这句文案严重误导：它讲的不是会话过期，而是认证失败。**

经实证测试确认（三轮约 240 次只读请求，见 mcp 仓库 `docs/session-auth-experiments.md`）：

- 服务端**有有效 SID 时根本不校验凭据**；只有无会话时才回落到凭据校验，失败才报此错
- 真正的会话过期是**无感**的——服务端静默换发新 SID，请求照常成功（闲置 90 分钟无一次报错）
- 空 SID、无效 SID、多客户端并发、Web 端登录**都无法**触发此错误

**原因：** 凭据或第三方登录授权配置错误。

**解决方案（重试无效；先改配置，再让改动生效）：**
1. ❌ **重试无效** —— 凭据错就是错，重试一万次还是同一个错
2. ❌ **别急着重启** —— 在改正配置**之前**重启没有意义，反而会让问题从偶发变成持续：
   凭据错误本可被一个仍有效的 SID 长期掩盖，重启后新进程没有 SID，必须走凭据校验，问题立刻固化
3. ✅ **第一步：核对四项配置**与金蝶端「第三方系统登录授权」是否逐字一致、授权是否处于启用状态：
   `KD_USERNAME` · `KD_APP_ID` · `KD_APP_SEC` · `KD_LCID`
4. ✅ **第二步：让改动生效** —— 取决于改的是哪一边：
   - 改**金蝶端**（重新启用授权、把用户加回登录列表）→ **无需重启**，
     下一次调用会用当前凭据重新认证并自动恢复
   - 改 **`.env` 的值** → **必须重启** MCP Server，`.env` 只在启动时读取一次，
     进程内存中的凭据不会自行更新
5. `KD_ACCT_ID` 配置错误**不会**产生本错误，它表现为 HTTP 非 200
   （`Fail to verify thirty passport`），会以异常形式抛出
6. `KD_ORG_NUM` 配置错误也不会产生本错误（参与签名但服务端不校验其有效性）

**给用户的话术：** 这是服务端凭据/授权配置问题，需要管理员核对上述四项配置，
不是临时故障，等待或重启都不会自行恢复。

---

## 错误4: 数据量过大（超过 1MB）

**错误信息：**
```
Tool result is too large. Maximum size is 1MB.
```

**解决方案：**

**方案1 — 改用落盘工具（首选）：** 内联返回必然受 1MB / 50,000 行闸门约束；要明细就
用 `query_bill_to_file` 一次导出到文件，服务端自己翻页、流式写盘，不经过响应体。
跨度长短不是拆查询的理由（`references/shared/large-query-strategy.md`）。

```
query_bill_to_file(form_id="SAL_SaleOrder",
                   field_keys="FBillNo,FDate,FCustId.FName,FAllAmount_LC,FAmount_LC,FTaxAmount_LC",
                   filter_string="FDate >= '2026-01-01' AND FDate < '2026-04-01'",
                   output_path="sale_2026q1.ndjson")
```

**方案2 — 减少字段：** 只取分析需要的列，不要把所有字段都塞进 `field_keys`。

**方案3 — 检查截断标志并翻页：**

`query_bill_json` / `query_bill` 的返回结果带有分页元数据：
```json
{
  "rows": [...],
  "row_count": 2000,
  "truncated": true,
  "next_start_row": 2000,
  "hint": "返回行数已达上限..."
}
```

翻页模板：
```python
start = 0
all_rows = []
while True:
    result = query_bill_json(..., top_count=2000, start_row=start)
    all_rows.extend(result["rows"])
    if not result["truncated"]:
        break
    start = result["next_start_row"]
```

**方案4 — 分步查询：**
```
# 先查编号列表
field_keys: "FBillNo,FDate"
# 再逐个查详情
view_bill(form_id=..., number=...)
```

---

## 错误5: 单据状态不允许此操作

**错误信息：**
```json
{"Message": "单据已审核，不允许修改"}
```

**原因：** 单据状态不符合操作要求

**状态流转规则：**
```
暂存(A) → 提交(B) → 审核(C)
```

**解决方案：**
- 修改已审核单据：先 `unaudit_bill` 反审核，再修改
- 审核未提交单据：先 `submit_bill` 提交，再 `audit_bill` 审核
- 操作前先查 `FDocumentStatus` 确认当前状态

---

## 错误6: 必录字段未填写

**错误信息：**
```json
{"Message": "字段[客户]是必录字段"}
```

**常见必填字段：**

| 单据类型 | 必填字段 |
|---------|---------|
| 销售订单 | 单据类型(FBillTypeID)、销售组织(FSaleOrgId)、客户(FCustId)、日期(FDate) |
| 明细行 | 物料(FMaterialId)、数量(FQty)、单价(FPrice) |

**解决方案：** 通过 `view_bill` 查看同类型已有单据，参考其数据结构填写必填项。

---

## 错误7: 权限不足 / 结果异常为空

MCP Server 不实现数据权限，所有查询都以 `.env` 中配置的集成用户（`KD_USERNAME`）身份执行，能看到什么数据完全由该用户在金蝶云星空中的权限决定。权限问题有两种表现，**必须分开判断**：

**表现1：显式报错（功能权限不足）**
```json
{"ErrorCode": 500, "Message": "您没有该功能的操作权限"}
```
容易识别，按信息提示用户联系管理员为集成用户补齐对应表单/操作权限即可。

**表现2：静默过滤（数据权限限制），不报错**

`count_bill` / `query_bill*` 正常返回，但行数比预期少，甚至为 0 —— 这是金蝶数据规则（按组织/部门/业务员等过滤）在生效，**服务端不会返回任何错误提示**。

⚠️ **对 LLM 的重要提示：查询结果为空或行数明显偏少时，不要直接向用户断言"该时间段无单据"或"无相关数据"。** 应先说明这也可能是集成用户的数据权限限制导致，并建议用户用同一账号登录金蝶云星空 Web 端执行相同条件查询，对比行数以确认是否为权限过滤（而非真实无数据）。

---

## 错误8: kd_username_missing（Keycloak 令牌缺少用户属性）

**错误信息：**
```json
{"error": "kd_username_missing", "hint": "token 里没有可用的 kd_username claim（1-64 字符，不含空白/控制字符，且不含 , ; | 之一）。请在 Keycloak 为该账号配置用户属性 kd_username（并由 User Attribute mapper 写入 access token），然后重新登录。"}
```

**原因：** MCP 服务器的 `service_credentials` 中配置了 Keycloak OAuth 认证，但用户令牌中缺少 `kd_username` claim。这**不是凭据错误**（错误3），而是 Keycloak 的 User Attribute Mapper 未将 `kd_username` 属性写入 access token。

**与错误3的区别：** 错误3（`authentication_failed`）是凭据/授权配置错；错误8是令牌已签发但 claim 不完整。两者修复路径不同。

**解决方案：**
1. ✅ 联系 Keycloak 管理员，在对应 Realm 的 Client Scopes → User Attributes 中确认存在 `kd_username` 属性映射
2. ✅ 检查 Mapper 的 Token Claim Name 是否为 `kd_username`，Claim 值是否为 `kd_username`
3. ✅ 管理员保存后，MCP Server 需要**重新获取令牌**：重启 Server 或让当前用户在浏览器重新登录
4. ❌ **不要**在 `.env` 或 config.yaml 中尝试修复 — 这是 Keycloak 端配置，不是 MCP 端

**给用户的话术：** Keycloak 用户令牌缺少 `kd_username` 属性，需要管理员在 Keycloak 的 Client Scope 中添加对应的 User Attribute Mapper 并重新登录获取新令牌。

---

## 错误9: 客户端 / 连接层故障（工具根本没到金蝶）

这一节全部是**调用链外层**的问题：MCP 进程、传输层、客户端连接状态。它们的共同特征是
错误信息里没有金蝶的业务码（没有 `MsgCode`、没有「元数据中标识为…」），所以**不要**去改
字段名或表单 ID——改了也不会好。

按顺序排除：

| 现象 | 判定 | 处理 |
|---|---|---|
| 所有工具返回 `'mcp__kingdee__xxx' is not a known tool name` | MCP 服务器在两次调用之间断连（连接被回收 / 进程崩溃 / 重启） | 用运行时的连接管理手段重新启用该 MCP 服务器（Hermes 下是 `manage_connections(action='enable', ...)`），然后重试一次。**不要**反复重试或在工具名上做文章。 |
| 连接管理器显示 connected，但工具调用报 “Server returned an error response” | 进程可能已崩溃，或 token 失效 | 先确认进程存活（`ps aux \| grep kingdee_k3cloud_mcp`），再确认端口有监听；都不行才怀疑 token。 |
| HTTP 传输下所有调用 401，`curl <base_url>/mcp` 返回 `{"error":"invalid_token"}` | OAuth2 / Keycloak 令牌过期，或 client_secret、SSO 客户端配置变更 | 由管理员更新 `.env` 或客户端凭据后重启服务端。**不是**查询参数问题。 |
| 服务器启动即报 `RuntimeError: Missing required env vars: ...` | 服务端连接 ERP 的凭据缺失（`KD_SERVER_URL` / `KD_ACCT_ID` / `KD_APP_ID` / `KD_APP_SEC`，stdio 或非 keycloak 部署还要 `KD_USERNAME`） | 服务端配置问题，联系管理员补全。Agent 侧无法修复。 |
| 单次调用返回大量行时连接被掐断（无 `truncated` 标记） | 内联结果过大，传输层直接断流 | 降低单次行数（`top_count` 降到 2000 以下）分页，或改用 `query_bill_to_file` / `query_bill_range` 落盘。 |

> **一条通用原则**：报错里出现金蝶业务码 → 去看错误1~6；出现 `insufficient_role` /
> `kd_username_missing` / `authentication_failed` → 错误3、错误8；出现工具名不存在、
> 连接失败、进程退出 → 本节。三类问题的修复动作完全不同，先分类再动手。

---

## 故障排查清单

遇到问题时按以下顺序检查：

0. ✅ **工具调用到底通不通？** → 报工具名不存在 / 连接失败 / 进程退出，属客户端或传输层问题，见错误9；不要从这里开始改字段名
1. ✅ **表单ID 是否正确？** → 查 `SKILL.md` 的 Form IDs 表
2. ✅ **字段名是否正确？** → 查 `references/shared/field-reference.md`，注意大小写和 `.FName` 后缀
3. ✅ **数据量是否过大？** → 减少字段 / 分页 / 分步查询
4. ✅ **报「会话信息已丢失」？** → 这是**认证失败**不是会话过期，见错误3；
   不要重试、不要建议重启，直接让管理员核对凭据与第三方登录授权配置
5. ✅ **报 `kd_username_missing`？** → Keycloak 令牌缺少 `kd_username` claim，
   不是凭据错误，需要管理员在 Keycloak 的 Client Scope 中添加 User Attribute Mapper（错误8）
6. ✅ **单据状态是否正确？** → 检查 FDocumentStatus，按流程操作
7. ✅ **必填字段是否完整？** → 参考已有单据的数据结构
8. ✅ **结果为空是否因数据权限？** → 用同一集成用户账号登录金蝶云星空 Web 端比对行数，不要直接断言无数据
