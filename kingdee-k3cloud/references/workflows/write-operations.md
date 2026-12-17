# 单据写入操作（save / submit / audit / unaudit / delete / push / 自定义操作）

> **本文件负责：** 7 个写工具的入参形状、前置检查、部分成功的处置、写入后回查。
>
> **本文件不负责：** 每张单据的必填字段（→ `query_metadata` + `view_bill` 现场确认）、
> 错误的根因（→ `references/shared/common-errors.md`）、结果块怎么写（→ `references/shared/delivery-rules.md`）。

7 个写工具是同一套骨架：**先 `query_metadata` 确认字段 → 写入 → 读响应判断成败**。
本文只写这个骨架和每个工具的入参形状；**具体某张单据的必填字段必须用
`query_metadata(form_id)` + `view_bill` 一张现有单据来确认**，不要照抄本文示例里的字段。

> ⚠️ **本文不提供任何"某单据需要哪些必填字段"的定论**。金蝶的必填项由
> `query_metadata` 返回的 `MustInput=1` 决定，且随单据类型、组织、配置变化。
> 唯一可靠路径是：查元数据 → 找一张同类现有单据 `view_bill` → 照着它的结构构造。

---

## 0. 动手前的三个前置检查

1. **写入是否被允许？** 服务端可能以 `--mode readonly`（`MCP_MODE=readonly`）启动。
   此时写工具**仍然出现在工具列表里**，调用会返回
   `{"error": "只读模式：写入操作已禁用"}`。看到这条就停下，不要重试、不要换工具绕过。
2. **token 是否有写角色？** 缺**本部署配置的**写角色时返回
   `{"error": "insufficient_role", ..., "required_any_of": [...]}`。
   角色名由服务端环境变量 `MCP_KEYCLOAK_WRITE_ROLES` 决定（读工具是
   `MCP_KEYCLOAK_READ_ROLES`），**不要假设固定字面量**——以 `required_any_of`
   里列出的实际值为准。这是 Keycloak 配置问题，**只能由管理员补角色**；不要试图用
   查询工具"顺便"写入。
3. **目标单据当前状态？** `FDocumentStatus`：`Z` 暂存 → `A` 创建 → `B` 审核中 →
   `C` 已审核 → `D` 重新审核（`D` 的语义随表单变化）。已审核的单据不能直接改，
   必须 `unaudit_bill` 反审核后重来；未提交的不能直接 `audit_bill`。

---

## 1. 写工具入参总表

| 工具 | 必填 | 批量方式 | 语义 |
|---|---|---|---|
| `save_bill` | `form_id`, `model_data` | 一次一张（`Model` 内可含多行分录） | 新增或更新 |
| `submit_bill` | `form_id` + `numbers` 或 `ids` | 逗号分隔，可多张 | 提交 |
| `audit_bill` | 同上 | 同上 | 审核 |
| `unaudit_bill` | 同上 | 同上 | 反审核 |
| `delete_bill` | 同上 | 同上 | 删除 |
| `execute_operation` | `form_id`, `op_number` + `numbers` 或 `ids` | 同上 | 执行命名操作（禁用/反禁用等） |
| `push_bill` | `form_id` + `numbers` 或 `ids` | 同上 | 下推成目标单据 |

**`numbers` 与 `ids` 二选一，但传了就是逗号分隔的字符串**：
`numbers="XSDD001,XSDD002"` 会拆成两张单；写成 `"XSDD001"` 是一张。传空字符串等于
没传。服务端统一走 `split_csv`，空项会被丢掉——所以**不要**用 `"XSDD001,,XSDD002"`
这种带空段的写法。

---

## 2. `save_bill` —— 唯一需要自己构造 payload 的工具

### 2.1 payload 形状

`model_data` 是一个 **JSON 字符串**（不是对象）。服务端会自动补外层 `Model`：

```python
# 两种写法等价，第二种更省心
save_bill(form_id="BD_Customer",
          model_data='{"Model": {"FNumber": "C001", "FName": "示例客户"}}')
save_bill(form_id="BD_Customer",
          model_data='{"FNumber": "C001", "FName": "示例客户"}')   # 自动包 Model
```

- **JSON 语法错误在调用 SDK 之前就被拦截**，返回
  `{"error": "Invalid JSON in model_data: ..."}`——不会打到金蝶。
- 关联字段（客户、物料、组织等）传**编码对象**，不是名称字符串：
  `{"FCustId": {"FNumber": "C001"}}`。
- 表体分录是 `Model` 内的数组，键名与 `query_metadata` 里的实体名一致；
  换部署前先查元数据，不同部署实体名可能不同。

### 2.2 正确构造流程（必须照做）

```
1. query_metadata(form_id)              → 拿到 Key / MustInput=1 / Extends
2. query_bill_json 找一张同类现有单据的编号
3. view_bill(form_id, number=...)       → 看真实 payload 长什么样（含分录结构）
4. 以它的形状为模板，替换业务字段
5. save_bill(...)                       → 读 Result.ResponseStatus.IsSuccess
```

