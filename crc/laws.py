"""法条库：加载经核验的条文，并校验清单引用。

优先从预编译单文件 ``data/bundle.json`` 零依赖加载并常驻内存（无需 PyYAML）；
开发期或校验 YAML 源时仍保留 ``PyYAML`` 回退读取能力。
"""

from __future__ import annotations

import json
import pathlib

try:
    import yaml

    _YAML_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
except ImportError:  # pragma: no cover - 零依赖运行时
    yaml = None
    _YAML_LOADER = None

_LAWS_CACHE: tuple[dict, dict, dict] | None = None

DATA_DIR = pathlib.Path(__file__).parent / "data"
LAWS_FILE = DATA_DIR / "laws.yaml"
BUNDLE_FILE = DATA_DIR / "bundle.json"
CONTRACTS_DIR = DATA_DIR / "contracts"


class LawError(ValueError):
    """法条库或引用不合法。"""


def clear_cache() -> None:
    global _LAWS_CACHE
    _LAWS_CACHE = None


def _index_records(records: list[dict], source: str) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for record in records:
        for field in ("key", "law", "article", "title", "text"):
            if not record.get(field):
                raise LawError(f"{source} 中有一条记录缺少 {field}: {record}")
        k = record["key"]
        if k in index:
            raise LawError(f"{source} 中存在重复 key: {k}")
        index[k] = record
    if not index:
        raise LawError(f"{source} 中没有任何法条")
    return index


def _load_laws_raw() -> tuple[dict, dict, dict]:
    global _LAWS_CACHE
    if _LAWS_CACHE is not None:
        return _LAWS_CACHE

    if BUNDLE_FILE.is_file():
        bundle = json.loads(BUNDLE_FILE.read_text(encoding="utf-8"))
        index = _index_records(bundle["laws"], BUNDLE_FILE.name)
        unified = _index_records(bundle.get("unified_laws") or bundle["laws"], BUNDLE_FILE.name)
        info = dict(bundle.get("laws_meta") or {"count": len(index), "unified_count": len(unified)})
        _LAWS_CACHE = (index, info, unified)
        return _LAWS_CACHE

    if yaml is None:
        raise LawError("缺少 data/bundle.json 且未安装 PyYAML，无法加载法条库")
    with LAWS_FILE.resolve().open(encoding="utf-8") as fh:
        doc = yaml.load(fh, Loader=_YAML_LOADER)
    if not isinstance(doc, dict) or "laws" not in doc:
        raise LawError(f"{LAWS_FILE.name} 结构不合法：缺少 laws 字段")
    index = _index_records(doc["laws"], LAWS_FILE.name)
    info = {
        "verified_on": doc.get("verified_on", ""),
        "verified_by": doc.get("verified_by", ""),
        "count": len(index),
        "unified_count": len(index),
    }
    _LAWS_CACHE = (index, info, index)
    return _LAWS_CACHE


def load_laws() -> dict:
    """读取本仓法条库，返回 {key: 记录}。"""
    index, _, _ = _load_laws_raw()
    return index


def load_unified_laws() -> dict:
    """读取跨仓统一法条白名单（106+ 条），返回 {key: 记录}。"""
    _, _, unified = _load_laws_raw()
    return unified


def meta() -> dict:
    """返回法条库的元信息（核验日期、核验方式等）。"""
    _, info, _ = _load_laws_raw()
    return dict(info)


def look_up(key: str, index: dict | None = None) -> dict:
    """按 key 取回一条法条记录（默认优先查本仓，其次查统一法条库）。"""
    if index is not None:
        if key not in index:
            raise LawError(f"引用了未核验的法条: {key}")
        return index[key]
    idx, _, unified = _load_laws_raw()
    if key in idx:
        return idx[key]
    if key in unified:
        return unified[key]
    raise LawError(f"引用了未核验的法条: {key}")


def verify_references(keys, index: dict | None = None) -> list[str]:
    """检查一批引用是否都在白名单内，返回未核验的 key 列表。"""
    index = index if index is not None else load_laws()
    return [k for k in keys if k not in index]


def format_law(key: str, index: dict | None = None) -> str:
    """把 key 渲染成一句便于阅读的引用说明。"""
    record = look_up(key, index)
    return (
        f"{record['law']}第{record['article']}条"
        f"（{record['title']}，{record['effective_from']} 施行）"
    )
