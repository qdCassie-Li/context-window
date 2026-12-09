"""arXiv 采集：rss.arxiv.org 当日新提交为主通道，export API 为回溯备用。"""
from __future__ import annotations

import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime

from common import arxiv_base_id, clean_text, http_get, make_item

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_NS = "{http://arxiv.org/schemas/atom}"
DC = "{http://purl.org/dc/elements/1.1/}"


def _parse_pubdate(s: str) -> str:
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z"):
        try:
            return datetime.strptime(s.strip(), fmt).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            continue
    return datetime.utcnow().strftime("%Y-%m-%d")


def fetch_rss(cfg: dict, rt: dict) -> list[dict]:
    """主通道：各类目当日 RSS。"""
    out: list[dict] = []
    keep = set(cfg.get("keep_announce_types", ["new", "cross"]))
    for cat in cfg["categories"]:
        url = f"{cfg['rss_base']}/{cat}"
        raw = http_get(url, ua=rt["user_agent"], timeout=rt["request_timeout"],
                       retry=rt["retry"], backoff=rt["retry_backoff_seconds"])
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError as e:
            print(f"  [warn] {cat} RSS 解析失败: {e}")
            continue
        items = root.findall(".//item")
        got = 0
        for it in items:
            ann = it.findtext(f"{ARXIV_NS}announce_type", "new")
            if ann not in keep:
                continue
            guid = it.findtext("guid", "")
            desc = it.findtext("description", "") or ""
            # description 形如 "arXiv:2612.11742v1 Announce Type: new  Abstract: ..."
            abstract = desc.split("Abstract:", 1)[-1] if "Abstract:" in desc else desc
            creators = it.findtext(f"{DC}creator", "") or ""
            authors = [a.strip() for a in creators.split(",") if a.strip()][:12]
            cats = [c.text for c in it.findall("category") if c.text]
            out.append(make_item(
                source="arxiv",
                source_name=cat,
                item_id=arxiv_base_id(guid),
                title=it.findtext("title", ""),
                abstract=abstract,
                url=it.findtext("link", ""),
                date=_parse_pubdate(it.findtext("pubDate", "")),
                authors=authors,
                categories=cats,
                extra={"announce_type": ann},
            ))
            got += 1
        print(f"  arXiv RSS {cat}: {got} 篇（原始 {len(items)}）")
        time.sleep(1)
    return out


def fetch_api(cfg: dict, rt: dict, days: int) -> list[dict]:
    """备用通道：export API 按类目回溯。仅在 RSS 拿不到时启用。"""
    out: list[dict] = []
    for cat in cfg["categories"]:
        q = urllib.parse.urlencode({
            "search_query": f"cat:{cat}",
            "sortBy": "submittedDate",
            "sortOrder": "descending",
            "max_results": cfg.get("api_max_results", 200),
        })
        raw = http_get(f"{cfg['api_base']}?{q}", ua=rt["user_agent"],
                       timeout=rt["request_timeout"], retry=rt["retry"],
                       backoff=rt["retry_backoff_seconds"])
        if not raw:
            continue
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            continue
        got = 0
        for e in root.findall(f"{ATOM}entry"):
            eid = e.findtext(f"{ATOM}id", "")
            pub = (e.findtext(f"{ATOM}published", "") or "")[:10]
            out.append(make_item(
                source="arxiv",
                source_name=cat,
                item_id=arxiv_base_id(eid),
                title=e.findtext(f"{ATOM}title", ""),
                abstract=e.findtext(f"{ATOM}summary", ""),
                url=eid.replace("http://", "https://"),
                date=pub or datetime.utcnow().strftime("%Y-%m-%d"),
                authors=[a.findtext(f"{ATOM}name", "") for a in e.findall(f"{ATOM}author")][:12],
                categories=[c.get("term") for c in e.findall(f"{ATOM}category") if c.get("term")],
                extra={"announce_type": "api"},
            ))
            got += 1
        print(f"  arXiv API {cat}: {got} 篇")
        time.sleep(3)
    return out


def fetch(cfg: dict, rt: dict, days: int = 1) -> list[dict]:
    items = fetch_rss(cfg, rt)
    if not items:
        print("  [info] RSS 无结果，回退 export API")
        items = fetch_api(cfg, rt, days)
    return items
