# Kingdee K3Cloud ERP Skill

[English](README.en.md) | [中文](README.md)

[![CI](https://github.com/adamzhang1987/kingdee-k3cloud-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/adamzhang1987/kingdee-k3cloud-skill/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/adamzhang1987/kingdee-k3cloud-skill)](https://github.com/adamzhang1987/kingdee-k3cloud-skill/releases/latest)

面向支持 Skill 机制的 AI Agent（**Hermes Agent**，以及 Claude Code、Openclaw 等）的金蝶云星空 ERP Skill，把「哪个表单用哪个字段、怎么查最省 token」这类踩坑经验直接注入 Agent，大幅减少字段猜测导致的 500 错误和试错往返。

**核心价值：**
- **减少试错**：内置各模块已验证字段名与字段级陷阱（`references/shared/field-reference.md`），避免因猜字段名触发金蝶 500 错误
- **对象字典（三层下钻）**：`objects/index.md` 查中文名 → `form_id` **+ 排序键**；`objects/<域>.md` 看实体结构；`objects/fields/<form_id>.md` 看这张单的**全部字段（含明细）**。覆盖含供应链在内的全部 ERP 模块；`form_id` 与物理表名无函数关系（`T_SAL_ORDER` → `SAL_SaleOrder`），字典里带 `✅` 的是对活账套实测过的值
- **排序键随单据给**：翻页/导出必须传 `order_string`，否则 `OFFSET` 翻页会重行/漏行且行数还对得上。每张单据的主键已推导好（物料是 `FMATERIALID ASC`，不是 `FID ASC`），直接抄
- **封装你自己的二开知识**：每家金蝶部署都有不同的自定义字段（`F_` 前缀）和业务流程——`references/shared/object-model.md` 教 Agent 用 `query_metadata` 发现你的实际字段结构，并沉淀成可复用的知识，而不是写死某一家公司的字段
- **完整工作流**：经营日报、客户查询、销售/库存分析、订单追踪等场景的最优查询路径已预置好

> **只用纯 MCP 客户端（Claude Desktop、Cursor、Cline、Cherry Studio 等不支持 Skill 机制）？** 直接配置 [kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp) 也能用全部 15 个工具——本 Skill 是可选增强，不是前提条件；但少了它，Agent 需要自己反复试错才能摸清字段名。

## 前提条件

本 Skill 需配合金蝶云星空 MCP Server 使用，推荐 [kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp)。

**整体架构：**
```
支持 Skill 的 Agent（安装本 Skill）
       │ 知识注入（表单ID、字段名、工作流）
       ↓
Agent + MCP 工具（query_bill_json、view_bill 等）
       │ Kingdee Web API
       ↓
金蝶云星空 K3Cloud
```

> MCP Server 本身兼容所有支持 MCP 协议的客户端（Claude Desktop、Cursor、Cline 等）。本 Skill 面向支持 Skill 机制的 AI Agent（**Hermes Agent** 为首选适配目标），为其提供额外的领域知识注入。

- **Skill（本项目）** = 知识库 + 工作流决策树，让 Agent 自动掌握正确的 API 用法，避免字段名错误
- **MCP Server** = 执行引擎，提供 15 个实际的 API 工具，适用于所有 MCP 客户端

两者可分别使用，但在支持 Skill 的 Agent 中组合使用效果最佳。

## 安装方式

### 方式一：Hermes Agent（推荐）

**不把文件拷进 Hermes 源码树**，而是用 `skills.external_dirs` 从仓库外加载——这样 `git pull`
上游更新即自动生效，私有部署笔记也不会混进公开仓库。

编辑 `~/.hermes/config.yaml`：

```yaml
skills:
  external_dirs:
    - /path/to/kingdee-k3cloud-skill
```

重启 Hermes 后，本 Skill 会出现在技能索引、`skills_list`、`skill_view` 和
`/kingdee-k3cloud` 斜杠命令里。

> 优先级：`project > local (~/.hermes/skills) > skills.create_dir > external_dirs`。
> 如果 `~/.hermes/skills/` 下有同名 skill，它会**遮蔽**这里的版本——先删掉本地那份。

部署私有事实（公司名/客户名/表单 ID 验证结果/导出目录等）写到
`references/shared/account-facts.md`。该文件已在 `.gitignore` 中，也不会进入
`.skill` 分发包；缺失时 Skill 按正常路径运行，不会报错。

### 方式二：手动安装到 profile skills 目录

1. 前往 [Releases 页面](https://github.com/adamzhang1987/kingdee-k3cloud-skill/releases/latest)，下载 `kingdee-k3cloud.skill`
2. 解压后放入 Agent 的 skills 目录（例如 Hermes 为 `~/.hermes/skills/`）
3. 重启 Agent 使 skill 生效

### 方式三：从源码安装

```bash
git clone https://github.com/adamzhang1987/kingdee-k3cloud-skill.git
cd kingdee-k3cloud-skill
make build     # 生成 kingdee-k3cloud.skill
```

然后把产物放进 Agent 的 skills 目录；也可以在 Hermes 里直接用上面的
`skills.external_dirs` 指向 clone 出来的目录。

## 快速开始

1. 先按 [kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp#快速开始) 的说明配置好 MCP Server（5 个环境变量）
2. 按上方「安装方式」把本 Skill 放进 Agent 的 skills 目录，重启 Agent
3. 直接用自然语言提问，Agent 会自动查阅 `SKILL.md` 决策树选用正确的表单 ID 和字段名，例如：
   - 「生成今天的经营日报」
   - 「查一下 XX 客户最近的订单」
   - 「这个月哪些物料库存低于安全线」

无需额外配置——Skill 触发是自动的，Agent 会根据请求内容自行判断是否需要加载。

## 目录结构

参考文件按**职责**分四层，一个文件只负责一类问题：

```
kingdee-k3cloud/
├── SKILL.md                       # 入口：路由表 + 业务硬规则 + 最贵的坑
├── scripts/
│   └── read_mcp_result.py         # 解包溢出结果文件
└── references/
    ├── rules/                     # 口径层：业务规则，唯一事实来源
    │   ├── sales-business-rules.md    # 状态默认值 / 字段选型 / 净销售 / 分类层级
    │   └── org-structure.md           # 公司简称 → 组织全称 / 持股 / 板块
    ├── shared/                    # 通用层：跨任务共用的方法与契约
    │   ├── object-model.md            # 元数据三层结构 / form_id 从哪来 / 键名大小写
    │   ├── field-reference.md         # 字段可用性、禁用清单、命名陷阱
    │   ├── clarification-rules.md     # 条件不明先问
    │   ├── delivery-rules.md          # 结果块 / 文件交付
    │   ├── large-query-strategy.md    # 跨度 → 工具 → 完整性校验
    │   ├── mcp-result-contract.md     # 返回值形状 / 金额核对闸门
    │   ├── filter-string-forms.md     # 过滤条件两种写法
    │   ├── common-errors.md           # 报错原文 → 根因 → 下一步
    │   └── account-facts.md           # 本账套事实库（私有，不在分发包内）
    ├── workflows/                 # 流程层：一个任务一个文件
    │   ├── daily-report-workflow.md
    │   ├── sales-analysis-workflow.md
    │   ├── periodic-report-workflow.md
    │   ├── inventory-analysis-workflow.md
    │   ├── order-tracking-workflow.md
    │   ├── export-and-pivot-workflow.md
    │   ├── reconciliation-workflow.md
    │   ├── customer-query-guide.md
    │   ├── gl-voucher-guide.md
    │   ├── write-operations.md
    │   ├── report-example.md
    │   ├── material-attribute-join.md
    │   └── material-code-segments.md
    └── objects/                   # 对象层：本账套对象字典（私有，由脚本生成）
        ├── README.md                  # 用法 / 覆盖范围 / 重新生成
        ├── index.md                   # 全账套 1750 个对象：中文名 → form_id / 表 / 日期状态键
        ├── verified_form_ids.json     # 实测验证过的 form_id（表名推不出来的那些）
        ├── production-mgmt.md …       # 一个业务域一个文件（17 个，含 4 个供应链域）
        └── fields/
            └── <form_id>.md           # 一个对象一份：全部字段，按实体分节（755 个）
```

`objects/` 由 `scripts/build_object_dictionary.py` 从 ERP「元数据导出」生成，
含本账套真实表名，**不进版本库、不进分发包**；缺失时 Agent 直接走 `query_metadata`。

字段文件按**实体**分节是这个设计的核心：`## 1. 单据头` 是组织/客户/日期，
`## 2. 单据体` 是物料/数量/单价/金额/税额（**明细就在这里**）。判断一个键属于哪一层
看节标题即可，不必记 `_H` / `_D` 后缀规律 —— 金蝶的部署里反例很多。

每个实体小节同时标出**主键**，三处都用它：`count_bill` 的 `key_field`、查到
`order_string`、以及代码里翻页去重。

## 覆盖场景

- **ERP 数据查询**：销售订单、采购订单、库存、物料、客户、供应商、应收应付、收付款、费用报销、生产订单、固定资产
- **经营日报生成**：标准 5 步查询流程，最优 token 路径
- **客户信息管理**：客户查询、生日筛选、类别/专员映射
- **单据操作**：创建、提交、审核、反审核、下推
- **错误排查**：字段名验证、`form_id` 查表、日期/状态键大小写、500 错误处理、数据量控制
- **对象定位**：只知道中文单据名时，从对象字典查到 `form_id` 候选与表名

## 设计理念

采用 **Progressive Disclosure（渐进式披露）** 分层设计：

| 层级 | 内容 | 加载时机 |
|------|------|---------|
| Level 1 | Skill name + description | 始终在上下文中 |
| Level 2 | SKILL.md（路由 + 硬规则 + 最贵的坑） | Skill 触发时加载 |
| Level 3 | `references/rules` / `shared` / `workflows` / `objects` | 按需加载，一次一个文件 |

四层的分工只有一条判据：**一个文件只负责一类问题**。字段**是否可用**在
`shared/field-reference.md`，字段**该不该用**在 `rules/`，字段**在哪张单上叫什么**
在本账套的 `objects/`。同一判据不写两份，写完用 `make refs` 校验所有引用路径可达。

## 贡献者

<a href="https://github.com/adamzhang1987/kingdee-k3cloud-skill/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=adamzhang1987/kingdee-k3cloud-skill" alt="Contributors" />
</a>

Made with [contrib.rocks](https://contrib.rocks).

## License

[Apache-2.0](LICENSE) © Adam Zhang

> ClawHub 分发版本使用 MIT-0（符合 ClawHub 注册政策）；源码仓库维持 Apache-2.0。
