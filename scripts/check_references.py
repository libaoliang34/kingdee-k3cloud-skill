#!/usr/bin/env python3
"""Validate that every reference citation in the skill resolves to a real file.

Two classes of citation, and both are *load instructions* — the agent turns them into
`skill_view(name, file_path=...)`, so a stale path is a failed tool call mid-task, not a
cosmetic typo:

1. `references/<layer>/<file>.md`   written in any doc
2. `objects/fields/<form_id>.md`    written inside `references/objects/*.md`

Class 2 matters because the object dictionary links 800+ per-form field files; one
mismatch between a link and a generated filename silently sends the agent to another
form's fields — a wrong-answer bug, not a 404.

Runs in CI (`make refs`) and fails loudly.

Usage:
    python3 scripts/check_references.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL = Path("kingdee-k3cloud")
OBJECTS = SKILL / "references" / "objects"

# 通用引用：`references/...` 形式
CITATION = re.compile(r"`(references/[A-Za-z0-9_./-]+\.md)`")
# 对象字典内部引用：`objects/fields/<form>.md` 与 `objects/<domain>.md`。
# 名字里可能有 `__`（同名对象去重时拼了业务域），所以用非贪婪的「到反引号为止」匹配，
# 不要用字符类 `[A-Za-z0-9_.-]+` —— 它会把 `a__b` 匹配成 `a_` 再要求 `.md`，结果
# 报出一堆并不存在的文件名。
OBJECT_CITATION = re.compile(r"`(objects/(?:fields/)?[^`\s]+\.md)`")

# 允许缺失：账套私有文件，按设计不进版本库
OPTIONAL = {
    "references/shared/account-facts.md",
    "references/shared/deployment-facts.md",
    "references/shared/deployment-notes.md",
}
OPTIONAL_PREFIX = "references/objects/"

# 文档里用作示意而非真实链接的占位符
PLACEHOLDERS = {
    "objects/fields/<form_id>.md",
    "objects/<form_id>.md",
    "objects/<域>.md",
    "objects/<业务域>.md",
}


def check_general() -> tuple[list[tuple[Path, str]], int, int]:
    missing: list[tuple[Path, str]] = []
    optional_hits = 0
    total = 0
    for path in sorted(SKILL.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for cite in set(CITATION.findall(text)):
            total += 1
            if (SKILL / cite).is_file():
                continue
            if cite in OPTIONAL or cite.startswith(OPTIONAL_PREFIX):
                optional_hits += 1
                continue
            missing.append((path, cite))
    return missing, optional_hits, total


def check_object_links() -> tuple[list[tuple[Path, str]], int]:
    """`references/objects/**/*.md` 里的相对链接必须落到真实文件。

    这些链接写成 `objects/fields/<form>.md`（相对 skill 根的写法，便于人在 SKILL.md
    与对象字典之间跳转），而本轮目录就是 `references/objects/`，所以要去掉前缀再拼。
    """
    if not OBJECTS.is_dir():
        return [], 0
    missing: list[tuple[Path, str]] = []
    total = 0
    for path in sorted(OBJECTS.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for cite in set(OBJECT_CITATION.findall(text)):
            if cite in PLACEHOLDERS:
                continue
            total += 1
            rel = cite[len("objects/"):] if cite.startswith("objects/") else cite
            if not (OBJECTS / rel).is_file():
                missing.append((path, cite))
    return missing, total


def main() -> int:
    missing, optional_hits, total = check_general()
    obj_missing, obj_total = check_object_links()
    missing += obj_missing

    for path, cite in missing:
        print(f"BROKEN  {path}: `{cite}`")
    print(
        f"{total + obj_total} citation(s) over {len(list(SKILL.rglob('*.md')))} file(s)"
        f" ({total} layer refs, {obj_total} object links); "
        f"{optional_hits} optional (private, expected absent); {len(missing)} broken",
        file=sys.stderr,
    )
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
