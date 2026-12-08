"""Word (.docx) 合同文本提取与批注写回。

零第三方重依赖（仅用标准库 zipfile + xml.etree.ElementTree），支持：
1. extract_docx_text: 提取段落与表格中的合同文本，供 crc audit 扫描；
2. annotate_docx: 将审计发现的风险信号、基准偏离与缺失条款作为真实 Word 批注
   写入副本（绝不覆盖原件）。
"""

from __future__ import annotations

import datetime
import pathlib
import zipfile
from xml.etree import ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = "{%s}" % W_NS
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"

COMMENTS_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
COMMENTS_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"


class DocxError(RuntimeError):
    """DOCX 读写失败。"""


def _para_text(p_elem: ET.Element) -> str:
    return "".join(t.text or "" for t in p_elem.iter(f"{W}t")).strip()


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


def extract_docx_text(path: str | pathlib.Path) -> str:
    """提取 .docx 正文与表格内的非空段落，按行拼接返回。"""
    src = pathlib.Path(path)
    with zipfile.ZipFile(src) as zf:
        if "word/document.xml" not in zf.namelist():
            raise DocxError(f"{src.name} 不是有效的 .docx 文件（缺少 word/document.xml）")
        raw = zf.read("word/document.xml")
    root = ET.fromstring(raw)
    return "\n".join(text for _, text in _extract_paragraphs(root))


def _ensure_comments_registered(zin: zipfile.ZipFile) -> tuple[bytes | None, bytes | None]:
    """确保 [Content_Types].xml 与 word/_rels/document.xml.rels 注册了 comments.xml。"""
    ct_bytes = zin.read("[Content_Types].xml")
    ct_root = ET.fromstring(ct_bytes)
    has_ct = any(
        el.get("PartName") == "/word/comments.xml"
        for el in ct_root.findall(f"{{{CT_NS}}}Override")
    )
    new_ct = None
    if not has_ct:
        ET.register_namespace("", CT_NS)
        ov = ET.SubElement(ct_root, f"{{{CT_NS}}}Override")
        ov.set("PartName", "/word/comments.xml")
        ov.set("ContentType", COMMENTS_CONTENT_TYPE)
        new_ct = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
            ct_root, encoding="utf-8", xml_declaration=False
        )

    rels_name = "word/_rels/document.xml.rels"
    new_rels = None
    if rels_name in zin.namelist():
        rels_root = ET.fromstring(zin.read(rels_name))
        has_rel = any(
            el.get("Type") == COMMENTS_REL_TYPE
            for el in rels_root.findall(f"{{{REL_NS}}}Relationship")
        )
        if not has_rel:
            ET.register_namespace("", REL_NS)
            existing_ids = {el.get("Id", "") for el in rels_root.findall(f"{{{REL_NS}}}Relationship")}
            idx = 1
            while f"rId{idx}" in existing_ids:
                idx += 1
            rel = ET.SubElement(rels_root, f"{{{REL_NS}}}Relationship")
            rel.set("Id", f"rId{idx}")
            rel.set("Type", COMMENTS_REL_TYPE)
            rel.set("Target", "comments.xml")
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

    # 插入到段落内容首尾，保留 pPr 在第一位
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
        doc_root = ET.fromstring(doc_bytes)
        ET.register_namespace("w", W_NS)
        ET.register_namespace("r", R_NS)

        paras = _extract_paragraphs(doc_root)
        if not paras:
            raise DocxError("文档正文中没有可批注的段落")

        # 收集待写批注：(段落索引 0-based, 批注文本)
        items: list[tuple[int, str]] = []
        if result.get("missing_required"):
            names = "、".join(c["name"] for c in result["missing_required"])
            items.append((0, f"[必备条款缺失] 以下必备条款未在合同中检出：{names}。"))

        for flag in result.get("red_flags") or []:
            line_no = int(flag.get("line") or 1)
            idx = max(0, min(len(paras) - 1, line_no - 1))
            msg = f"[风险信号·{flag.get('name', '')}] {flag.get('message', '').strip()}"
            remediation = flag.get("remediation") or {}
            party = result.get("party")
            if party and isinstance(remediation, dict) and remediation.get(party):
                msg += f"\n建议改法（{party}）：{remediation[party]}"
            items.append((idx, msg))

        for bench in result.get("benchmarks") or []:
            if bench.get("level") not in ("caution", "danger"):
                continue
            line_no = int(bench.get("line") or 1)
            idx = max(0, min(len(paras) - 1, line_no - 1))
            val_str = bench.get("raw") or f"{bench.get('value', '')}{bench.get('unit_label', '')}"
            items.append((
                idx,
                f"[基准偏离·{bench.get('name', '')}] 当前值 {val_str}，"
                f"提示：{bench.get('note', '').strip()}",
            ))

        comments_root = ET.Element(f"{W}comments")
        if "word/comments.xml" in zin.namelist():
            comments_root = ET.fromstring(zin.read("word/comments.xml"))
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
        new_ct, new_rels = _ensure_comments_registered(zin)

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
                elif info.filename == "[Content_Types].xml" and new_ct is not None:
                    data = new_ct
                elif info.filename == "word/_rels/document.xml.rels" and new_rels is not None:
                    data = new_rels
                zout.writestr(info, data)
            if not wrote_comments:
                zout.writestr("word/comments.xml", new_comments_bytes)

    return dst


