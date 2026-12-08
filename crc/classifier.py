"""合同类型自动识别器。

根据合同标题、核心术语与各类型专属条款关键词进行加权匹配，
支持 `crc audit --type auto` 零手动指定自动判定 14 类专项合同（未命中时回退 common）。
"""

from __future__ import annotations

from typing import Any

from .checklist import list_contracts
from .evidence import normalize

__all__ = ["detect_contract_type"]

_TYPE_HINTS: dict[str, tuple[str, ...]] = {
    "nda": ("保密协议", "保密合同", "商业秘密", "保密信息", "NDA", "不披露"),
    "sales": ("买卖合同", "购销合同", "采购合同", "货物买卖", "供货合同", "买受人", "出卖人", "标的物交付"),
    "lease": ("租赁合同", "房屋租赁", "场地租赁", "出租人", "承租人", "租金", "押金", "转租"),
    "service": ("服务合同", "技术服务", "咨询服务", "服务费", "服务成果"),
    "work": ("承揽合同", "加工承揽", "定作人", "承揽人", "定作物", "来料加工"),
    "entrust": ("委托合同", "委托代理", "委托人", "受托人", "转委托", "授权委托"),
    "property": ("物业服务合同", "前期物业", "物业费", "业主委员会", "物业服务人"),
    "loan": ("借款合同", "借据", "贷款合同", "借款人", "出借人", "年利率", "LPR", "还本付息"),
    "guarantee": ("保证合同", "担保合同", "保证人", "连带责任保证", "一般保证", "保证期间"),
    "labor": ("劳动合同", "用人单位", "劳动者", "试用期", "社会保险", "竞业限制", "劳动报酬"),
    "equity": ("股权转让", "股权买卖", "目标公司", "转让方", "受让方", "工商变更登记", "股东名册"),
    "capital_increase": ("增资扩股", "增资协议", "认购新增注册资本", "投前估值", "投后估值", "交割先决条件"),
    "tech": ("技术开发", "软件开发", "委托开发", "合作开发", "源代码", "知识产权归属"),
    "construction": ("建设工程", "施工合同", "发包人", "承包人", "竣工验收", "工程款", "转包", "违法分包"),
}


def detect_contract_type(text: str) -> dict[str, Any]:
    """自动识别合同类型，返回最佳类型、置信度与候选排序。"""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    head_norm = normalize(" ".join(lines[:5]))
    body_norm = normalize(text)

    candidates: list[dict[str, Any]] = []
    for doc in list_contracts():
        ctype = doc["type"]
        if ctype == "common":
            continue
        score = 0.0
        signals: list[str] = []

        label_norm = normalize(doc["label"])
        if label_norm and label_norm in head_norm:
            score += 12.0
            signals.append(f"标题命中:{doc['label']}")
        elif label_norm and label_norm in body_norm:
            score += 4.0
            signals.append(f"正文命中:{doc['label']}")

        for hint in _TYPE_HINTS.get(ctype, ()):
            hnorm = normalize(hint)
            if not hnorm:
                continue
            if hnorm in head_norm:
                score += 8.0
                signals.append(f"标题词:{hint}")
            elif hnorm in body_norm:
                score += 2.5
                signals.append(hint)

        for clause in doc.get("clauses") or []:
            for kw in clause.get("keywords") or []:
                knorm = normalize(str(kw))
                if knorm and len(knorm) >= 2 and knorm in body_norm:
                    score += 1.0
                    if len(signals) < 8 and kw not in signals:
                        signals.append(str(kw))
                    break

        if score > 0:
            candidates.append(
                {
                    "type": ctype,
                    "label": doc["label"],
                    "score": round(score, 2),
                    "signals": signals[:6],
                }
            )

    candidates.sort(key=lambda item: (-item["score"], item["type"]))
    if not candidates or candidates[0]["score"] < 3.0:
        return {
            "type": "common",
            "label": "通用审查项",
            "confidence": 0.0,
            "candidates": candidates[:5],
        }

    top = candidates[0]
    second_score = candidates[1]["score"] if len(candidates) > 1 else 0.0
    margin = top["score"] / (top["score"] + second_score) if (top["score"] + second_score) else 1.0
    confidence = round(min(0.99, max(0.35, margin)), 2)
    return {
        "type": top["type"],
        "label": top["label"],
        "confidence": confidence,
        "signals": top["signals"],
        "candidates": candidates[:5],
    }
