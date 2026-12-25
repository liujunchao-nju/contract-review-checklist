"""零第三方依赖的 Model Context Protocol (MCP) Server（JSON-RPC 2.0 over stdio）。

启动方式：
    crc mcp

支持：UTF-8 Windows stdio、紧凑 JSON（节省 LLM Token）、Resources、Prompts、
JSON-RPC Batch 请求与基础参数校验。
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

__all__ = ["TOOLS", "RESOURCES", "PROMPTS", "handle_request", "serve_stdio"]

PROTOCOL_VERSION = "2024-11-05"
SUPPORTED_VERSIONS = ("2025-03-26", "2024-11-05")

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
        "description": "审计合同正文：检测必备条款缺失、多处风险信号词与否定语境、市场基准区间偏离、跨条款一致性与双边修改建议。支持 type='auto'。",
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

RESOURCES: list[dict[str, Any]] = [
    {"uri": "crc://types", "name": "15类合同清单索引", "mimeType": "application/json"},
    {"uri": "crc://laws", "name": "统一核验法条白名单", "mimeType": "application/json"},
    {"uri": "crc://benchmarks", "name": "市场基准区间表", "mimeType": "application/json"},
]

PROMPTS: list[dict[str, Any]] = [
    {
        "name": "review_contract",
        "description": "按三观四步框架全面审查合同并输出谈判红线建议",
        "arguments": [{"name": "party", "description": "审查立场（甲方/乙方）", "required": False}],
    }
]


def _dump(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _validate_required(tool_name: str, args: dict[str, Any]) -> None:
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    schema = next((t["inputSchema"] for t in TOOLS if t["name"] == tool_name), None)
    if schema:
        missing = [k for k in schema.get("required") or [] if k not in args]
        if missing:
            raise ValueError(f"Missing required argument(s) for {tool_name}: {', '.join(missing)}")


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    _validate_required(name, args)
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


def _read_resource(uri: str) -> dict[str, Any]:
    if uri == "crc://types":
        return {"types": [{"type": d["type"], "label": d["label"]} for d in list_contracts()]}
    if uri == "crc://laws":
        laws = load_laws()
        return {"count": len(laws), "laws": laws}
    if uri == "crc://benchmarks":
        return {"benchmarks": load_benchmarks()}
    raise KeyError(f"Unknown resource URI: {uri}")


def handle_request(req: dict[str, Any] | list[dict[str, Any]]) -> dict[str, Any] | list[dict[str, Any]] | None:
    if isinstance(req, list):
        replies = [r for item in req if (r := handle_request(item)) is not None]
        return replies or None

    method = req.get("method", "")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        client_ver = params.get("protocolVersion")
        ver = client_ver if client_ver in SUPPORTED_VERSIONS else PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": ver,
                "capabilities": {"tools": {}, "resources": {}, "prompts": {}},
                "serverInfo": {"name": "contract-review-checklist", "version": "0.3.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": RESOURCES}}
    if method == "resources/read":
        uri = params.get("uri", "")
        try:
            data = _read_resource(uri)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"contents": [{"uri": uri, "mimeType": "application/json", "text": _dump(data)}]},
            }
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32002, "message": str(exc)}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        name = params.get("name", "")
        args = params.get("arguments") or {}
        if name != "review_contract":
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": f"Unknown prompt: {name}"}}
        party = args.get("party") or "乙方"
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "description": "按三观四步框架审查合同并提出红线修改建议",
                "messages": [
                    {
                        "role": "user",
                        "content": {
                            "type": "text",
                            "text": f"请调用 crc_audit（type='auto', party='{party}'）审查合同，并重点汇报必备条款缺失、多处风险与否定语境以及跨条款一致性提醒。",
                        },
                    }
                ],
            },
        }
    if method == "tools/call":
        try:
            payload = _call_tool(params.get("name", ""), params.get("arguments") or {})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": _dump(payload)}],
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


def _ensure_utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def serve_stdio() -> int:
    _ensure_utf8_stdio()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(
                _dump({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}) + "\n"
            )
            sys.stdout.flush()
            continue
        resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(_dump(resp) + "\n")
            sys.stdout.flush()
    return 0
