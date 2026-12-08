"""合同版本对比与实质性偏离检出（对标 compare-cli / contract-ops-mcp）。

支持对比两份合同文本或 .docx 文件：
1. 段落级增删改差异（SequenceMatcher）；
2. 实质性法律漂移告警：对比前后版本的数值条款（违约金/质保期/账期/利率等）与风险信号增减；
3. 输出纯文本、Markdown 或零依赖离线交互式双栏 HTML 红线对照报告。
"""

from __future__ import annotations

import difflib
import html
import re
from typing import Any

from .audit import audit
from .classifier import detect_contract_type

__all__ = [
    "diff_contracts",
    "format_diff",
    "render_diff_md",
    "render_diff_html",
]

_NUM_TOKEN_RE = re.compile(
    r"(?:\d+(?:\.\d+)?\s*(?:%|％|万元|元|个月|日|天|年)|(?:百分之|千分之|万分之)[零〇一两二三四五六七八九十百千\d]+)"
)


def _split_paragraphs(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def diff_contracts(
    old_text: str,
    new_text: str,
    contract_type: str = "auto",
    party: str | None = None,
) -> dict[str, Any]:
    """比较合同旧版与新版，识别段落变更及实质性法律风险漂移。"""
    resolved_type = contract_type
    if contract_type == "auto":
        resolved_type = detect_contract_type(new_text or old_text)["type"]

    old_paras = _split_paragraphs(old_text)
    new_paras = _split_paragraphs(new_text)
    matcher = difflib.SequenceMatcher(None, old_paras, new_paras)

    changes: list[dict[str, Any]] = []
    numeric_drifts: list[dict[str, Any]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        old_chunk = old_paras[i1:i2]
        new_chunk = new_paras[j1:j2]
        old_joined = "\n".join(old_chunk)
        new_joined = "\n".join(new_chunk)
        old_nums = _NUM_TOKEN_RE.findall(old_joined)
        new_nums = _NUM_TOKEN_RE.findall(new_joined)
        has_num_drift = old_nums != new_nums
        entry = {
            "op": tag,
            "old_range": [i1 + 1, i2],
            "new_range": [j1 + 1, j2],
            "old_text": old_joined,
            "new_text": new_joined,
            "numeric_drift": has_num_drift,
            "old_numbers": old_nums,
            "new_numbers": new_nums,
        }
        changes.append(entry)
        if has_num_drift:
            numeric_drifts.append(entry)

    old_audit = audit(resolved_type, old_text, party=party)
    new_audit = audit(resolved_type, new_text, party=party)

    old_flag_names = {f["name"] for f in old_audit["red_flags"]}
    new_flag_names = {f["name"] for f in new_audit["red_flags"]}
    added_flags = [f for f in new_audit["red_flags"] if f["name"] not in old_flag_names]
    removed_flags = [f for f in old_audit["red_flags"] if f["name"] not in new_flag_names]

    old_missing = {c["name"] for c in old_audit["missing_required"]}
    new_missing = {c["name"] for c in new_audit["missing_required"]}

    substantive_drift = bool(numeric_drifts or added_flags or (new_missing - old_missing))
    return {
        "type": resolved_type,
        "label": new_audit["label"],
        "party": party or "",
        "old_paragraphs": len(old_paras),
        "new_paragraphs": len(new_paras),
        "change_count": len(changes),
        "changes": changes,
        "numeric_drifts": numeric_drifts,
        "added_red_flags": added_flags,
        "removed_red_flags": removed_flags,
        "newly_missing_required": sorted(new_missing - old_missing),
        "resolved_missing_required": sorted(old_missing - new_missing),
        "coverage_before": old_audit["coverage"],
        "coverage_after": new_audit["coverage"],
        "substantive_drift": substantive_drift,
    }


def format_diff(result: dict[str, Any]) -> str:
    lines = [
        f"合同版本对比：{result['label']}（{result['type']}）"
        + (f"  立场：{result['party']}" if result.get("party") else ""),
        f"段落变更：{result['change_count']} 处  数值漂移：{len(result['numeric_drifts'])} 处  "
        f"覆盖率：{result['coverage_before']}% -> {result['coverage_after']}%",
        f"实质性风险漂移：{'是（需重点复核）' if result['substantive_drift'] else '否'}",
    ]
    if result["added_red_flags"]:
        lines.append("\n新增风险信号：")
        for f in result["added_red_flags"]:
            lines.append(f"  + {f['name']}（命中：{f['matched']}）")
    if result["removed_red_flags"]:
        lines.append("\n已消除风险信号：")
        for f in result["removed_red_flags"]:
            lines.append(f"  - {f['name']}")
    if result["newly_missing_required"]:
        lines.append("\n新版被删掉的必备条款：" + "、".join(result["newly_missing_required"]))
    if result["changes"]:
        lines.append("\n段落修订明细：")
        for idx, ch in enumerate(result["changes"], 1):
            drift_mark = " [数值变动]" if ch["numeric_drift"] else ""
            lines.append(f"  [{idx}] {ch['op'].upper()}{drift_mark}")
            if ch["old_text"]:
                lines.append(f"    - 旧：{ch['old_text'][:120]}")
            if ch["new_text"]:
                lines.append(f"    + 新：{ch['new_text'][:120]}")
    return "\n".join(lines)


def render_diff_md(result: dict[str, Any]) -> str:
    lines = [
        f"# 合同版本对比报告：{result['label']}",
        "",
        f"- 合同类型：`{result['type']}`",
        f"- 审查立场：{result['party'] or '中立'}",
        f"- 段落变更：{result['change_count']} 处（含数值漂移 {len(result['numeric_drifts'])} 处）",
        f"- 条款覆盖率：{result['coverage_before']}% -> {result['coverage_after']}%",
        f"- 实质性风险漂移：**{'是' if result['substantive_drift'] else '否'}**",
        "",
    ]
    if result["added_red_flags"]:
        lines.append("## 新增风险信号")
        lines.append("")
        for f in result["added_red_flags"]:
            lines.append(f"- **{f['name']}**（命中 `{f['matched']}`）：{f.get('message', '').strip()}")
        lines.append("")
    if result["newly_missing_required"]:
        lines.append("## 新版缺失的必备条款")
        lines.append("")
        for name in result["newly_missing_required"]:
            lines.append(f"- {name}")
        lines.append("")
    lines.append("## 逐段修订对照")
    lines.append("")
    lines.append("| 序号 | 操作 | 数值漂移 | 旧版文本 | 新版文本 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for idx, ch in enumerate(result["changes"], 1):
        old_t = ch["old_text"].replace("\n", "<br>").replace("|", "\\|")
        new_t = ch["new_text"].replace("\n", "<br>").replace("|", "\\|")
        drift = "是" if ch["numeric_drift"] else "否"
        lines.append(f"| {idx} | {ch['op']} | {drift} | {old_t} | {new_t} |")
    lines.append("")
    return "\n".join(lines)


def render_diff_html(result: dict[str, Any]) -> str:
    """生成零外部依赖的双栏红线对比 HTML 报告。"""
    rows: list[str] = []
    for idx, ch in enumerate(result["changes"], 1):
        badge = '<span class="pill warn">数值变动</span>' if ch["numeric_drift"] else ""
        old_html = html.escape(ch["old_text"]).replace("\n", "<br>") or "<em>（新增）</em>"
        new_html = html.escape(ch["new_text"]).replace("\n", "<br>") or "<em>（删除）</em>"
        rows.append(
            f'<div class="diff-row">'
            f'<div class="diff-meta">#{idx} · {html.escape(ch["op"].upper())} {badge}</div>'
            f'<div class="cols">'
            f'<div class="col old"><div class="col-t">旧版</div><div>{old_html}</div></div>'
            f'<div class="col new"><div class="col-t">新版</div><div>{new_html}</div></div>'
            f'</div></div>'
        )
    added_html = "".join(
        f"<li><strong>{html.escape(f['name'])}</strong>：{html.escape(f.get('message', '').strip())}</li>"
        for f in result["added_red_flags"]
    ) or "<li>无新增风险信号</li>"
    body_rows = "\n".join(rows) or "<p>两份合同正文一致，无段落差异。</p>"
    drift_cls = "danger" if result["substantive_drift"] else "ok"
    drift_txt = "存在实质性风险漂移" if result["substantive_drift"] else "未见实质性风险漂移"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>合同版本对比：{html.escape(result['label'])}</title>
<style>
body {{ margin:0; padding:28px 16px; background:#f8fafc; color:#0f172a;
  font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif; line-height:1.6; }}
.wrap {{ max-width:1080px; margin:0 auto; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin:16px 0 20px; }}
.kpi {{ background:#fff; border:1px solid #e2e8f0; border-radius:10px; padding:14px; }}
.kpi .v {{ font-size:22px; font-weight:700; }}
.kpi .k {{ font-size:12px; color:#64748b; }}
.banner {{ padding:12px 16px; border-radius:10px; font-weight:600; margin-bottom:18px; }}
.banner.danger {{ background:#fee2e2; color:#991b1b; }}
.banner.ok {{ background:#dcfce7; color:#166534; }}
.box {{ background:#fff; border:1px solid #e2e8f0; border-radius:10px; padding:16px; margin-bottom:16px; }}
.diff-row {{ background:#fff; border:1px solid #e2e8f0; border-radius:10px; padding:14px; margin-bottom:12px; }}
.diff-meta {{ font-size:12px; font-weight:700; color:#475569; margin-bottom:8px; }}
.cols {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; }}
.col {{ padding:10px 12px; border-radius:8px; font-size:14px; }}
.col.old {{ background:#fef2f2; border:1px solid #fecaca; }}
.col.new {{ background:#f0fdf4; border:1px solid #bbf7d0; }}
.col-t {{ font-size:11px; color:#64748b; font-weight:600; margin-bottom:4px; }}
.pill {{ display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; margin-left:6px; }}
.pill.warn {{ background:#fef3c7; color:#92400e; }}
@media (max-width:720px) {{ .cols {{ grid-template-columns:1fr; }} }}
</style>
</head>
<body>
<div class="wrap">
  <h1>合同版本对比：{html.escape(result['label'])}</h1>
  <div class="banner {drift_cls}">{drift_txt}</div>
  <div class="kpis">
    <div class="kpi"><div class="v">{result['change_count']}</div><div class="k">段落变更</div></div>
    <div class="kpi"><div class="v">{len(result['numeric_drifts'])}</div><div class="k">数值条款变动</div></div>
    <div class="kpi"><div class="v">{len(result['added_red_flags'])}</div><div class="k">新增风险信号</div></div>
    <div class="kpi"><div class="v">{result['coverage_before']}% → {result['coverage_after']}%</div><div class="k">条款覆盖率变化</div></div>
  </div>
  <div class="box"><h3>新增风险信号</h3><ul>{added_html}</ul></div>
  {body_rows}
</div>
</body>
</html>
"""
