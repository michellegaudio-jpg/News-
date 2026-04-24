#!/usr/bin/env python3
"""
Generate a daily global news digest from reputable RSS sources via Google News topic feeds.

Features:
- Pulls top current stories from global topic feeds.
- Keeps only stories from a curated reputable-source allowlist.
- Sorts stories by topic with source attribution.
- Produces concise summary + critical impact notes.
- Includes a dedicated Canada subsection.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Iterable

GOOGLE_NEWS_RSS = "https://news.google.com/rss"

TOPICS = {
    "World": "WORLD",
    "Business": "BUSINESS",
    "Technology": "TECHNOLOGY",
    "Science": "SCIENCE",
    "Health": "HEALTH",
    "Politics": "POLITICS",
}

# Curated set of broadly recognized global news organizations.
REPUTABLE_SOURCES = {
    "Reuters",
    "Associated Press",
    "AP News",
    "BBC News",
    "Financial Times",
    "The Wall Street Journal",
    "The New York Times",
    "The Washington Post",
    "Bloomberg",
    "The Economist",
    "NPR",
    "The Guardian",
    "Al Jazeera",
    "CBC News",
    "The Globe and Mail",
    "CTV News",
    "National Post",
    "Deutsche Welle",
    "France 24",
    "Nikkei Asia",
}

CANADA_SOURCE_HINTS = {
    "CBC News",
    "The Globe and Mail",
    "CTV News",
    "National Post",
    "Toronto Star",
    "Global News",
}

IMPACT_KEYWORDS = {
    "economy": ["inflation", "rates", "gdp", "market", "earnings", "jobs", "trade"],
    "public_health": ["outbreak", "health", "hospital", "vaccine", "disease", "drug"],
    "geopolitics": ["war", "sanctions", "diplomatic", "treaty", "missile", "conflict"],
    "technology": ["ai", "chip", "cyber", "software", "semiconductor", "cloud"],
    "climate": ["climate", "wildfire", "flood", "drought", "emissions", "storm"],
    "governance": ["election", "court", "policy", "regulation", "congress", "parliament"],
}


@dataclass
class Story:
    title: str
    link: str
    source: str
    published: dt.datetime
    topic: str
    summary: str
    critical_impact: str


def build_topic_feed_url(topic_code: str, language: str = "en-US", country: str = "US") -> str:
    query = f"/headlines/section/topic/{topic_code}"
    params = urllib.parse.urlencode({"hl": language, "gl": country, "ceid": f"{country}:{language.split('-')[0]}"})
    return f"{GOOGLE_NEWS_RSS}{query}?{params}"


def build_canada_feed_url() -> str:
    params = urllib.parse.urlencode({"hl": "en-CA", "gl": "CA", "ceid": "CA:en"})
    return f"{GOOGLE_NEWS_RSS}?{params}"


def fetch_xml(url: str, timeout: int = 15) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (NewsDigestBot/1.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def strip_html(text: str) -> str:
    text = html.unescape(text or "")
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def parse_rss_items(xml_text: str, topic: str) -> list[dict]:
    root = ET.fromstring(xml_text)
    items = []
    for item in root.findall("./channel/item"):
        title = strip_html(item.findtext("title", ""))
        link = item.findtext("link", "").strip()
        description = strip_html(item.findtext("description", ""))
        pub_date_raw = item.findtext("pubDate", "")
        try:
            published = parsedate_to_datetime(pub_date_raw).astimezone(dt.timezone.utc)
        except Exception:
            published = dt.datetime.now(dt.timezone.utc)

        source_el = item.find("source")
        source = strip_html(source_el.text if source_el is not None else "")

        items.append(
            {
                "title": title,
                "link": link,
                "description": description,
                "published": published,
                "source": source,
                "topic": topic,
            }
        )
    return items


def is_reputable(source: str) -> bool:
    s = source.strip().lower()
    return any(name.lower() in s or s in name.lower() for name in REPUTABLE_SOURCES)


def summarize_story(title: str, description: str) -> str:
    base = description if description else title
    if len(base) <= 220:
        return base
    return base[:217].rstrip() + "..."


def classify_impact(title: str, summary: str) -> str:
    text = f"{title} {summary}".lower()
    matched = [tag for tag, words in IMPACT_KEYWORDS.items() if any(w in text for w in words)]
    if not matched:
        return "Potential broad public interest impact; monitor for policy, market, or security implications as updates develop."

    mapping = {
        "economy": "Could influence inflation, interest-rate expectations, labor trends, or investment sentiment.",
        "public_health": "May affect healthcare systems, public safety guidance, and near-term community risk levels.",
        "geopolitics": "Could shift regional stability, diplomatic relations, or energy and commodity supply expectations.",
        "technology": "May alter technology adoption, cybersecurity posture, or strategic competitiveness.",
        "climate": "Could impact infrastructure resilience, insurance risk, and climate-policy urgency.",
        "governance": "May drive regulatory change, legal precedent, or election-related public trust outcomes.",
    }
    # Combine up to two concise impact notes.
    impacts = [mapping[m] for m in matched[:2]]
    return " ".join(impacts)


def deduplicate(items: Iterable[dict]) -> list[dict]:
    seen = set()
    deduped = []
    for item in items:
        key = re.sub(r"\W+", "", item["title"]).lower()
        if key and key not in seen:
            seen.add(key)
            deduped.append(item)
    return deduped


def collect_global_stories(max_stories: int) -> list[Story]:
    pooled = []
    for topic_name, topic_code in TOPICS.items():
        xml_text = fetch_xml(build_topic_feed_url(topic_code))
        pooled.extend(parse_rss_items(xml_text, topic_name))

    pooled.sort(key=lambda x: x["published"], reverse=True)
    pooled = deduplicate(pooled)

    selected: list[Story] = []
    for raw in pooled:
        if not raw["source"] or not is_reputable(raw["source"]):
            continue
        summary = summarize_story(raw["title"], raw["description"])
        selected.append(
            Story(
                title=raw["title"],
                link=raw["link"],
                source=raw["source"],
                published=raw["published"],
                topic=raw["topic"],
                summary=summary,
                critical_impact=classify_impact(raw["title"], summary),
            )
        )
        if len(selected) >= max_stories:
            break

    return selected


def collect_canada_stories(max_stories: int = 8) -> list[Story]:
    xml_text = fetch_xml(build_canada_feed_url())
    items = parse_rss_items(xml_text, topic="Canada")
    items.sort(key=lambda x: x["published"], reverse=True)

    selected = []
    for raw in items:
        source = raw["source"]
        if not source:
            continue
        if not (is_reputable(source) or any(h.lower() in source.lower() for h in CANADA_SOURCE_HINTS)):
            continue

        summary = summarize_story(raw["title"], raw["description"])
        selected.append(
            Story(
                title=raw["title"],
                link=raw["link"],
                source=source,
                published=raw["published"],
                topic="Canada",
                summary=summary,
                critical_impact=classify_impact(raw["title"], summary),
            )
        )
        if len(selected) >= max_stories:
            break

    return selected


def render_markdown(global_stories: list[Story], canada_stories: list[Story]) -> str:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [
        f"# Daily Global News Digest ({now})",
        "",
        "Method: Google News RSS topic feeds, filtered to curated reputable outlets.",
        "",
        "## Top 20 Global Stories (Grouped by Topic)",
        "",
    ]

    grouped: dict[str, list[Story]] = defaultdict(list)
    for s in global_stories:
        grouped[s.topic].append(s)

    for topic in TOPICS.keys():
        stories = grouped.get(topic, [])
        if not stories:
            continue
        lines.append(f"### {topic}")
        lines.append("")
        for i, s in enumerate(stories, 1):
            lines.append(f"{i}. **{s.title}**")
            lines.append(f"   - Source: {s.source}")
            lines.append(f"   - Published (UTC): {s.published.strftime('%Y-%m-%d %H:%M')}")
            lines.append(f"   - Summary: {s.summary}")
            lines.append(f"   - Critical impact: {s.critical_impact}")
            lines.append(f"   - Link: {s.link}")
            lines.append("")

    lines.extend(["## Canada Subsection", ""])
    if not canada_stories:
        lines.append("No Canada-specific stories matched the current reputable-source filter.")
    else:
        for i, s in enumerate(canada_stories, 1):
            lines.append(f"{i}. **{s.title}**")
            lines.append(f"   - Source: {s.source}")
            lines.append(f"   - Published (UTC): {s.published.strftime('%Y-%m-%d %H:%M')}")
            lines.append(f"   - Summary: {s.summary}")
            lines.append(f"   - Critical impact: {s.critical_impact}")
            lines.append(f"   - Link: {s.link}")
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def render_json(global_stories: list[Story], canada_stories: list[Story]) -> str:
    payload = {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "global_stories": [s.__dict__ | {"published": s.published.isoformat()} for s in global_stories],
        "canada_stories": [s.__dict__ | {"published": s.published.isoformat()} for s in canada_stories],
    }
    return json.dumps(payload, indent=2)


def main() -> int:
    parser = argparse.ArgumentParser(description="Pull top daily global stories from reputable sources and summarize impact.")
    parser.add_argument("--max-stories", type=int, default=20, help="Maximum global stories to include (default: 20)")
    parser.add_argument("--canada-stories", type=int, default=8, help="Maximum Canada stories to include (default: 8)")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown", help="Output format")
    parser.add_argument("--output", default="", help="Optional output file path")
    args = parser.parse_args()

    try:
        global_stories = collect_global_stories(max_stories=args.max_stories)
        canada_stories = collect_canada_stories(max_stories=args.canada_stories)
    except Exception as exc:
        print(f"Error fetching news feeds: {exc}", file=sys.stderr)
        return 1

    output = render_markdown(global_stories, canada_stories) if args.format == "markdown" else render_json(global_stories, canada_stories)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(output)
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
