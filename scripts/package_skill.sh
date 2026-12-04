#!/usr/bin/env bash
#
# 打包 `.skill` 分发包（Makefile `build` 与 release workflow 共用这一份逻辑）。
#
# 为什么需要这个脚本：`zip -r .` 会打包目录里的**所有**文件，而 `.gitignore`
# 对 zip 完全无效。`references/this-deployment.md` 是本部署私有笔记（真实法人主体、
# 私有导出目录、实测单号），`bill_numbers.json` / `gl6602_mappings.json` 是客户
# 单据内码与费用/部门映射——这些一旦进了 GitHub Release 就是对公披露，且不可撤回。
#
# 所以：排除清单是**唯一事实来源**，打包后还要反向校验一遍，漏掉就构建失败
# （fail-loud，而不是产出一个"看起来正常"的泄漏包）。

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

skill_dir="kingdee-k3cloud"
out="kingdee-k3cloud.skill"

# 绝不能进入分发包的路径（相对 skill_dir）
private_paths=(
  "references/this-deployment.md"
  "bill_numbers.json"
  "gl6602_mappings.json"
)

# 噪声文件（存在也不影响正确性，只是没必要发出去）
noise_patterns=(
  "*/__pycache__/*"
  "*.pyc"
  ".DS_Store"
  "*/.DS_Store"
  ".git/*"
)

rm -f "$out"

exclude_args=()
for p in "${private_paths[@]}"; do
  exclude_args+=(-x "$p")
done
for p in "${noise_patterns[@]}"; do
  exclude_args+=(-x "$p")
done

(
  cd "$skill_dir"
  zip -r -q "../$out" . "${exclude_args[@]}"
)

# 反向校验：私有文件一个都不许出现在归档里
leaked=0
for p in "${private_paths[@]}"; do
  if unzip -Z1 "$out" | grep -Fxq "$p"; then
    echo "ERROR: 私有文件被打进分发包: $p" >&2
    leaked=1
  fi
done
if [ "$leaked" -ne 0 ]; then
  rm -f "$out"
  echo "已删除产出的 $out。请在 scripts/package_skill.sh 的 private_paths 中补充排除规则。" >&2
  exit 1
fi

echo "OK: $out ($(unzip -Z1 "$out" | wc -l) 个文件)"