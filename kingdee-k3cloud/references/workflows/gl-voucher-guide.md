# 凭证查询指南 GL_VOUCHER

> **本文件负责：** `GL_VOUCHER` 这一张表单的字段体系（表头 / 分录）、常用查询示例、
> 禁用字段。
>
> **本文件不负责：** 业务口径（→ `references/rules/sales-business-rules.md`）、字段通用陷阱
> （→ `references/shared/field-reference.md`）、查询策略（→ `references/shared/large-query-strategy.md`）。
>
> ⚠️ 以下规则仅适用于 GL_VOUCHER（总账凭证）

凭证是总账模块的核心单据，记录财务借贷分录。与业务单据不同，凭证有自己的字段体系，且行级字段（分录）与表头字段需分开理解。

---

## 常用字段

> ⚠️ **凭证编号字段名有两种，必须先验再写。** 实测中存在两种部署：
>
> | 部署 | 凭证编号字段 | 验证方式 |
> |---|---|---|
> | A 类 | `FNumber` | `query_metadata("GL_VOUCHER")` 后 `Key` 含 `FNumber` |
> | B 类 | `FBillNo` | `Key` 含 `FBillNo` |
>
> 两者**不会同时存在**。下面示例统一用 `<凭证编号字段>` 占位，第一次查询前用
> `query_metadata("GL_VOUCHER")` 确定到底是哪一个，再替换。写错的那个会报
> `元数据中标识为X的字段不存在`。

### 表头字段

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FID` | 凭证内码 | 多数表单的主键；如无则用 `query_metadata` 找实际主键 |
| `<凭证编号字段>` | 凭证编号 | `FNumber` 或 `FBillNo`，见上方说明 |
| `FDate` | 凭证日期 | 会计期间内的业务日期 |
| `FPeriod` | 会计期间 | 格式 `YYYYMM`，如 `202601` |
| `FYear` | 会计年度 | 如 `2026` |
| `FVoucherGroupID.FName` | 凭证字号 | 记账凭证/收款凭证/付款凭证等 |
| `FDocumentStatus` | 凭证状态 | A=创建, B=已提交, C=已审核 |
| `FAttachments` | 附件张数 | |
| `FCreatorId.FName` | 制单人 | |
| `FApproverId.FName` | 审核人 | |
| `FApproveDate` | 审核日期 | |

### 分录行字段（表体）

> 凭证每行对应一条借贷分录，同一凭证编号会返回多行。

| 字段名 | 含义 | 备注 |
|--------|------|------|
| `FEntryID` | 分录内码 | |
| `FSeq` | 行序号 | |
| `FAccountID.FNumber` | 科目编码 | 如 `1002`（银行存款） |
| `FAccountID.FName` | 科目名称 | |
| `FExplanation` | 摘要 | |
| `FDebit` | 借方金额 | 为 0 时表示贷方分录 |
| `FCredit` | 贷方金额 | 为 0 时表示借方分录 |
| `FCurrencyID.FName` | 币别 | |
| `FExchangeRate` | 汇率 | 本位币时为 1 |

---

## 查询示例

### 查询某期间凭证列表

```
query_bill_json(
    form_id="GL_VOUCHER",
    field_keys="<凭证编号字段>,FDate,FPeriod,FDocumentStatus,FCreatorId.FName,FApproverId.FName",
    filter_string="FPeriod='202601'",
    order_string="<凭证编号字段> ASC",
    top_count=200
)
```

### 查询凭证分录明细（含借贷金额）

```
query_bill_json(
    form_id="GL_VOUCHER",
    field_keys="<凭证编号字段>,FDate,FSeq,FAccountID.FNumber,FAccountID.FName,FExplanation,FDebit,FCredit",
    filter_string="FPeriod='202601' AND FDocumentStatus='C'",
    order_string="<凭证编号字段> ASC, FSeq ASC",
    top_count=500
)
```

### 按科目查询借贷发生额

```
query_bill_json(
    form_id="GL_VOUCHER",
    field_keys="<凭证编号字段>,FDate,FAccountID.FNumber,FAccountID.FName,FExplanation,FDebit,FCredit",
    filter_string="FPeriod='202601' AND FAccountID.FNumber like '1002%'",
    order_string="FDate ASC"
)
```

---

## 注意事项

- **借贷平衡**：每张凭证的借方合计应等于贷方合计，若查询结果不平衡，说明过滤条件截断了部分分录行
- **按凭证汇总**：分录是行级字段，需按凭证编号字段（`FNumber` 或 `FBillNo`，见开头）分组后才能得到凭证级别的金额合计
- **FPeriod 格式**：过滤会计期间时使用 `'YYYYMM'` 字符串格式，如 `FPeriod='202601'`
- **未审核凭证**：`FDocumentStatus='A'` 表示草稿，`'C'` 表示已审核，财务报表统计通常只计 `'C'`

---

## ❌ 禁用字段

| 错误字段名 | 说明 |
|-----------|------|
| `FVoucherID` | 不一定存在；内码通常是 `FID`，先 `query_metadata` 确认 |
| `FAmount` | 不存在，金额用 `FDebit` / `FCredit` |
| `FTotalDebit` | 不存在，借方合计需按凭证编号字段分组求和 |
| `FSubsidiaryID` | 不存在，辅助核算信息在分录扩展字段中 |

> `FNumber` / `FBillNo` **不在本表**：两者是否可用取决于部署，见文件开头的验证说明。
