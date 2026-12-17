#!/usr/bin/env python3
"""Validate that every `references/....md` citation in the skill resolves to a file.

A stale citation is not cosmetic here: the agent turns it into
`skill_view(name, file_path=...)`, so a wrong path is a failed tool call in the middle
of a user's task.  This runs in CI (`make check`) and fails loudly.

Usage:
    python3 scripts/check_references.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL = Path("kingdee-k3cloud")
CITATION = re.compile(r"`(references/[A-Za-z0-9_./-]+\.md)`")

# 允许缺失：账套私有文件，按设计不进版本库
OPTIONAL = {
    "references/shared/account-facts.md",
    "references/shared/deployment-facts.md",
    "references/shared/deployment-notes.md",
}
OPTIONAL_PREFIX = "references/objects/"


def main() -> int:
    missing: list[tuple[Path, str]] = []
    optional_hits = 0
    total = 0
    for path in sorted(SKILL.rglob("*.md")):
        text = path.read_text(encoding="utf-8")
        for cite in set(CITATION.findall(text)):
            total += 1
            target = SKILL / cite
            if target.is_file():
                continue
            if cite in OPTIONAL or cite.startswith(OPTIONAL_PREFIX):
                optional_hits += 1
                continue
            missing.append((path, cite))

    for path, cite in missing:
        print(f"BROKEN  {path}: `{cite}`")
    print(
        f"{total} citation(s) over {len(list(SKILL.rglob('*.md')))} file(s); "
        f"{optional_hits} optional (private, expected absent); {len(missing)} broken",
        file=sys.stderr,
    )
    return 1 if missing else 0


if __name__ == "__main__":
    raise SystemExit(main())