def _apply_redline_to_paragraph(
    p_elem: ET.Element,
    original_text: str,
    replacement_text: str,
    rev_id: int,
    author: str,
    now_iso: str,
) -> int:
    """在指定段落内写入原生 Word Track Changes（w:del 删除旧文 + w:ins 插入建议改法）。"""
    ppr = p_elem.find(f"{W}pPr")
    for child in list(p_elem):
        if child is not ppr:
            p_elem.remove(child)

    del_el = ET.SubElement(p_elem, f"{W}del")
    del_el.set(f"{W}id", str(rev_id))
    del_el.set(f"{W}author", author)
    del_el.set(f"{W}date", now_iso)
    del_r = ET.SubElement(del_el, f"{W}r")
    del_t = ET.SubElement(del_r, f"{W}delText")
    del_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    del_t.text = original_text

    ins_el = ET.SubElement(p_elem, f"{W}ins")
    ins_el.set(f"{W}id", str(rev_id + 1))
    ins_el.set(f"{W}author", author)
    ins_el.set(f"{W}date", now_iso)
    ins_r = ET.SubElement(ins_el, f"{W}r")
    ins_t = ET.SubElement(ins_r, f"{W}t")
    ins_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    ins_t.text = replacement_text
    return rev_id + 2


def redline_docx(
    src_path: str | pathlib.Path,
    result: dict,
    out_path: str | pathlib.Path,
    author: str = "crc-redline",
) -> pathlib.Path:
    """将审计命中的风险条款按立场改写为原生 Word 修订模式（Track Changes: w:del / w:ins）。

    对缺失的必备条款，若条款库提供 redline 建议文本，则在文档末尾以 <w:ins> 插入补全条款建议。
    绝不覆盖原件，审阅者在 Word / WPS 中可直接逐条「接受」或「拒绝」修订。
    """
    src = pathlib.Path(src_path)
    dst = pathlib.Path(out_path)
    if src.resolve() == dst.resolve():
        raise DocxError("拒绝覆盖原件：请给出不同的输出路径")

    with zipfile.ZipFile(src) as zin:
        if "word/document.xml" not in zin.namelist():
            raise DocxError(f"{src.name} 不是有效的 .docx 文件")
        doc_root = ET.fromstring(zin.read("word/document.xml"))
        ET.register_namespace("w", W_NS)
        ET.register_namespace("r", R_NS)

        paras = _extract_paragraphs(doc_root)
        if not paras:
            raise DocxError("文档正文中没有可修订的段落")

        party = result.get("party") or "乙方"
        now_iso = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        rev_id = 100
        touched: set[int] = set()

        for flag in result.get("red_flags") or []:
            remediation = flag.get("remediation") or {}
            suggestion = remediation.get(party) if isinstance(remediation, dict) else None
            if not suggestion:
                suggestion = next(iter(remediation.values()), None) if isinstance(remediation, dict) and remediation else None
            if not suggestion:
                continue
            line_no = int(flag.get("line") or 1)
            idx = max(0, min(len(paras) - 1, line_no - 1))
            if idx in touched:
                continue
            touched.add(idx)
            p_elem, orig_text = paras[idx]
            rev_id = _apply_redline_to_paragraph(p_elem, orig_text, str(suggestion).strip(), rev_id, author, now_iso)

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
            ins_r = ET.SubElement(ins_el, f"{W}r")
            ins_t = ET.SubElement(ins_r, f"{W}t")
            ins_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
            ins_t.text = f"【建议增补·{clause['name']}】{redline_text}"
            body.insert(insert_pos, new_p)
            insert_pos += 1

        new_doc_bytes = b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\r\n' + ET.tostring(
            doc_root, encoding="utf-8", xml_declaration=False
        )

        dst.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                data = new_doc_bytes if info.filename == "word/document.xml" else zin.read(info.filename)
                zout.writestr(info, data)

    return dst
