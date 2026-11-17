# 本部署私有笔记（模板）

> **用法**：把本文件复制成 `references/this-deployment.md`（**不要提交**，已在 `.gitignore` 中），
> 再把你自己部署的实测事实填进去。Agent 后续会话用
> `skill_view(name="kingdee-k3cloud", file_path="references/this-deployment.md")` 读取即可，
> 不必每次重新做一轮 `query_metadata` 探索。
>
> 为什么单独一个文件：通用字段知识适合贡献回本仓库（`verified-fields.md` 等），
> 但**公司名、客户名、员工姓名、真实单据号、内部导出目录**这类内容属于你的部署私有数据，
> 提交到公开仓库等于对外披露。

## 部署基本信息

| 项 | 值 |
|---|---|
| ERP 地址 | `https://<你的域名>/k3cloud/` |
| 账套 ID | `<AcctID>` |
| 销售组织全称 | `<公司全称>` |
| 导出目录 `KD_EXPORT_DIR` | `<绝对路径>`（`query_bill_to_file` / `query_bill_range` 的 `output_path` 必须在此目录内） |

## 表单 ID 核对结果

逐个 `query_metadata` 过一遍，把"本部署实际可用"的 ID 记下来。大小写敏感，
`BD_Customer` 与 `BD_CUSTOMER` 失败方式一样（都报"业务对象不存在"）。

| 中文 | 本部署实际 ID | 备注 |
|---|---|---|
| 销售订单 | `SAL_SaleOrder` | |
| 客户 | `<BD_Customer 或 BD_CUSTOMER>` | ← 很多部署是全大写 |
| 物料 | `BD_MATERIAL` | |
| 销售出库单 | `SAL_OUTSTOCK` | |
| 采购订单 | `PUR_PurchaseOrder` | |
| 库存查询 | `<STK_Inventory 或其它>` | |
| 其他入库单 | `<待确认>` | 不要猜，`query_metadata` 或问用户 |

**不存在的表单**（试过报 `业务对象不存在`，MsgCode 4）：`<列出你踩过的 ID>`。
不要用"看起来像"的相邻 ID 代替——会同样失败并浪费一轮。

## 自定义字段前缀

本部署的自定义字段前缀是：`<F_XXX_>`、`<F_YYY_>`。

用 `query_metadata(form_id)` 里 `Key` 以该前缀开头的字段逐个登记。典型需要映射的：

| 用户口径 | 本部署 field_keys | 备注 |
|---|---|---|
| 出库状态 | `<F_XXX_OutStatus>` | 枚举值：`A` / `B` 各代表什么 |
| 区域 | `<F_XXX_ASSISTANT.FDataValue>` | 辅助资料必须 `.FDataValue` |
| 销售方式 | `<F_YYY_XSFS.FDataValue>` | 同上 |
| 分类（业务大类） | `<F_XXX_BigClass.FName>` | 与"存货类别"不是一回事 |
| 仓库（表体） | `<FSOStockId.FName 或 F_XXX_Warehouse>` | |

## 销售订单默认 28 列：本部署校准

`verified-fields.md` §「销售订单默认 28 列网格」给的是标准列 + 作者环境的自定义列。
把其中**自定义列**换成你自己的，然后实测一次确认全部返回非空：

```
<粘贴你校准后的完整 field_keys 串>
```

实测日期：`<YYYY-MM-DD>`；样本行数：`<N>`；返回全非空的列：`<N>/28`。

## 真实单据的语义样例

只记**形状**，不要记客户名/员工名。例如：

- 单据编号格式：`XSDD` + 8 位数字（示例：`XSDD00000000`）
- 单据状态：绝大多数是 `C`（已审核）；`Z` 是暂存草稿
- 数量单位：`片` / `套` / `个`
- `F_KDF_XSFS`（销售方式）可能为空——**空值是数据，不是键名错**

## 本部署踩过的坑

| 现象 | 原因 | 解决 |
|---|---|---|
| `<错误原文>` | `<为什么>` | `<怎么写>` |

判断键名对不对看**是否报 500**；判断数据有没有看**是否 null**。两者不要混为一谈。
