"""Word (.docx) 合同文本提取、批注写回与无损原生 Track Changes 修订。

零第三方重依赖（仅用标准库 zipfile + xml.etree.ElementTree），核心保障：
1. 动态透传原始文档全部 ``xmlns:*`` 命名空间（防止 Word/WPS 的 w14/mc/wp/a 等前缀被改写为 ns0）；
2. ``annotate_docx`` 与 ``redline_docx`` 通过规范化文本摘要锚定目标段落，消除空段/换行导致的错位；
3. ``redline_docx`` 保留 ``<w:pPr>``、原始 ``<w:rPr>`` 格式与既有批注标记，支持同段多处风险聚合，
   并在 ``word/settings.xml`` 中写入 ``<w:trackRevisions/>`` 开启修订模式；
4. 绝不覆盖原件。
"""

from __future__ import annotations

import copy
import datetime
import difflib
import pathlib
import re
import zipfile
from xml.etree import ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

COMMENTS_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
COMMENTS_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"
SETTINGS_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings"
SETTINGS_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"

_XMLNS_RE = re.compile(r'xmlns:([A-Za-z0-9_]+)="([^"]+)"')


class DocxError(RuntimeError):
    """DOCX 读写失败。"""


def _register_namespaces(raw_xml: str | bytes) -> None:
    text = raw_xml.decode("utf-8", errors="ignore") if isinstance(raw_xml, bytes) else raw_xml
    ET.register_namespace("w", W_NS)
    ET.register_namespace("r", R_NS)
    for prefix, uri in _XMLNS_RE.findall(text):
        if prefix in ("xml", "xmlns"):
            continue
        try:
            ET.register_namespace(prefix, uri)
        except ValueError:
            continue


def _para_text(p_elem: ET.Element) -> str:
    return "".join(t.text or "" for t in p_elem.iter(f"{W}t")).strip()


def _norm(text: str) -> str:
    return "".join(text.split())


def _extract_paragraphs(doc_root: ET.Element) -> list[tuple[ET.Element, str]]:
    """按文档阅读顺序提取所有段落元素及其纯文本（含表格单元格内段落）。"""
    out: list[tuple[ET.Element, str]] = []
    body = doc_root.find(f"{W}body")
    if body is None:
        return out
    for p in body.iter(f"{W}p"):
        text = _para_text(p)
        if text:
            out.append((p, text))
    return out


def _resolve_paragraph_index(
    paras: list[tuple[ET.Element, str]],
    line_no: int | None,
    excerpt: str = "",
    matched: str = "",
) -> int:
    """优先按摘要/命中词文本锚定段落，回退行号映射，避免空段或换行导致漂移。"""
    norm_excerpt = _norm(excerpt)
    norm_matched = _norm(matched)
    fallback_idx = max(0, min(len(paras) - 1, int(line_no or 1) - 1))

    if norm_excerpt:
        if norm_excerpt in _norm(paras[fallback_idx][1]):
            return fallback_idx
        for i, (_, ptext) in enumerate(paras):
            if norm_excerpt in _norm(ptext):
                return i
    if norm_matched:
        if norm_matched in _norm(paras[fallback_idx][1]):
            return fallback_idx
        for i, (_, ptext) in enumerate(paras):
            if norm_matched in _norm(ptext):
                return i
    return fallback_idx


def extract_docx_text(path: str | pathlib.Path) -> str:
    """提取 .docx 正文与表格内的非空段落，按行拼接返回。"""
    src = pathlib.Path(path)
    with zipfile.ZipFile(src) as zf:
        if "word/document.xml" not in zf.namelist():
            raise DocxError(f"{src.name} 不是有效的 .docx 文件（缺少 word/document.xml）")
        raw = zf.read("word/document.xml")
    root = ET.fromstring(raw)
    return "\n".join(text for _, text in _extract_paragraphs(root))


def _ensure_part_registered(
    ct_bytes: bytes,
    rels_bytes: bytes | None,
    part_name: str,
    content_type: str,
    rel_type: str,
    rel_target: str,
) -> tuple[bytes, bytes | None]:
    ct_root = ET.fromstring(ct_bytes)
    has_ct = any(
        el.get("PartName") == part_name for el in ct_root.findall(f"{{{CT_NS}}}Override")
    )
    new_ct = ct_bytes
    if not has_ct:
        ET.register_namespace("", CT_NS)
        ov = ET.SubElement(ct_root, f"{{{CT_NS}}}Override")
        ov.set("PartName", part_name)
        ov.set("ContentType", content_type)
        new_ct = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
            ct_root, encoding="utf-8", xml_declaration=False
        )

    new_rels = rels_bytes
    if rels_bytes is not None:
        rels_root = ET.fromstring(rels_bytes)
        has_rel = any(
            el.get("Type") == rel_type for el in rels_root.findall(f"{{{REL_NS}}}Relationship")
        )
        if not has_rel:
            ET.register_namespace("", REL_NS)
            existing_ids = {el.get("Id", "") for el in rels_root.findall(f"{{{REL_NS}}}Relationship")}
            idx = 1
            while f"rId{idx}" in existing_ids:
                idx += 1
            rel = ET.SubElement(rels_root, f"{{{REL_NS}}}Relationship")
            rel.set("Id", f"rId{idx}")
            rel.set("Type", rel_type)
            rel.set("Target", rel_target)
            new_rels = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
                rels_root, encoding="utf-8", xml_declaration=False
            )
    return new_ct, new_rels


