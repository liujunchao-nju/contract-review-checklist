"""零第三方依赖的 Model Context Protocol (MCP) Server（JSON-RPC 2.0 over stdio）。

启动方式：
    crc mcp
"""

from __future__ import annotations

import json
import sys
from typing import Any

from .audit import audit
from .bench import load_benchmarks
from .checklist import compose, list_contracts
from .classifier import detect_contract_type
from .diff import diff_contracts
from .laws import load_laws, look_up

__all__ = ["TOOLS", "handle_request", "serve_stdio"]

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "crc_list_types",
        "description": "列出全部 15 类合同审查标准及其所属分类。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "crc_detect_type",
        "description": "根据合同正文自动识别所属合同类型及置信度排序。",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "合同正文文本"}},
            "required": ["text"],
        },
    },
    {
        "name": "crc_checklist",
        "description": "按三观四步分层框架生成指定合同类型与立场的审查清单结构。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "description": "合同类型标识，如 sales / lease / labor / nda"},
                "party": {"type": "string", "enum": ["甲方", "乙方"], "description": "可选审查立场"},
            },
            "required": ["type"],
        },
    },
    {
        "name": "crc_audit",
        "description": "审计合同正文：检测必备条款缺失、风险信号词、市场基准区间偏离与双边修改建议。支持 type='auto' 自动识别合同类型。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "default": "auto", "description": "合同类型标识或 auto"},
                "text": {"type": "string", "description": "合同正文文本"},
                "party": {"type": "string", "enum": ["甲方", "乙方"], "description": "可选审查立场"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "crc_diff",
        "description": "对比两版合同文本，检出段落修订、数值条款漂移与新增风险信号。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "old_text": {"type": "string", "description": "旧版合同正文"},
                "new_text": {"type": "string", "description": "新版合同正文"},
                "type": {"type": "string", "default": "auto"},
                "party": {"type": "string", "enum": ["甲方", "乙方"]},
            },
            "required": ["old_text", "new_text"],
        },
    },
    {
        "name": "crc_lookup_law",
        "description": "查询白名单现行法条原文或列出全部已核验法条与市场基准项。",
        "inputSchema": {
            "type": "object",
            "properties": {"key": {"type": "string", "description": "可选法条键名，如 民法典第585条"}},
        },
    },
]


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "crc_list_types":
        return {"types": [{"type": d["type"], "label": d["label"], "category": d.get("category", "")} for d in list_contracts()]}
    if name == "crc_detect_type":
        return detect_contract_type(args["text"])
    if name == "crc_checklist":
        return compose(args["type"], args.get("party"))
    if name == "crc_audit":
        ctype = args.get("type") or "auto"
        detected = None
        if ctype == "auto":
            detected = detect_contract_type(args["text"])
            ctype = detected["type"]
        res = audit(ctype, args["text"], party=args.get("party"))
        if detected is not None:
            res["detected"] = detected
        return res
    if name == "crc_diff":
        return diff_contracts(
            args["old_text"],
            args["new_text"],
            contract_type=args.get("type", "auto"),
            party=args.get("party"),
        )
    if name == "crc_lookup_law":
        if args.get("key"):
            return look_up(args["key"])
        return {"laws": sorted(load_laws().keys()), "benchmarks": [b["id"] for b in load_benchmarks()]}
    raise KeyError(f"Unknown tool: {name}")


def handle_request(req: dict[str, Any]) -> dict[str, Any] | None:
    method = req.get("method", "")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "contract-review-checklist", "version": "0.3.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        try:
            payload = _call_tool(params.get("name", ""), params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def serve_stdio() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(
                json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}) + "\n"
            )
            sys.stdout.flush()
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0
