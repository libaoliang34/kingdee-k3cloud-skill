# 部署私有笔记（模板）

> **用法**：把本文件复制成 `references/deployment-notes.md`（**不要提交**，已在 `.gitignore` 中），
> 再把你自己部署的实测事实填进去。Agent 后续会话用
> `skill_view(name="kingdee-k3cloud", file_path="references/deployment-notes.md")` 读取即可，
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
| 导出目录 `KD_EXPORT_DIR` | `<绝对路径>`（可选项：只决定落盘位置；`output_path` 仍只能传纯文件名） |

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

## 分类值字典（四级分类）

> **为什么必须记：** 分类值的字面形态不可靠——`A1-UV`、`AT1BH` 看着像产品代号，
> 实际是四级分类值；`导入头`、`囊袋张力环` 看着像物料名，也是四级分类值。
> 不记字典，Agent 会把四级分类值误判成"物料名称里的产品代号"，改去写
> `FMaterialId.FName like` —— 结果错得静默无声（0 行或串到别的产品）。

取数方式（分页拉全后按四元组去重，注意服务端单次约 1 万行上限）：

```
form_id    = "BD_MATERIAL"
field_keys = "F_BGP_TEXT_BCN,F_BGP_TEXT_BCN2,F_BGP_TEXT_BCN3,F_BGP_TEXT_BCN4"
filter_string = "F_BGP_TEXT_BCN4 <> ''"
# 用 StartRow 翻页直到返回行数 < Limit
```

### 规模

| 级别 | 唯一值数 | 字段 |
|---|---:|---|
| 一级分类 | `<N1>` | `FMaterialId.F_BGP_TEXT_BCN` |
| 二级分类 | `<N2>` | `FMaterialId.F_BGP_TEXT_BCN2` |
| 三级分类 | `<N3>` | `FMaterialId.F_BGP_TEXT_BCN3` |
| 四级分类 | `<N4>` | `FMaterialId.F_BGP_TEXT_BCN4` |

### 一级分类（全部）

`<值1>`、`<值2>`、…

### 二级分类（按一级归组）

| 二级 | 归属一级 |
|---|---|
| `<值>` | `<值>` |

### 四级分类（按三级归组）

> 一级/二级取值少，可列全；三级/四级可能上百个，按三级分组列。

| 三级 | 四级值 |
|---|---|
| `<值>` | `<值1>`、`<值2>`、… |

### 异常行（值等于上级名）

探数据时留意这种行——四级值恰好等于三级名，说明 ERP 录入时没填最末级：

```
三级 `<X>` / 四级 `<X>`
```

## 销售订单默认 29 列：本部署校准

`verified-fields.md` §「销售订单默认 29 列网格」给的是标准列 + 作者环境的自定义列。
把其中**自定义列**换成你自己的，然后实测一次确认全部返回非空：

```
<粘贴你校准后的完整 field_keys 串>
```

实测日期：`<YYYY-MM-DD>`；样本行数：`<N>`；返回全非空的列：`<N>/29`（若某自定义列在
本部署不存在，改成 `F_XXX_*` 对应键后仍是 29 个位置）。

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
