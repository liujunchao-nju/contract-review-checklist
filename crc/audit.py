"""合同文本覆盖度审计（单遍索引 + 多处命中 + 否定语境 + 跨条款一致性诊断）。

给定一份合同文本与合同类型，做四件事：
1. 对照条款标准，按三级证据（标题 / 正文 / 缺失）看哪些必备条款没有出现；
2. 扫描风险信号词，记录全部命中位置与否定语境提示（与前端 JS 演示页对齐）；
3. 扫描量化条款，与市场基准区间比对，标出明显偏离；
4. 检查跨条款一致性（已定义未使用术语、诉讼与仲裁并存冲突）。
"""

from __future__ import annotations

import re

from .bench import evaluate, load_benchmarks
from .checklist import PARTIES, RISK_ORDER, compose, risk_labels
from .evidence import STATUS_MISSING, clause_terms, flag_terms, index_text, match_terms

BLOCKING_RISKS = ("fatal", "major")

_DEF_TERM_RE = re.compile(r"(?:以下(?:简)?称|合称)[“\"「]([^”\"」]{1,12})[”\"」]")
_ARBITRATION_RE = re.compile(r"仲裁委员会|申请仲裁|提交[^。；\n]{0,20}仲裁")
_LITIGATION_RE = re.compile(r"向[^。；\n]{0,24}人民法院起诉|提起诉讼")


def check_consistency(text: str) -> list[dict]:
    """轻量跨条款一致性诊断（提醒项，不阻断审计结论）。"""
    issues: list[dict] = []
    # 1. 或裁或审冲突
    has_arb = bool(_ARBITRATION_RE.search(text))
    has_lit = bool(_LITIGATION_RE.search(text))
    if has_arb and has_lit:
        issues.append(
            {
                "code": "dispute_resolution_conflict",
                "message": "合同同时出现「仲裁」与「人民法院起诉」表述，请复核是否构成「或裁或审」无效仲裁条款。",
            }
        )
    # 2. 已定义简称后续未使用
    seen_defs: set[str] = set()
    for m in _DEF_TERM_RE.finditer(text):
        term = m.group(1).strip()
        if not term or term in seen_defs or term in ("甲方", "乙方", "丙方", "双方", "各方"):
            continue
        seen_defs.add(term)
        occurrences = text.count(term)
        if occurrences <= 1:
            issues.append(
                {
                    "code": "unused_defined_term",
                    "term": term,
                    "message": f"定义了简称「{term}」，但正文中未见再次引用，请确认是否遗漏或冗余定义。",
                }
            )
    return issues


def audit(
    contract_type: str,
    text: str,
    party: str | None = None,
    benchmarks: bool = True,
) -> dict:
    """对照清单审计合同文本。"""
    if party and party not in PARTIES:
        raise KeyError(f"未知的审查立场: {party}；可用: {'、'.join(PARTIES)}")

    composed = compose(contract_type, party)
    doc_idx = index_text(text)

    details: list[dict] = []
    covered: list[dict] = []
    missing_required: list[dict] = []
    missing_optional: list[dict] = []

    for clause in composed["clauses"]:
        hit = match_terms(clause_terms(clause), doc_idx)
        record = {
            **clause,
            "status": hit["status"],
            "matched": hit["matched"],
            "line": hit["line"],
            "excerpt": hit["excerpt"],
            "occurrences": hit["occurrences"],
            "negated": hit["negated"],
        }
        details.append(record)
        if hit["status"] == STATUS_MISSING:
            if clause.get("required"):
                missing_required.append(clause)
            else:
                missing_optional.append(clause)
        else:
            covered.append(record)

    flags: list[dict] = []
    for flag in composed["red_flags"]:
        hit = match_terms(flag_terms(flag), doc_idx)
        if hit["status"] == STATUS_MISSING:
            continue
        flags.append(
            {
                **flag,
                "matched": hit["matched"],
                "line": hit["line"],
                "excerpt": hit["excerpt"],
                "negated": hit["negated"],
                "occurrences": hit["occurrences"],
                "occurrence_count": len(hit["occurrences"]),
            }
        )
    flags.sort(key=lambda f: RISK_ORDER.index(f.get("risk", "note")))

    rows = evaluate(text, load_benchmarks()) if benchmarks else []
    consistency_issues = check_consistency(text)

    total = len(composed["clauses"])
    coverage = round(len(covered) / total * 100, 1) if total else 0.0
    blocking = [f for f in flags if f.get("risk") in BLOCKING_RISKS]
    return {
        "type": composed["type"],
        "label": composed["label"],
        "party": party or "",
        "clause_total": total,
        "covered": covered,
        "missing_required": missing_required,
        "missing_optional": missing_optional,
        "details": details,
        "red_flags": flags,
        "benchmarks": rows,
        "consistency_issues": consistency_issues,
        "coverage": coverage,
        "clean": not missing_required and not blocking,
        "blocking": blocking,
    }


def format_audit(result: dict) -> str:
    """把审计结果渲染成一段终端可读的文字。"""
    from .bench import format_bench

    labels = risk_labels()
    party = result.get("party")
    stance = f"　审查立场：{party}" if party else "　审查立场：未指定（结论按中立口径）"
    lines = [
        f"合同类型：{result['label']}（{result['type']}）{stance}",
        f"条款标准：{result['clause_total']} 项，"
        f"命中 {len(result['covered'])} 项，"
        f"覆盖率 {result['coverage']}%",
    ]

    if result["missing_required"]:
        lines.append("")
        lines.append(f"必备条款未见（{len(result['missing_required'])} 项）：")
        for clause in result["missing_required"]:
            lines.append(f"  - {clause['name']}")
    if result["missing_optional"]:
        lines.append("")
        lines.append(f"可选条款未见（{len(result['missing_optional'])} 项）：")
        for clause in result["missing_optional"]:
            lines.append(f"  - {clause['name']}")

    lines.append("")
    if result["red_flags"]:
        lines.append(f"风险信号（{len(result['red_flags'])} 处）：")
        for flag in result["red_flags"]:
            level = labels.get(flag.get("risk", "note"), flag.get("risk", ""))
            occ_n = flag.get("occurrence_count", 1)
            where = f"　第 {flag['line']} 行" if flag.get("line") else ""
            if occ_n > 1:
                where += f"（共命中 {occ_n} 处）"
            neg_tip = " [含否定表述，请结合语境复核]" if flag.get("negated") else ""
            lines.append(f"  - [{level}] {flag['name']}（命中：{flag['matched']}）{where}{neg_tip}")
            lines.append(f"      {flag.get('message', '').strip()}")
            remediation = flag.get("remediation") or {}
            if party and isinstance(remediation, dict) and remediation.get(party):
                lines.append(f"      建议改法（{party}）：{remediation[party]}")
    else:
        lines.append("未扫描到预置的风险信号词。")

    if result.get("consistency_issues"):
        lines.append("")
        lines.append(f"跨条款一致性提醒（{len(result['consistency_issues'])} 项）：")
        for issue in result["consistency_issues"]:
            lines.append(f"  - {issue['message']}")

    lines.append("")
    lines.append("量化条款与基准区间比对：")
    lines.append(format_bench(result.get("benchmarks") or []))

    lines.append("")
    lines.append("结论：" + ("未见硬伤，可进入逐条精审。" if result["clean"] else "存在需处理项，见上。"))
    return "\n".join(lines)
