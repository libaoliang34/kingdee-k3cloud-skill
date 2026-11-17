#!/usr/bin/env python3
"""Extract the payload from a spilled MCP result file.

When an MCP client (Hermes, or any client that wraps oversized tool results) persists
a large result to disk, it writes
``f"{text}\n\n<mcp-result-metadata>\n{metadata}\n</mcp-result-metadata>\n"``,
so the layout is:

    line 1        the payload text itself -- for the query tools a complete JSON
                  object (``{"rows": [...], "row_count": N, ...}``), always one line
    line 2        blank
    line 3..n     an ``<mcp-result-metadata>`` block whose JSON holds the handler
                  envelope (``structuredContent`` / ``_meta``), with the same payload
                  repeated inside ``structuredContent.result``

Reading the file with a naive ``json.loads`` fails (the metadata block is not part of
line 1's JSON), and asking a model to re-derive the unwrapping each time is error-prone
-- hence this helper. It prefers the metadata envelope when present and falls back to the
first line, so both the real shape above and a bare inline JSON result work.

Usage:
    python read_mcp_result.py <spillover-file> [--pretty] [--head N]
    python read_mcp_result.py <spillover-file> --json

Exit codes: 0 payload printed, 1 file unreadable, 2 file has no recognizable payload.
Standard library only; no network, no vendor SDK.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

OPEN_TAG = "<mcp-result-metadata>"
CLOSE_TAG = "</mcp-result-metadata>"
_ENVELOPE_RE = re.compile(
    re.escape(OPEN_TAG) + r"(.*?)" + re.escape(CLOSE_TAG), re.DOTALL
)


def extract_payload(text: str) -> str | None:
    """Payload text from a spillover file's contents, or None when absent.

    Accepts, in order: the metadata envelope (the normal spillover shape), a JSON
    object carrying the handler envelope directly, the first line alone (what survives
    a truncated or corrupt metadata block -- the writer puts the payload there), and
    finally the whole file when it is already plain JSON.
    """
    match = _ENVELOPE_RE.search(text)
    if match is not None:
        try:
            envelope = json.loads(match.group(1))
        except json.JSONDecodeError:
            envelope = None
        if isinstance(envelope, dict):
            unwrapped = _unwrap(envelope)
            if unwrapped is not None:
                return unwrapped
    stripped = text.strip()
    if not stripped:
        return None
    try:
        parsed = json.loads(stripped)
    except json.JSONDecodeError:
        # The metadata block is unreadable or truncated. The writer puts the payload
        # on line 1, so recovering that one line still yields the data -- returning the
        # whole multi-MB file as "prose" would be useless. raw_decode tolerates a torn
        # write that glued the block's opening tag onto the payload line.
        first_line = stripped.splitlines()[0].strip()
        try:
            line_parsed, _end = json.JSONDecoder().raw_decode(first_line)
        except json.JSONDecodeError:
            # Not JSON at all: the tool returned prose, which is its own answer.
            return stripped
        if isinstance(line_parsed, dict):
            return _unwrap(line_parsed) or json.dumps(line_parsed, ensure_ascii=False)
        return first_line
    if isinstance(parsed, dict):
        return _unwrap(parsed) or stripped
    return stripped


def _unwrap(envelope: dict) -> str | None:
    """The payload inside a ``{result, structuredContent, _meta}`` envelope."""
    structured = envelope.get("structuredContent")
    if isinstance(structured, dict):
        payload = structured.get("result")
        if isinstance(payload, str):
            return payload
        if payload is not None:
            return json.dumps(payload, ensure_ascii=False)
    payload = envelope.get("result")
    if isinstance(payload, str):
        return payload
    if payload is not None:
        return json.dumps(payload, ensure_ascii=False)
    return None


def render(payload: str, pretty: bool, head: int | None) -> str:
    """Pretty-print when the payload is JSON; otherwise return it (optionally capped)."""
    out = payload
    if pretty:
        try:
            out = json.dumps(json.loads(payload), ensure_ascii=False, indent=2)
        except json.JSONDecodeError:
            out = payload
    if head is not None:
        out = "\n".join(out.splitlines()[:head])
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", help="spilled MCP result file")
    parser.add_argument("--pretty", action="store_true", help="indent JSON payloads")
    parser.add_argument(
        "--head", type=int, default=None, help="print only the first N lines"
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print a {path, payload} JSON object instead of raw text",
    )
    args = parser.parse_args(argv)

    try:
        text = (
            Path(args.path).expanduser().read_text(encoding="utf-8", errors="replace")
        )
    except OSError as exc:
        print(f"cannot read {args.path}: {exc}", file=sys.stderr)
        return 1
    payload = extract_payload(text)
    if payload is None:
        print(f"no payload found in {args.path}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"path": args.path, "payload": payload}, ensure_ascii=False))
    else:
        print(render(payload, args.pretty, args.head))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
