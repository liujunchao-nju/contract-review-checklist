from crc.evidence import match_terms, flag_terms
from crc import list_contracts


def test_body_reference_does_not_hide_heading():
    hit = match_terms(["付款"], "请看付款约定。\n第三条 付款\n付款。")
    assert (hit["status"], hit["line"]) == ("标题", 2)


def test_every_shipped_flag_has_a_detectable_pattern():
    for doc in list_contracts():
        for flag in doc.get("red_flags", []):
            for pat in flag["patterns"]:
                hit = match_terms(flag_terms(flag), "第一条 内容\n" + " ".join(pat))
                assert hit["line"] == 2, flag["id"]
