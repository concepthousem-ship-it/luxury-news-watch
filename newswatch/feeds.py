"""Fetch and parse RSS 2.0 and Atom feeds with the standard library only."""
from __future__ import annotations

import hashlib
import html
import re
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone
from pathlib import Path

USER_AGENT = "luxury-news-watch/0.1 (+https://github.com)"
ATOM = "{http://www.w3.org/2005/Atom}"
TAG_RE = re.compile(r"<[^>]+>")


@dataclass
class Item:
    source: str
    title: str
    link: str
    summary: str = ""
    published: str = ""
    item_id: str = field(default="")

    def __post_init__(self) -> None:
        if not self.item_id:
            key = (self.link or self.title).strip().lower()
            self.item_id = hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _clean(text: str | None, limit: int = 400) -> str:
    text = html.unescape(TAG_RE.sub(" ", text or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def _iso(date_text: str | None) -> str:
    if not date_text:
        return ""
    try:
        dt = parsedate_to_datetime(date_text)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(date_text.replace("Z", "+00:00"))
        except ValueError:
            return date_text
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat(timespec="minutes")


def parse_feed(xml_text: str, source: str) -> list[Item]:
    """Parse an RSS or Atom document into Items."""
    root = ET.fromstring(xml_text.lstrip("\ufeff \n\r\t"))
    items: list[Item] = []
    for node in root.iter("item"):  # RSS 2.0
        items.append(Item(
            source=source,
            title=_clean(node.findtext("title"), 200),
            link=(node.findtext("link") or "").strip(),
            summary=_clean(node.findtext("description")),
            published=_iso(node.findtext("pubDate")),
        ))
    for node in root.iter(f"{ATOM}entry"):  # Atom
        link_el = node.find(f"{ATOM}link[@rel='alternate']") or node.find(f"{ATOM}link")
        items.append(Item(
            source=source,
            title=_clean(node.findtext(f"{ATOM}title"), 200),
            link=(link_el.get("href") if link_el is not None else "") or "",
            summary=_clean(node.findtext(f"{ATOM}summary") or node.findtext(f"{ATOM}content")),
            published=_iso(node.findtext(f"{ATOM}updated") or node.findtext(f"{ATOM}published")),
        ))
    return [i for i in items if i.title]


def fetch_feed(url: str, source: str, timeout: float = 20.0) -> list[Item]:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return parse_feed(resp.read().decode("utf-8", errors="replace"), source)


def load_feed_file(path: Path, source: str) -> list[Item]:
    return parse_feed(path.read_text(encoding="utf-8", errors="replace"), source)
