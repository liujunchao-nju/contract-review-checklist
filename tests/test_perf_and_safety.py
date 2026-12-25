"""性能、零依赖、多处命中/否定语境对齐、一致性检查、无损 DOCX 红线与 MCP 协议回归测试。"""

from __future__ import annotations

import json
import time
import zipfile
from xml.etree import ElementTree as ET

from crc.audit import audit
from crc.checklist import list_contracts
from crc.docio import redline_docx
from crc.evidence import is_heading
from crc.laws import load_laws, load_unified_laws
from crc.mcp_server import handle_request

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
W = f"{{{W_NS}}}"


def test_zero_dep_bundle_and_unified_laws():
    assert len(load_laws()) == 63
    assert len(load_unified_laws()) >= 106
    # 缓存命中检查
    list_contracts()
    t0 = time.perf_counter()
    for _ in range(50):
        list_contracts()
    assert (time.perf_counter() - t0) * 1000 < 20


def test_multi_occurrence_negation_and_consistency():
    text = (
        "买卖合同\n"
        "第一条 甲方（以下简称“采购方”）向乙方采购货物。\n"
        "第二条 本公司保留最终解释权。\n"
        "第三条 乙方不享有最终解释权。\n"
        "第四条 争议提交北京仲裁委员会仲裁，也可向被告所在地人民法院起诉。"
    )
    res = audit("sales", text, party="乙方")
    hits = [f for f in res["red_flags"] if "最终解释权" in f["name"]]
    assert hits, "应检出最终解释权"
    assert hits[0]["occurrence_count"] == 2
    assert hits[0]["negated"] is True
    codes = {i["code"] for i in res["consistency_issues"]}
    assert "dispute_resolution_conflict" in codes
    assert "unused_defined_term" in codes
    assert is_heading("1. 甲方应在签署后支付货款。") is False
    assert is_heading("第三条 价款与结算") is True


def test_redline_preserves_namespaces_rpr_comments_and_track_revisions(tmp_path):
    src = tmp_path / "rich.docx"
    out = tmp_path / "rich_redlined.docx"
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W_NS}" xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml">'
        '<w:body>'
        '<w:p w14:paraId="0001"><w:r><w:rPr><w:b/></w:rPr><w:t>买卖合同</w:t></w:r></w:p>'
        '<w:p w14:paraId="0002"><w:commentRangeStart w:id="1"/>'
        '<w:r><w:rPr><w:sz w:val="24"/></w:rPr><w:t>第二条 本合同的最终解释权归甲方所有。</w:t></w:r>'
        '<w:commentRangeEnd w:id="1"/><w:r><w:commentReference w:id="1"/></w:r></w:p>'
        '</w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>'
    )
    with zipfile.ZipFile(src, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/document.xml", doc_xml)

    res = audit("sales", "买卖合同\n第二条 本合同的最终解释权归甲方所有。", party="乙方")
    redline_docx(src, res, out)
    with zipfile.ZipFile(out) as zf:
        out_doc = zf.read("word/document.xml").decode("utf-8")
        assert "w14:paraId" in out_doc, "应透传 w14 命名空间前缀"
        assert "ns0:" not in out_doc, "不得将原始命名空间改写为 ns0"
        assert "commentRangeStart" in out_doc, "应保留原有批注锚点"
        assert 'w:val="24"' in out_doc, "应保留原始 run 字号格式"
        assert "word/settings.xml" in zf.namelist()
        settings = zf.read("word/settings.xml").decode("utf-8")
        assert "trackRevisions" in settings


def test_crc_mcp_resources_prompts_and_compact_json():
    init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
    assert init["result"]["protocolVersion"] == "2025-03-26"
    r = handle_request({"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": "crc://laws"}})
    txt = r["result"]["contents"][0]["text"]
    assert "\n  " not in txt
    assert json.loads(txt)["count"] == 63
