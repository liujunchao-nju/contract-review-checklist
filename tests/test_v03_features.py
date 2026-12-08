"""v0.3.0 新特性测试：合同自动识别、Word 原生修订红线、版本对比与漂移检测、谈判备忘录与 MCP Server。"""

from __future__ import annotations

import json
import zipfile
from xml.etree import ElementTree as ET

from crc import (
    audit,
    detect_contract_type,
    diff_contracts,
    redline_docx,
    render_diff_html,
    render_diff_md,
    render_playbook,
)
from crc.cli import main as cli_main
from crc.mcp_server import handle_request


def _make_sample_docx(path, paragraphs: list[str]) -> None:
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    p_xml = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    doc_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{ns}"><w:body>{p_xml}</w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        "</Types>"
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="word/document.xml"/>'
        "</Relationships>"
    )
    doc_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"></Relationships>'
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", ct_xml)
        zf.writestr("_rels/.rels", rels_xml)
        zf.writestr("word/_rels/document.xml.rels", doc_rels)
        zf.writestr("word/document.xml", doc_xml)


def test_detect_contract_type():
    sales_text = "货物买卖合同\n甲方（买受人）向乙方（出卖人）采购设备，约定标的物交付、验收与质量保证期。"
    res = detect_contract_type(sales_text)
    assert res["type"] == "sales"
    assert res["confidence"] >= 0.5

    labor_text = "劳动合同\n用人单位聘用劳动者，约定试用期三个月、劳动报酬、社会保险及竞业限制条款。"
    res_labor = detect_contract_type(labor_text)
    assert res_labor["type"] == "labor"


def test_redline_docx_generates_native_track_changes(tmp_path):
    src = tmp_path / "contract.docx"
    out = tmp_path / "contract_redlined.docx"
    paras = [
        "买卖合同",
        "第一条 标的物为工业传感器，质量保证期为12个月。",
        "第二条 本合同的最终解释权归甲方所有。",
        "第三条 任一方违约应按合同总额的百分之五十支付违约金。",
    ]
    _make_sample_docx(src, paras)
    before = src.read_bytes()
    res = audit("sales", "\n".join(paras), party="乙方")
    written = redline_docx(src, res, out)
    assert written == out
    assert src.read_bytes() == before

    with zipfile.ZipFile(out) as zf:
        root = ET.fromstring(zf.read("word/document.xml"))
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    dels = list(root.iter(f"{w}del"))
    inss = list(root.iter(f"{w}ins"))
    assert len(dels) >= 1, "应写入原生 <w:del> 修订节点"
    assert len(inss) >= 1, "应写入原生 <w:ins> 修订节点"


def test_diff_contracts_detects_numeric_and_flag_drift():
    v1 = "买卖合同\n第一条 质量保证期12个月。\n第二条 违约金为合同总额的10%。\n第三条 保密条款与争议解决条款。"
    v2 = "买卖合同\n第一条 质量保证期3个月。\n第二条 违约金为合同总额的50%。\n第三条 本合同最终解释权归甲方所有。"
    diff = diff_contracts(v1, v2, contract_type="auto", party="乙方")
    assert diff["type"] == "sales"
    assert diff["substantive_drift"] is True
    assert len(diff["numeric_drifts"]) >= 1
    assert any("最终解释权" in f["name"] for f in diff["added_red_flags"])
    assert "合同版本对比" in render_diff_md(diff)
    html_out = render_diff_html(diff)
    assert "<!DOCTYPE html>" in html_out
    assert "http://" not in html_out and "https://" not in html_out


def test_render_playbook_and_cli(tmp_path):
    sample = tmp_path / "c.md"
    sample.write_text("买卖合同\n本合同最终解释权归甲方所有。\n违约金按合同总额的百分之五十计算。", encoding="utf-8")
    pb_out = tmp_path / "playbook.md"
    rc = cli_main(["audit", "--type", "auto", "--file", str(sample), "--party", "乙方", "--playbook", str(pb_out)])
    assert rc == 1
    pb_text = pb_out.read_text(encoding="utf-8")
    assert "合同谈判策略备忘录" in pb_text
    assert "最终解释权" in pb_text


def test_crc_mcp_server():
    init = handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "contract-review-checklist"
    called = handle_request({
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {
            "name": "crc_audit",
            "arguments": {"type": "auto", "text": "买卖合同\n甲方采购标的物，最终解释权归甲方。", "party": "乙方"},
        },
    })
    assert called["result"]["isError"] is False
    payload = json.loads(called["result"]["content"][0]["text"])
    assert payload["type"] == "sales"
    assert payload["red_flags"]
