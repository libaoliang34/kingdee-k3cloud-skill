#!/usr/bin/env python3
"""Rewrite reference citations to the layered paths under `kingdee-k3cloud/`.

Citations in this skill come in three shapes and all three must end up pointing at
the same file:

    `sales-business-rules.md`           bare basename (most common)
    `references/account-facts.md`       old flat prefix
    ../shared/field-reference.md        already relative to a subdirectory

A citation is a *load instruction* here: the agent turns it into
`skill_view(name, file_path=...)`, so a stale path fails at runtime rather than
merely looking untidy.  That is why this is a script and not hand edits.

Usage:
    python3 scripts/relink_references.py            # apply
    python3 scripts/relink_references.py --check    # report only
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path("kingdee-k3cloud")

# 文件名 -> 新目录。键是文件名（含扩展名），值是相对 skill 根的目录。
LAYER = {
    # 规则层：业务口径，唯一事实来源
    "sales-business-rules.md": "rules",
    "org-structure.md": "rules",
    # 通用层：跨业务流程共用的方法、契约、陷阱
    "clarification-rules.md": "shared",
    "delivery-rules.md": "shared",
    "field-reference.md": "shared",
    "filter-string-forms.md": "shared",
    "large-query-strategy.md": "shared",
    "mcp-result-contract.md": "shared",
    "common-errors.md": "shared",
    "account-facts.md": "shared",
    "object-model.md": "shared",
    # 流程层：一个任务一个文件
    "daily-report-workflow.md": "workflows",
    "sales-analysis-workflow.md": "workflows",
    "periodic-report-workflow.md": "workflows",
    "inventory-analysis-workflow.md": "workflows",
    "order-tracking-workflow.md": "workflows",
    "export-and-pivot-workflow.md": "workflows",
    "reconciliation-workflow.md": "workflows",
    "customer-query-guide.md": "workflows",
    "gl-voucher-guide.md": "workflows",
    "write-operations.md": "workflows",
    "report-example.md": "workflows",
    "material-attribute-join.md": "workflows",
    "material-code-segments.md": "workflows",
}

# 目录名 -> 对象字典文件名，保持原样（这些由生成脚本写入）
OBJECT_FILES = sorted(p.name for p in (ROOT / "references" / "objects").glob("*.md"))


def target_of(name: str) -> str | None:
    if name in LAYER:
        return f"references/{LAYER[name]}/{name}"
    if name in OBJECT_FILES:
        return f"references/objects/{name}"
    return None


# `references/objects/x.md` / `references/x.md` / `../shared/x.md` / `x.md`
CITATION = re.compile(
    r"(?<![\w/.-])"
    r"(?:\.\./)?(?:references/(?:rules/|shared/|workflows/|objects/)?)?"
    r"([a-z0-9][a-z0-9-]*\.md)"
)


def fix_line(line: str, here: Path) -> str:
    def repl(m: re.Match) -> str:
        name = m.group(1)
        dest = target_of(name)
        if dest is None:
            return m.group(0)  # SKILL.md / README.md / 外部链接，不动
        # 原引用多半已经带反引号；把它一起吃掉再统一补一对，避免 ``
        start, end = m.start(), m.end()
        if start > 0 and line[start - 1] == "`":
            start -= 1
        if end < len(line) and line[end] == "`":
            end += 1
        return f"`{dest}`"

    return CITATION.sub(repl, line)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)

    changed = []
    for path in sorted(ROOT.rglob("*.md")):
        here = path.parent.relative_to(ROOT)
        if not here.parts:
            here = Path(".")
        original = path.read_text(encoding="utf-8")
        lines = original.splitlines(keepends=True)
        out = []
        for line in lines:
            if line.lstrip().startswith(("```", "    ")):
                out.append(line)
                continue
            out.append(fix_line(line, here))
        new = "".join(out)
        if new != original:
            changed.append(path)
            if not args.check:
                path.write_text(new, encoding="utf-8")

    for p in changed:
        print(("would fix " if args.check else "fixed ") + str(p))
    print(f"{len(changed)} file(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
