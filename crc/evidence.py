"""合同文本的证据匹配（单遍预索引 + 多处命中 + 否定语境检测）。

把 audit 的匹配从「关键词在不在」升级为三级证据：

  标题  关键词出现在条款标题行（如「第三条 价款与结算」）
  正文  关键词出现在正文段落
  缺失  全文未出现

性能与准确性优化：
- ``index_text(text)`` 一次性完成切行、去空白归一化与标题判定，消除 ``term × line`` 三层重复归一化；
- ``match_all_occurrences()`` 记录全部命中行号（与前端 JS 演示页对齐，修复双轨漂移）；
- 命中词附近出现否定表述（如“不享有”“不得”“免除”）时标注 ``negated: True`` 并保留完整句子供人工复核，不自动消解风险。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

STATUS_HEADING = "标题"
STATUS_BODY = "正文"
STATUS_MISSING = "缺失"

STATUS_ORDER = (STATUS_HEADING, STATUS_BODY, STATUS_MISSING)

# 条款标题的典型形态：Markdown 标题、第 X 条、1. /（一）/ 一、
_HEADING_PATTERNS = (
    re.compile(r"^#{1,6}\S"),
    re.compile(r"^第[一二三四五六七八九十百千零\d]+条"),
    re.compile(r"^\d{1,2}[.、]\S"),
    re.compile(r"^[（(][一二三四五六七八九十百千零\d]{1,3}[)）]\S"),
    re.compile(r"^[一二三四五六七八九十]+[、.]\S"),
)
_SENTENCE_END_RE = re.compile(r"[。；;！!]$")
_HEADING_MAX_LEN = 40

# 否定语境线索词：用于提示人工复核，不自动消除风险
_NEGATION_RE = re.compile(r"(不享有|不承担|不得|并非|无权|不属于|不适用|无须|无需|排除|免除|取消|不再|否定|禁止)")


def normalize(text: str) -> str:
    """去掉所有空白字符，避免换行与空格造成漏配。"""
    return "".join(text.split())


def is_heading(line: str) -> bool:
    """判断一行是否像条款标题。按去掉空白后的文本判断，排除以句号/分号结尾的短正文条目。"""
    stripped = normalize(line)
    if not stripped or len(stripped) > _HEADING_MAX_LEN:
        return False
    # 明确以 Markdown # 或 第X条 开头优先视作标题；数字列表若以句号结尾则视为正文条目
    if stripped.startswith("#"):
        return True
    if _SENTENCE_END_RE.search(stripped) and not re.match(r"^第[一二三四五六七八九十百千零\d]+条", stripped):
        return False
    return any(pattern.match(stripped) for pattern in _HEADING_PATTERNS)


def _has_negation_context(line: str, term: str) -> bool:
    """检测命中词同句前 12 字或后 6 字内是否存在否定词。"""
    pos = line.find(term)
    if pos == -1:
        norm_line = normalize(line)
        norm_term = normalize(term)
        pos = norm_line.find(norm_term)
        if pos == -1:
            return False
        window = norm_line[max(0, pos - 12) : pos + len(norm_term) + 6]
        return bool(_NEGATION_RE.search(window))
    window = line[max(0, pos - 12) : pos + len(term) + 6]
    return bool(_NEGATION_RE.search(window))


@dataclass(frozen=True)
class IndexedDoc:
    """预归一化后的合同文本索引，供一次 audit 内全部条款与风险信号复用。"""

    lines: tuple[str, ...]
    norm_lines: tuple[str, ...]
    headings: tuple[bool, ...]
    full_norm: str


def index_text(text: str) -> IndexedDoc:
    raw_lines = tuple(text.splitlines())
    norm_lines = tuple(normalize(ln) for ln in raw_lines)
    headings = tuple(is_heading(ln) for ln in raw_lines)
    full_norm = "".join(norm_lines)
    return IndexedDoc(lines=raw_lines, norm_lines=norm_lines, headings=headings, full_norm=full_norm)


def _rank(candidate: dict) -> tuple[int, int]:
    return (0 if candidate["status"] == STATUS_HEADING else 1, candidate["line"])


def match_all_occurrences(terms, target: str | IndexedDoc) -> list[dict]:
    """返回全部命中位置（按行号保序去重），用于与前端多处命中行为对齐。"""
    doc = target if isinstance(target, IndexedDoc) else index_text(target)
    if not doc.full_norm:
        return []

    norm_terms: list[tuple[str, str]] = []
    for t in terms:
        tn = normalize(str(t))
        if tn:
            norm_terms.append((str(t), tn))
    if not norm_terms:
        return []

    occurrences: list[dict] = []
    for idx, norm_line in enumerate(doc.norm_lines):
        if not norm_line:
            continue
        raw_line = doc.lines[idx]
        line_no = idx + 1
        for orig_term, norm_term in norm_terms:
            if norm_term in norm_line:
                occurrences.append(
                    {
                        "status": STATUS_HEADING if doc.headings[idx] else STATUS_BODY,
                        "matched": orig_term,
                        "line": line_no,
                        "excerpt": raw_line.strip()[:120],
                        "negated": _has_negation_context(raw_line, orig_term),
                    }
                )
                break  # 同一行只记录首个命中的同义词，避免同句刷屏
    return occurrences


def match_terms(terms, target: str | IndexedDoc) -> dict:
    """在一篇合同文本（或预索引 IndexedDoc）里找一组同义表述，返回最佳证据。

    保持既有返回键（status / matched / line / excerpt），并附带 occurrences 与 negated 字段。
    """
    doc = target if isinstance(target, IndexedDoc) else index_text(target)
    if not doc.full_norm:
        return {"status": STATUS_MISSING, "matched": "", "line": 0, "excerpt": "", "occurrences": [], "negated": False}

    occurrences = match_all_occurrences(terms, doc)
    if not occurrences:
        return {"status": STATUS_MISSING, "matched": "", "line": 0, "excerpt": "", "occurrences": [], "negated": False}

    best = min(occurrences, key=_rank)
    return {
        "status": best["status"],
        "matched": best["matched"],
        "line": best["line"],
        "excerpt": best["excerpt"][:60],
        "negated": any(occ["negated"] for occ in occurrences),
        "occurrences": occurrences,
    }


def clause_terms(clause: dict) -> list[str]:
    """取出一条条款标准用于匹配的全部表述：名称 + 关键词 + 别名。"""
    terms: list[str] = []
    for source in (clause.get("name"), *(clause.get("keywords") or []), *(clause.get("aliases") or [])):
        if not source:
            continue
        value = str(source)
        if value not in terms:
            terms.append(value)
    return terms


def flag_terms(flag: dict) -> list[str]:
    """取出一条风险信号用于匹配的全部表述。"""
    terms: list[str] = []
    for source in (flag.get("name"), *(flag.get("patterns") or [])):
        if not source:
            continue
        value = str(source)
        if value not in terms:
            terms.append(value)
    return terms
