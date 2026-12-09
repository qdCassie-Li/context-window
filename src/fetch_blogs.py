"""官方博客 RSS/Atom 采集。兼容 RSS 2.0 与 Atom 两种格式。"""
from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

from common import clean_text, http_get, make_item

ATOM = "{http://www.w3.org/2005/Atom}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"

_DATE_FORMATS = (
    "%a, %d %b %Y %H:%M:%S %z",
    "%a, %d %b %Y %H:%M:%S %Z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%d",
)


def _parse_date(s: str | None) -> str:
    if not s:
        return ""
    s = s.strip().replace("Z", "+0000")
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d")
        except Exception:  # noqa: BLE001
            continue
    return s[:10] if len(s) >= 10 else ""


def _parse_feed(raw: bytes, name: str, tag: str) -> list[dict]:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return []

    out: list[dict] = []
    nodes = root.findall(".//item")
    is_atom = False
    if not nodes:
        nodes = root.findall(f".//{ATOM}entry")
        is_atom = True

    for n in nodes:
        if is_atom:
            title = n.findtext(f"{ATOM}title", "")
            link_el = n.find(f"{ATOM}link[@rel='alternate']") or n.find(f"{ATOM}link")
            link = link_el.get("href") if link_el is not None else ""
            summary = (n.findtext(f"{ATOM}summary", "")
                       or n.findtext(f"{ATOM}content", "") or "")
            date = _parse_date(n.findtext(f"{ATOM}published")
                               or n.findtext(f"{ATOM}updated"))
            uid = n.findtext(f"{ATOM}id", "") or link
        else:
            title = n.findtext("title", "")
            link = n.findtext("link", "")
            summary = (n.findtext("description", "")
                       or n.findtext(f"{CONTENT}encoded", "") or "")
            date = _parse_date(n.findtext("pubDate"))
            uid = n.findtext("guid", "") or link

        if not title or not link:
            continue
        out.append(make_item(
            source="blog",
            source_name=name,
            item_id=uid,
            title=title,
            abstract=summary,
            url=link,
            date=date or datetime.utcnow().strftime("%Y-%m-%d"),
            extra={"blog_tag": tag},
        ))
    return out


def fetch(blogs: list[dict], rt: dict, window_days: int = 14) -> list[dict]:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=window_days)).strftime("%Y-%m-%d")
    out: list[dict] = []
    for b in blogs:
        raw = http_get(b["url"], ua=rt["user_agent"], timeout=rt["request_timeout"],
                       retry=2, backoff=rt["retry_backoff_seconds"])
        if not raw:
            continue
        items = _parse_feed(raw, b["name"], b.get("tag", ""))
        fresh = [i for i in items if i["date"] >= cutoff]
        out.extend(fresh)
        print(f"  Blog {b['name']}: {len(fresh)} 篇（近 {window_days} 天 / 全部 {len(items)}）")
        time.sleep(0.5)
    return out