**为什么要第 3 步**：`query_metadata` 只给字段清单，不给"分录数组的键名"和
"关联字段该传 FNumber 还是 FID"。`view_bill` 返回的嵌套结构是唯一可靠的模板。

### 2.3 更新已有单据

`save_bill` 同时承担新增和更新。**是否覆盖未传字段、如何指定"只更新这些字段"取决于
该表单的保存策略，本文不做断言**——要更新已有单据时，先确认：是整张单全量提交，
还是可以用增量提交。验证方式仍然是 `view_bill` 取回完整结构 → 改需要变的字段 →
整体 `save_bill`，然后用 `view_bill` 复核未改字段是否还在。

---

## 3. 批量动作（submit / audit / unaudit / delete）

骨架完全一致，只有目标状态不同：

```python
# 按编号（最常见的路径）
submit_bill(form_id="SAL_SaleOrder", numbers="XSDD001,XSDD002")
audit_bill(form_id="SAL_SaleOrder",  numbers="XSDD001,XSDD002")

# 按内码（当编号不唯一或不知道编号时）
audit_bill(form_id="SAL_SaleOrder", ids="100001,100002")
```

**不要假设批量操作是原子的。** `Errors[]` 的元素形状是实测过的
（`{"FieldName", "Message", "DIndex"}`，见 `references/shared/common-errors.md`），但"`IsSuccess: false`
时到底哪几张成功、哪几张失败"没有统一的保证。两种可能都存在：

- 部分成功：已经成功的单据**真的落库了**；
- 全量回滚：一张都没生效。

**在没有核实之前，按"可能已部分生效"处理**——因为按"全失败了"去重试，代价是把
已经成功的再执行一遍（`unaudit` / `delete` 尤其危险）。正确顺序是：

1. 用 `Errors[].Message` 判断失败原因（是字段错误还是状态错误）；
2. 用 `query_bill_json` 按单号回查这批单据的**当前** `FDocumentStatus`；
3. 只对"状态仍是动手前那个"的单据重新执行。

---

## 4. `execute_operation` —— 命名操作

`op_number` 是金蝶的**操作标识**，不是任意字符串。工具文档给出的常用值是
`Forbid`（禁用）与 `Enable`（反禁用）。

```python
execute_operation(form_id="BD_MATERIAL", op_number="Forbid", numbers="MAT001")
```

- **不要猜 `op_number`**。拼错的标识不会"什么都不做"，而是返回错误；更糟的是某些
  部署上同名操作语义不同。可用取值应来自该表单真实存在的**业务操作标识**
  （`query_metadata` 返回的操作列表，或 K3Cloud 界面对应按钮的标识），
  而不是从别的表单照搬。
- 这个工具对 `op_number` **不做白名单校验**，会原样转发——所以校验责任在调用方。

---

## 5. `push_bill` —— 下推

```python
push_bill(
    form_id="SAL_SaleOrder",          # 源单表单
    numbers="XSDD001",                # 源单编号
    target_form_id="SAL_DELIVERYNOTICE",   # 可选：不填则由转换规则决定
    custom_params='{"FDate":"2026-03-01"}' # 可选：字符串，服务端解析成对象
)
```

要点：

- `rule_id` 为空时用默认转换规则；**多规则并存时必须显式给 `rule_id`**，否则拿到的
  可能不是你以为的那条规则。
- `target_org_id` 默认 `"0"`，表示跟随源单组织；跨组织下推要显式给目标组织内码。
- `custom_params` 是 **JSON 字符串**，服务端 `json.loads` 后放进 `CustomParams`。
  语法错误会被拦截并返回 `{"error": "Invalid JSON in custom_params: ..."}`。
- 结果是**新建的目标单据**，不会自动提交/审核——按需再走 `submit_bill` / `audit_bill`。

---

## 6. 验证写操作是否真的成功

**不要只看工具"没有报错"。** 顺序是：

1. 读响应：`Result.ResponseStatus.IsSuccess` 必须为 `true`。
2. 读业务实体：成功时响应里会有逐张单据的回执（**键名与层级随接口/版本变化**，
   常见位置是 `Result.ResponseStatus.SuccessEntitys`，但不要写死）。先实际调一次、
   把返回看一遂，再从里面取新建/变更单据的编号与内码作为后续步骤的输入。
3. **回查一次**：`view_bill(form_id, number=<编号>)` 或
   `query_bill_json(filter_string="FBillNo = '<编号>'")`，确认：
   - 单据存在且 `FDocumentStatus` 是你期望的状态；
   - 关键金额/数量字段与预期一致（这是发现"字段被静默忽略"的唯一手段）。

第 3 步不能省。写入工具返回成功但某字段没生效（例如传了只读字段、或关联字段用了
错误的键）是常见形态，且**不一定报错**。