def _attach_comment(p_elem: ET.Element, cid: int) -> None:
    """将批注范围标记挂载到指定段落。"""
    start = ET.Element(f"{W}commentRangeStart")
    start.set(f"{W}id", str(cid))
    end = ET.Element(f"{W}commentRangeEnd")
    end.set(f"{W}id", str(cid))
    ref_run = ET.Element(f"{W}r")
    ref = ET.SubElement(ref_run, f"{W}commentReference")
    ref.set(f"{W}id", str(cid))

    insert_pos = 1 if len(p_elem) > 0 and p_elem[0].tag == f"{W}pPr" else 0
    p_elem.insert(insert_pos, start)
    p_elem.append(end)
    p_elem.append(ref_run)


def annotate_docx(
    src_path: str | pathlib.Path,
    result: dict,
    out_path: str | pathlib.Path,
    author: str = "crc-audit",
) -> pathlib.Path:
    """将审计结果作为 Word 批注写入副本，绝不覆盖原件。"""
    src = pathlib.Path(src_path)
    dst = pathlib.Path(out_path)
    if src.resolve() == dst.resolve():
        raise DocxError("拒绝覆盖原件：请给出不同的输出路径")

    with zipfile.ZipFile(src) as zin:
        if "word/document.xml" not in zin.namelist():
            raise DocxError(f"{src.name} 不是有效的 .docx 文件")
        doc_bytes = zin.read("word/document.xml")
        _register_namespaces(doc_bytes)
        doc_root = ET.fromstring(doc_bytes)

        paras = _extract_paragraphs(doc_root)
        if not paras:
            raise DocxError("文档正文中没有可批注的段落")

        items: list[tuple[int, str]] = []
        if result.get("missing_required"):
            names = "、".join(c["name"] for c in result["missing_required"])
            items.append((0, f"[必备条款缺失] 以下必备条款未在合同中检出：{names}。"))

        for flag in result.get("red_flags") or []:
            idx = _resolve_paragraph_index(
                paras,
                flag.get("line"),
                excerpt=flag.get("excerpt", ""),
                matched=flag.get("matched", ""),
            )
            neg_tip = "（注意：命中词附近含否定表述，请结合上下文复核）" if flag.get("negated") else ""
            msg = f"[风险信号·{flag.get('name', '')}] {flag.get('message', '').strip()}{neg_tip}"
            remediation = flag.get("remediation") or {}
            party = result.get("party")
            if party and isinstance(remediation, dict) and remediation.get(party):
                msg += f"\n建议改法（{party}）：{remediation[party]}"
            items.append((idx, msg))

        for bench in result.get("benchmarks") or []:
            if bench.get("level") not in ("caution", "danger"):
                continue
            idx = _resolve_paragraph_index(
                paras,
                bench.get("line"),
                excerpt=bench.get("excerpt", ""),
            )
            val_str = bench.get("raw") or f"{bench.get('value', '')}{bench.get('unit_label', '')}"
            items.append(
                (
                    idx,
                    f"[基准偏离·{bench.get('name', '')}] 当前值 {val_str}，"
                    f"提示：{bench.get('note', '').strip()}",
                )
            )

        comments_root = ET.Element(f"{W}comments")
        if "word/comments.xml" in zin.namelist():
            c_raw = zin.read("word/comments.xml")
            _register_namespaces(c_raw)
            comments_root = ET.fromstring(c_raw)
        existing_ids = [
            int(c.get(f"{W}id"))
            for c in comments_root.findall(f"{W}comment")
            if (c.get(f"{W}id") or "").isdigit()
        ]
        next_id = max(existing_ids, default=0) + 1
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        for p_idx, text in items:
            cid = next_id
            next_id += 1
            _attach_comment(paras[p_idx][0], cid)
            c_el = ET.SubElement(comments_root, f"{W}comment")
            c_el.set(f"{W}id", str(cid))
            c_el.set(f"{W}author", author)
            c_el.set(f"{W}date", now_iso)
            c_p = ET.SubElement(c_el, f"{W}p")
            c_r = ET.SubElement(c_p, f"{W}r")
            c_t = ET.SubElement(c_r, f"{W}t")
            c_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            c_t.text = text

        new_doc_bytes = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
            doc_root, encoding="utf-8", xml_declaration=False
        )
        new_comments_bytes = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
            comments_root, encoding="utf-8", xml_declaration=False
        )
        ct_bytes = zin.read("[Content_Types].xml")
        rels_name = "word/_rels/document.xml.rels"
        rels_bytes = zin.read(rels_name) if rels_name in zin.namelist() else None
        new_ct, new_rels = _ensure_part_registered(
            ct_bytes,
            rels_bytes,
            "/word/comments.xml",
            COMMENTS_CONTENT_TYPE,
            COMMENTS_REL_TYPE,
            "comments.xml",
        )

        dst.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            wrote_comments = False
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename == "word/document.xml":
                    data = new_doc_bytes
                elif info.filename == "word/comments.xml":
                    data = new_comments_bytes
                    wrote_comments = True
                elif info.filename == "[Content_Types].xml":
                    data = new_ct
                elif info.filename == rels_name and new_rels is not None:
                    data = new_rels
                zout.writestr(info, data)
            if not wrote_comments:
                zout.writestr("word/comments.xml", new_comments_bytes)

    return dst


