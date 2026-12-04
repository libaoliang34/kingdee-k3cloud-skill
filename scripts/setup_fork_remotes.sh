#!/usr/bin/env bash
#
# 一次性配置脚本：把推送目标指向 fork，并装好「禁止推送 upstream」的钩子。
#
# 为什么需要它：`.git/hooks/*` 不随仓库分发，换一台机器重新 clone 后保护会丢。
# 本脚本可以随时重跑（幂等），用来在新克隆上恢复同一套配置。
#
# 用法：
#   ./scripts/setup_fork_remotes.sh                     # 用默认 fork 地址
#   ./scripts/setup_fork_remotes.sh <fork-url> [upstream-url]

set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

fork_url="${1:-https://github.com/libaoliang34/kingdee-k3cloud-skill.git}"
upstream_url="${2:-https://github.com/adamzhang1987/kingdee-k3cloud-skill.git}"

echo "fork     = $fork_url"
echo "upstream = $upstream_url"

# --- 远端：origin = fork（推送目标），upstream = 作者仓库（只读镜像） ---
if git remote get-url origin >/dev/null 2>&1; then
  git remote set-url origin "$fork_url"
else
  git remote add origin "$fork_url"
fi

if git remote get-url upstream >/dev/null 2>&1; then
  git remote set-url upstream "$upstream_url"
else
  git remote add upstream "$upstream_url"
fi

# 默认推送目标固定为 fork；这样即使某个分支忘了设跟踪，`git push` 也不会打到上游。
git config remote.pushDefault origin

# --- 当前分支跟踪到 fork（远端分支不存在时，set-upstream 会在首次推送时建立）---
branch="$(git branch --show-current)"
if [ -n "$branch" ]; then
  git config "branch.$branch.remote" origin
  git config "branch.$branch.merge" "refs/heads/$branch"
  echo "已把分支 '$branch' 跟踪到 origin/$branch"
fi

# --- pre-push 护栏：拒绝任何指向 upstream 的推送 ---
hooks_dir="$(git rev-parse --git-path hooks)"
mkdir -p "$hooks_dir"
cat > "$hooks_dir/pre-push" <<'HOOK'
#!/usr/bin/env bash
# 两道护栏：
#   1) 禁止推送到 upstream（作者仓库，只读镜像）
#   2) 禁止推送 v* tag —— .github/workflows/release.yml 会在 fork 上真的创建
#      公开 Release 并上传 .skill 包，与"仅本地使用"的意图相反
# 确实需要时用 `git push --no-verify` 绕过。
url="$2"

case "$url" in
  *adamzhang1987/kingdee-k3cloud-skill*)
    echo "✗ 拒绝推送到 upstream（adamzhang1987/kingdee-k3cloud-skill）。" >&2
    echo "  本仓库的推送目标是 origin（libaoliang34/kingdee-k3cloud-skill）。" >&2
    echo "  如需向上游贡献：git push origin <branch>，再在 GitHub 从 fork 开 PR。" >&2
    exit 1
    ;;
esac

while read -r local_ref local_sha remote_ref remote_sha; do
  case "$remote_ref" in
    refs/tags/v*)
      echo "✗ 拒绝推送 tag $remote_ref。" >&2
      echo "  推送 v* tag 会触发 release.yml，在 fork 上创建公开 Release 并上传 .skill。" >&2
      echo "  仅想留个版本标记：git tag -a <tag> -m '...'（只打本地 tag，不推送）。" >&2
      echo "  确实要发布：git push --no-verify origin $remote_ref" >&2
      exit 1
      ;;
  esac
done
exit 0
HOOK
chmod +x "$hooks_dir/pre-push"

echo
echo "配置完成："
git remote -v
echo
echo "当前分支推送目标: origin/$(git branch --show-current)"
echo "已安装护栏: $hooks_dir/pre-push"