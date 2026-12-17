#!/usr/bin/env python3
"""Minimal MCP client used by `probe_form_ids.py`.

The dictionary builder needs to know which `form_id` a live account actually answers
to. There is no bulk "list all objects" MCP tool, so the only way to learn it is to ask
`query_metadata` one candidate at a time. This module wraps just enough JSON-RPC to do
that concurrently.

Configuration (environment, matching the MCP server's own settings):
    MCP_URL      default http://127.0.0.1:8090/mcp
    MCP_TOKEN    bearer token; falls back to MCP_TOKEN_FILE
    MCP_TOKEN_FILE  default /tmp/token.txt

Why hand-rolled instead of the MCP SDK: this has to run from the skill repo, which has
no Python dependencies at all (the generator is stdlib-only on purpose), and the call
pattern here is a single tool repeated N times.
"""

from __future__ import annotations

import json
import os
import pathlib
import urllib.request
from concurrent.futures import ThreadPoolExecutor

URL = os.environ.get("MCP_URL", "http://127.0.0.1:8090/mcp")
_TOKEN_FILE = os.environ.get("MCP_TOKEN_FILE", "/tmp/token.txt")


def _token() -> str:
    tok = os.environ.get("MCP_TOKEN", "").strip()
    if tok:
        return tok
    path = pathlib.Path(_TOKEN_FILE)
    if path.exists():
        return path.read_text(encoding="utf-8").strip().splitlines()[0].strip()
    raise SystemExit(
        f"no MCP token: set MCP_TOKEN or write one to {_TOKEN_FILE}\n"
        "  (the MCP server prints the bearer token on startup in keycloak mode)"
    )


def _rpc(method: str, params: dict | None, session: str | None = None) -> tuple[dict, str | None]:
    body: dict = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        body["params"] = params
    headers = {
        "Authorization": f"Bearer {_token()}",
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if session:
        headers["Mcp-Session-Id"] = session
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode(), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        sid = resp.headers.get("Mcp-Session-Id")
        raw = resp.read().decode("utf-8", "replace")
    # 服务端用 SSE 帧回包：`data: {...}`。
    for line in raw.splitlines():
        if line.startswith("data: "):
            try:
                return json.loads(line[6:]), sid
            except json.JSONDecodeError:
                pass
    try:
        return json.loads(raw), sid
    except json.JSONDecodeError:
        return {"raw": raw[:300]}, sid


class Session:
    """One MCP session, opened lazily and reused across calls."""

    def __init__(self) -> None:
        self.id: str | None = None

    def open(self) -> None:
        if self.id:
            return
        _, self.id = _rpc(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "skill-form-id-probe", "version": "1"},
            },
        )
        try:
            _rpc("notifications/initialized", {}, session=self.id)
        except Exception:  # noqa: BLE001 - notification, nothing to handle
            pass

    def call(self, name: str, arguments: dict) -> dict:
        self.open()
        resp, sid = _rpc("tools/call", {"name": name, "arguments": arguments}, self.id)
        if sid:
            self.id = sid
        content = resp.get("result", {}).get("content")
        if isinstance(content, list) and content:
            text = content[0].get("text", "")
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"text": text[:300]}
        return resp


def _probe_one(form_id: str) -> tuple[str, dict]:
    """Return `{ok, id, name}` for one candidate `form_id`."""
    try:
        data = Session().call("query_metadata", {"form_id": form_id})
    except Exception as exc:  # noqa: BLE001 - network flake = unknown, not fatal
        return form_id, {"ok": None, "id": None, "name": "", "error": str(exc)[:80]}
    status = data.get("Result", {}).get("ResponseStatus", {})
    payload = data.get("Result", {}).get("NeedReturnData") or {}
    name = ""
    names = payload.get("Name")
    if isinstance(names, list) and names:
        name = names[0].get("Value", "")
    return form_id, {
        "ok": not status.get("Errors"),
        "id": payload.get("Id"),
        "name": name,
    }


def probe_many(candidates: list[str], workers: int = 8) -> dict[str, dict]:
    """Probe every candidate concurrently; returns `{candidate: {ok,id,name}}`."""
    out: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for form_id, answer in pool.map(_probe_one, candidates):
            out[form_id] = answer
    return out