def _first_text_rpr(p_elem: ET.Element) -> ET.Element | None:
    """提取段落首个正文 run 的格式，供修订节点复用。"""
    for r in p_elem.iter(f"{W}r"):
        if r.find(f"{W}t") is not None:
            rpr = r.find(f"{W}rPr")
            if rpr is not None:
                return copy.deepcopy(rpr)
    return None


def _make_run(text: str, rpr: ET.Element | None, *, deleted: bool = False) -> ET.Element:
    run = ET.Element(f"{W}r")
    if rpr is not None:
        run.append(copy.deepcopy(rpr))
    tag = f"{W}delText" if deleted else f"{W}t"
    t_el = ET.SubElement(run, tag)
    t_el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t_el.text = text
    return run


def _apply_redline_to_paragraph(
    p_elem: ET.Element,
    original_text: str,
    replacement_text: str,
    rev_id: int,
    author: str,
    now_iso: str,
) -> int:
    """无损写入词级/片段级 Word Track Changes（w:del / w:ins），保留 w:pPr、w:rPr 与既有批注标记。"""
    base_rpr = _first_text_rpr(p_elem)
    preserved_heads: list[ET.Element] = []
    preserved_tails: list[ET.Element] = []
    for child in list(p_elem):
        if child.tag in (f"{W}pPr", f"{W}bookmarkStart", f"{W}commentRangeStart"):
            preserved_heads.append(child)
        elif child.tag in (f"{W}bookmarkEnd", f"{W}commentRangeEnd"):
            preserved_tails.append(child)
        elif child.tag == f"{W}r" and child.find(f"{W}commentReference") is not None:
            preserved_tails.append(child)
        p_elem.remove(child)

    for el in preserved_heads:
        p_elem.append(el)

    matcher = difflib.SequenceMatcher(a=original_text, b=replacement_text, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            chunk = original_text[i1:i2]
            if chunk:
                p_elem.append(_make_run(chunk, base_rpr, deleted=False))
        if op in ("delete", "replace"):
            del_chunk = original_text[i1:i2]
            if del_chunk:
                del_el = ET.SubElement(p_elem, f"{W}del")
                del_el.set(f"{W}id", str(rev_id))
                del_el.set(f"{W}author", author)
                del_el.set(f"{W}date", now_iso)
                del_el.append(_make_run(del_chunk, base_rpr, deleted=True))
                rev_id += 1
        if op in ("insert", "replace"):
            ins_chunk = replacement_text[j1:j2]
            if ins_chunk:
                ins_el = ET.SubElement(p_elem, f"{W}ins")
                ins_el.set(f"{W}id", str(rev_id))
                ins_el.set(f"{W}author", author)
                ins_el.set(f"{W}date", now_iso)
                ins_el.append(_make_run(ins_chunk, base_rpr, deleted=False))
                rev_id += 1

    for el in preserved_tails:
        p_elem.append(el)
    return rev_id


def _ensure_track_revisions_xml(existing: bytes | None) -> bytes:
    """在 word/settings.xml 中确保存在 <w:trackRevisions/>。"""
    if existing:
        _register_namespaces(existing)
        root = ET.fromstring(existing)
    else:
        ET.register_namespace("w", W_NS)
        root = ET.Element(f"{W}settings")
    if root.find(f"{W}trackRevisions") is None:
        ET.SubElement(root, f"{W}trackRevisions")
    return b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
        root, encoding="utf-8", xml_declaration=False
    )


