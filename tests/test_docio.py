"""测试 DOCX 合同文本提取、批注写回、万分之换算与立场修订建议。"""

from __future__ import annotations

import pathlib
import zipfile
from xml.etree import ElementTree as ET

from crc.audit import audit, format_audit
from crc.bench import _numbers_in
from crc.docio import annotate_docx, extract_docx_text

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _make_min_docx(path: pathlib.Path, paragraphs: list[str]) -> None:
    body_xml = "".join(
        f'<w:p><w:r><w:t xml:space="preserve">{p}</w:t></w:r></w:p>'
        for p in paragraphs
    )
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}"><w:body>{body_xml}</w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        '</Relationships>'
    )
    doc_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"/>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/_rels/document.xml.rels", doc_rels_xml)
        zf.writestr("word/document.xml", doc_xml)


def test_docx_extract_and_annotate(tmp_path):
    src = tmp_path / "contract.docx"
    out = tmp_path / "contract_annotated.docx"
    _make_min_docx(
        src,
        [
            "买卖合同",
            "第一条 标的与价款：货物价款 10 万元。",
            "第二条 本公司保留最终解释权。",
        ],
    )
    text = extract_docx_text(src)
    assert "最终解释权" in text
    result = audit("sales", text, party="乙方")
    assert "建议改法（乙方）" in format_audit(result)

    annotate_docx(src, result, out)
    assert out.exists()
    with zipfile.ZipFile(out) as zf:
        assert "word/comments.xml" in zf.namelist()
        comments_root = ET.fromstring(zf.read("word/comments.xml"))
        all_comments = [
            "".join(t.text or "" for t in c.iter(f"{{{W_NS}}}t"))
            for c in comments_root.findall(f"{{{W_NS}}}comment")
        ]
        assert any("最终解释权" in c and "建议改法（乙方）" in c for c in all_comments)


def test_bench_permille_and_half_units():
    assert _numbers_in("逾期每日支付万分之五违约金", "percent") == [0.05]
    assert _numbers_in("手续费千分之三", "percent") == [0.3]
    assert _numbers_in("质保期半年", "months") == [6.0]
