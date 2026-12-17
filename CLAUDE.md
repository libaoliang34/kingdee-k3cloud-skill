# Claude Code 工作指南 — kingdee-k3cloud-skill

## 项目概述

金蝶云星空 Claude Code Skill，提供查询模板、字段验证、工作流指南。通过 GitHub Release 分发 `.skill` 文件。

## 每次 commit & push 后的版本检查

完成修改并推送后，**必须主动判断**是否需要升版本号和发布，不要等用户询问。

| 变更类型 | 版本策略 | 是否 Release |
|---------|---------|-------------|
| 新增 workflow / 决策树 / 重要操作指南 | minor bump（1.1.x → 1.2.0） | 是 |
| 修正错误字段名 / 修正错误说明 | patch bump（1.2.0 → 1.2.1） | 是 |
| 仅修改排版 / 格式 / 标点 | 不变 | 否 |

### 发布步骤

1. 更新 `registry.json` 中 `version`
2. `git add registry.json && git commit`
3. `git tag vX.Y.Z && git push origin main vX.Y.Z`
   （**一条命令同推 main 与 tag**：分两次推会让 CI 在 tag 尚不存在时就跑，CHANGELOG 里新增的 `compare/vX.Y.Z...` 链接会被链接检查判为 404）
   → 触发 GitHub Actions release workflow → 打包 `.skill` 并创建 GitHub Release

## 关键文件

| 文件 | 说明 |
|------|------|
| `kingdee-k3cloud/SKILL.md` | 主技能文件，LLM 操作入口（路由 + 硬规则 + 最贵的坑） |
| `kingdee-k3cloud/references/rules/` | 业务口径，唯一事实来源 |
| `kingdee-k3cloud/references/shared/` | 跨任务通用的方法与契约 |
| `kingdee-k3cloud/references/workflows/` | 一个任务一个文件 |
| `kingdee-k3cloud/references/objects/` | **账套私有**对象字典，脚本生成，gitignore + 打包排除 |
| `scripts/build_object_dictionary.py` | 从 `resources/*.html`（ERP 元数据导出）生成对象字典 |
| `scripts/probe_form_ids.py` | 对活账套探名，生成 `verified_form_ids.json`（表名推不出 `form_id`） |
| `scripts/mcp_probe.py` | 上面两个脚本共用的最小 MCP 客户端（纯标准库） |
| `scripts/check_references.py` | 校验所有 `references/...` 引用可达（`make refs`） |
| `scripts/package_skill.sh` | 打 `.skill`，含私有文件泄漏反向校验 |
| `registry.json` | 版本号，Skill 注册表读取 |

## 分层约定（改文档前先看）

一个文件只负责一类问题：

- 字段**是否可用 / 会不会 500** → `kingdee-k3cloud/references/shared/field-reference.md`
- 字段**该不该用 / 算不算换货** → `kingdee-k3cloud/references/rules/`
- 字段**在哪张单上叫什么 / form_id 怎么拼** → `kingdee-k3cloud/references/objects/`（或 `query_metadata`）
- 某任务**怎么做** → `kingdee-k3cloud/references/workflows/`

同一判据不写两份：找到 owner 文件、在那里改，其余位置只引用路径。改完跑 `make refs`。

**引用一律写完整路径** `` `references/<层>/<文件>.md` ``，不写裸文件名 —— Agent 会把
引用直接变成 `skill_view(file_path=...)`，裸名在分发包里解析不到。

## 与 mcp repo 的关系

`kingdee-k3cloud-mcp` 新增或变更 MCP tool 后，需同步更新本 repo 的 SKILL.md 决策树或 references 文档，并评估是否需要 minor bump。