def redline_docx(
    src_path: str | pathlib.Path,
    result: dict,
    out_path: str | pathlib.Path,
    author: str = "crc-redline",
) -> pathlib.Path:
    """将审计命中的风险条款按立场改写为原生 Word 修订模式（保留格式/批注/命名空间 + 开启 trackRevisions）。

    支持同一段落命中多条风险信号：会按顺序聚合全部建议改法后生成差异修订，不会跳过第二条。
    """
    src = pathlib.Path(src_path)
    dst = pathlib.Path(out_path)
    if src.resolve() == dst.resolve():
        raise DocxError("拒绝覆盖原件：请给出不同的输出路径")

    with zipfile.ZipFile(src) as zin:
        if "word/document.xml" not in zin.namelist():
            raise DocxError(f"{src.name} 不是有效的 .docx 文件")
        doc_bytes = zin.read("word/document.xml")
        _register_namespaces(doc_bytes)
        doc_root = ET.fromstring(doc_bytes)

        paras = _extract_paragraphs(doc_root)
        if not paras:
            raise DocxError("文档正文中没有可修订的段落")

        party = result.get("party") or "乙方"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rev_id = 100

        # 按目标段落聚合全部建议，避免同段第 2 条风险被静默丢弃
        by_para: dict[int, list[str]] = {}
        for flag in result.get("red_flags") or []:
            remediation = flag.get("remediation") or {}
            suggestion = remediation.get(party) if isinstance(remediation, dict) else None
            if not suggestion:
                suggestion = next(iter(remediation.values()), None) if isinstance(remediation, dict) and remediation else None
            if not suggestion:
                continue
            idx = _resolve_paragraph_index(
                paras,
                flag.get("line"),
                excerpt=flag.get("excerpt", ""),
                matched=flag.get("matched", ""),
            )
            sug_txt = str(suggestion).strip()
            bucket = by_para.setdefault(idx, [])
            if sug_txt not in bucket:
                bucket.append(sug_txt)

        for idx, suggestions in sorted(by_para.items()):
            p_elem, orig_text = paras[idx]
            replacement = " ".join(suggestions)
            rev_id = _apply_redline_to_paragraph(p_elem, orig_text, replacement, rev_id, author, now_iso)

        # 对缺失的必备条款，在文档末尾以原生 <w:ins> 追加建议补全条款
        body = doc_root.find(f"{W}body")
        sect_pr = body.find(f"{W}sectPr") if body is not None else None
        insert_pos = list(body).index(sect_pr) if (body is not None and sect_pr is not None) else (len(body) if body is not None else 0)
        for clause in result.get("missing_required") or []:
            redline_text = (clause.get("redline") or "").strip()
            if not redline_text or body is None:
                continue
            new_p = ET.Element(f"{W}p")
            ins_el = ET.SubElement(new_p, f"{W}ins")
            ins_el.set(f"{W}id", str(rev_id))
            ins_el.set(f"{W}author", author)
            ins_el.set(f"{W}date", now_iso)
            rev_id += 1
            ins_el.append(_make_run(f"【建议增补·{clause['name']}】{redline_text}", None, deleted=False))
            body.insert(insert_pos, new_p)
            insert_pos += 1

        new_doc_bytes = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
            doc_root, encoding="utf-8", xml_declaration=False
        )
        existing_settings = zin.read("word/settings.xml") if "word/settings.xml" in zin.namelist() else None
        new_settings_bytes = _ensure_track_revisions_xml(existing_settings)
        rels_name = "word/_rels/document.xml.rels"
        new_ct, new_rels = _ensure_part_registered(
            zin.read("[Content_Types].xml"),
            zin.read(rels_name) if rels_name in zin.namelist() else None,
            "/word/settings.xml",
            SETTINGS_CONTENT_TYPE,
            SETTINGS_REL_TYPE,
            "settings.xml",
        )

        dst.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            wrote_settings = False
            for info in zin.infolist():
                data = zin.read(info.filename)
                if info.filename == "word/document.xml":
                    data = new_doc_bytes
                elif info.filename == "word/settings.xml":
                    data = new_settings_bytes
                    wrote_settings = True
                elif info.filename == "[Content_Types].xml":
                    data = new_ct
                elif info.filename == rels_name and new_rels is not None:
                    data = new_rels
                zout.writestr(info, data)
            if not wrote_settings:
                zout.writestr("word/settings.xml", new_settings_bytes)

    return dst
