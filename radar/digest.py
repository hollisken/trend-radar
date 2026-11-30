"""Daily bilingual digest and README table generation."""
from __future__ import annotations

import re

from .corroborate import subject_leads

TOPIC_EN = {
    "fashion": "Fashion", "retail": "Retail", "beauty": "Beauty",
    "ai-video": "AI video", "research": "Research", "tooling": "Tooling",
    "sustainability": "Sustainability",
}
TOPIC_ZH = {
    "fashion": "时装", "retail": "零售", "beauty": "美妆",
    "ai-video": "AI 视频", "research": "研究", "tooling": "工具",
    "sustainability": "可持续",
}
HIGHLIGHT_TOPICS = ("fashion", "ai-video", "retail", "research", "tooling")
README_BEGIN = "<!-- BEGIN LATEST -->"
README_END = "<!-- END LATEST -->"
# "owner/repo" style names carry no translatable sentence and stay verbatim.
IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/+()\-\s]*$")


def is_identifier(title: str) -> bool:
    return "/" in title and " " not in title and bool(IDENTIFIER.match(title))


def published_day(item: dict) -> str:
    """UTC calendar day an item was published, or '' when the source gave no date."""
    return (item.get("published_at") or "")[:10]


def digest_items(items: list[dict], date: str) -> list[dict]:
    """Items that belong to a digest day: published that UTC day, or first seen
    that day when the publisher gave no date.

    A digest day must not re-feature yesterday's articles just because the
    collector saw them again today, so collection time alone never qualifies.
    """
    picked = []
    for item in items:
        day = published_day(item)
        if day == date or (not day and (item.get("retrieved_at") or "")[:10] == date):
            picked.append(item)
    return picked


def _highlights(items: list[dict], date: str | None = None,
                per_topic: int | None = None, limit: int | None = None) -> list[tuple[str, dict]]:
    """Every qualifying item per topic, newest first; no fixed two-per-topic cap.

    `date` restricts to items published that day. Without a cap a topic with
    twelve new papers lists all twelve; one with nothing new lists nothing.
    """
    pool = digest_items(items, date) if date else items
    picked: list[tuple[str, dict]] = []
    used: set[str] = set()
    for topic in HIGHLIGHT_TOPICS:
        count = 0
        for item in sorted(pool, key=lambda row: row.get("published_at") or "", reverse=True):
            names = [entry["name"] for entry in item.get("topics", [])]
            if topic not in names or item["id"] in used:
                continue
            picked.append((topic, item))
            used.add(item["id"])
            count += 1
            if per_topic and count >= per_topic:
                break
        if limit and len(picked) >= limit:
            break
    return picked[:limit] if limit else picked


def provenance(item: dict) -> str:
    """Where an item came from: publisher, delivery path, search engine, collecting node."""
    parts = [item.get("publisher") or ""]
    via = item.get("via") or ""
    engine = item.get("search_engine") or ""
    if via:
        parts.append(f"{via}/{engine}" if engine else via)
    collector = item.get("collector") or ""
    if collector:
        parts.append(collector)
    return " · ".join(part for part in parts if part)


def _bullet(entry: tuple[str, dict], language: str) -> str:
    topic, item = entry
    label = (TOPIC_ZH if language == "zh" else TOPIC_EN).get(topic, topic)
    title_zh = (item.get("title_zh") or "").strip()
    if language == "zh" and title_zh:
        title = f"[{title_zh}]({item['url']})（原文：{item['title']}）"
    elif language == "zh" and is_identifier(item["title"]):
        title = f"[{item['title']}]({item['url']})（专有名称，保留原文）"
    elif language == "zh":
        title = f"[{item['title']}]({item['url']})（中文译名待补）"
    else:
        title = f"[{item['title']}]({item['url']})"
    source = provenance(item)
    suffix = f" ({source})" if source else ""
    return f"- **{label}** — {title}{suffix}"


def build_digest(date: str, current: dict, previous: dict | None = None) -> str:
    stats = current.get("stats", {})
    sources = current.get("sources", [])
    ok = [row for row in sources if row.get("status") == "ok"]
    failed = [row for row in sources if row.get("status") != "ok"]
    items = current.get("items", [])
    delta = ""
    if previous:
        change = stats.get("items", 0) - previous.get("stats", {}).get("items", 0)
        delta = f"{change:+d}"
    topics = stats.get("by_topic", {})

    lines = [f"# Trend Radar — {date}", ""]
    highlights = _highlights(items, date)
    groups = subject_leads(digest_items(items, date))
    evidence = current.get("verification")
    lines += ["## Highlights", ""]
    lines += _topic_sections(highlights, items, date, "en")
    lines += _corroboration_section(groups, "en")
    lines += _evidence_section(evidence, "en")
    lines += ["", "## Coverage", "",
              f"- Items published on {date} (UTC): {len(digest_items(items, date))}"
              f" of {stats.get('items', 0)} collected today",
              f"- Sources ok: {len(ok)}/{len(sources)}; failing: "
              + (", ".join(f"{row['id']} ({row['error']})" for row in failed) or "none"),
              f"- Re-sightings merged in the latest pass: {stats.get('duplicates_in_run', 0)}; "
              f"shared headlines kept: {stats.get('title_duplicates', 0)}",
              "- Topics collected: " + ", ".join(f"{TOPIC_EN.get(name, name)} {count}"
                                                 for name, count in topics.items())]
    updated = (current.get("updated_at") or "")[:16].replace("T", " ")
    if updated:
        lines.append(f"- Data updated: {updated} UTC")
    if previous:
        new_sources = [row["id"] for row in ok
                       if row["id"] not in {item["id"] for item in previous.get("sources", [])}]
        if new_sources:
            lines.append("- New sources reporting today: " + ", ".join(new_sources))
    lines += ["", "---", "", f"# 趋势雷达 — {date}", "", "## 今日要点", ""]
    lines += _topic_sections(highlights, items, date, "zh")
    lines += _corroboration_section(groups, "zh")
    lines += _evidence_section(evidence, "zh")
    lines += ["", "## 覆盖情况", "",
              f"- 当日（UTC）发布：{len(digest_items(items, date))} 条，当天共采集 {stats.get('items', 0)} 条",
              f"- 正常来源：{len(ok)}/{len(sources)}；异常："
              + ("、".join(f"{row['id']}（{row['error']}）" for row in failed) or "无"),
              f"- 最近一轮合并的重复收录：{stats.get('duplicates_in_run', 0)} 条；标题相同但链接不同："
              f"{stats.get('title_duplicates', 0)} 条",
              "- 采集主题分布：" + "，".join(f"{TOPIC_ZH.get(name, name)} {count}"
                                            for name, count in topics.items())]
    if updated:
        lines.append(f"- 数据更新时间：{updated} UTC")
    lines += [
              "", "要点只收录当日（UTC）新发布的条目；某一主题当天没有新内容时会如实标明，不用旧条目充数。", "",
              "数据仅含标题、链接、日期与发布方摘要，不含正文或图片；详见 POLICY.md。", ""]
    return "\n".join(lines)


def _corroboration_section(leads: list[dict], language: str) -> list[str]:
    """Subjects that several outlets covered, labelled as leads, not as proof.

    This deliberately does not claim the articles describe one event. Deciding
    that from headlines alone is unreliable, so the page shows the grouping and
    lets a reader open the articles and judge.
    """
    title = "多源线索" if language == "zh" else "Multi-outlet leads"
    lines = ["", f"### {title}", ""]
    if not leads:
        note = ("当天没有被两家以上媒体同时报道的主体" if language == "zh"
                else "No subject was covered by two or more outlets today")
        lines += [f"- {note}。", ""]
        return lines
    for lead in leads:
        if language == "zh":
            head = f"**{lead['subject']}** — {lead['publisher_count']} 家媒体、{lead['article_count']} 篇报道"
        else:
            head = (f"**{lead['subject']}** — {lead['publisher_count']} outlets, "
                    f"{lead['article_count']} articles")
        lines.append(f"- {head}")
        for member in lead["items"]:
            text = member.get("title", "")
            if language == "zh" and (member.get("title_zh") or "").strip():
                text = f"{member['title_zh']}（{text}）"
            lines.append(f"  - {member.get('publisher') or '?'}: "
                         f"[{text}]({member.get('url', '')})")
    note = ("以上只是同一主体被多家媒体提及的线索，**不表示这些文章讲的是同一件事，也不构成事实核验**；"
            "需要点开原文自行判断。"
            if language == "zh" else
            "These are leads: several outlets mentioned the same subject. It does **not** mean the "
            "articles describe one event, and it is not fact-checking. Open the sources to judge.")
    lines += ["", note, ""]
    return lines


EVIDENCE = {
    "corroborated": ("已核实同一事件", "corroborated"),
    "conflicting": ("报道互相矛盾", "conflicting"),
    "unconfirmed": ("未确认同一事件", "unconfirmed"),
    "unreadable": ("正文无法读取", "unreadable"),
}


def _evidence_section(evidence: dict | None, language: str) -> list[str]:
    """Verdicts from the local body check. Counts and status only, never text."""
    if not evidence or not evidence.get("events"):
        return []
    title = "事件核验" if language == "zh" else "Event verification"
    lines = ["", f"### {title}", ""]
    for event in evidence["events"]:
        label = EVIDENCE.get(event["evidence_strength"], (event["evidence_strength"], ""))[0 if language == "zh" else 1]
        if language == "zh":
            head = (f"**{event['subject']}** — {event['publisher_count']} 家媒体报道，"
                    f"{event['readable_articles']} 篇正文可读 · {label}")
        else:
            head = (f"**{event['subject']}** — {event['publisher_count']} outlets, "
                    f"{event['readable_articles']} bodies readable · {label}")
        lines.append(f"- {head}")
        for source in event.get("sources", []):
            state = ("正文可读" if source["readable"] else
                     {"blocked": "拒绝访问", "robots_disallowed": "站点不允许抓取",
                      "no_readable_text": "无可读正文"}.get(source["note"], source["note"]))
            if language != "zh":
                state = ("readable" if source["readable"] else source["note"])
            lines.append(f"  - {source['publisher']}: [{source['title']}]({source['url']})（{state}）")
    note = ("核验在本机读取原文正文后由模型判断，正文**不公开**；结论只说明报道之间是否吻合，"
            "不判定新闻本身为真。" if language == "zh" else
            "Bodies were read locally by a model for this check and are **not published**; "
            "the verdict says whether the reports agree, not whether the story is true.")
    lines += ["", note, ""]
    return lines


def _topic_sections(highlights: list[tuple[str, dict]], items: list[dict], date: str,
                    language: str) -> list[str]:
    """One section per highlight topic; a topic with nothing new says so."""
    labels = TOPIC_ZH if language == "zh" else TOPIC_EN
    by_topic: dict[str, list[dict]] = {topic: [] for topic in HIGHLIGHT_TOPICS}
    for topic, item in highlights:
        by_topic[topic].append(item)
    lines: list[str] = []
    for topic, rows in by_topic.items():
        header = f"### {labels.get(topic, topic)}"
        if not rows:
            note = (f"{date} 当天没有新发布的条目" if language == "zh"
                    else f"No items published on {date}")
            lines += [header, "", f"- {note}", ""]
            continue
        lines += [header, ""]
        lines += [_bullet((topic, item), language) for item in rows]
        lines.append("")
    return lines


def readme_block(rows: list[dict]) -> str:
    lines = ["| Date / 日期 | Items / 条目 | Top topics / 主要主题 | Sources / 来源 | Digest / 日报 |",
             "|---|---|---|---|---|"]
    for row in rows:
        topics = ", ".join(f"{TOPIC_EN.get(name, name)} {count}"
                           for name, count in list(row.get("by_topic", {}).items())[:3])
        lines.append(f"| {row['date']} | {row.get('items', 0)} | {topics} | "
                     f"{row.get('sources_ok', 0)}/{row.get('sources_total', 0)} | "
                     f"[EN · 中文](digest/{row['date']}.md) |")
    return "\n".join(lines)


def update_readme(text: str, block: str) -> str:
    if README_BEGIN not in text or README_END not in text:
        raise ValueError("README markers missing")
    head, rest = text.split(README_BEGIN, 1)
    _, tail = rest.split(README_END, 1)
    return f"{head}{README_BEGIN}\n{block}\n{README_END}{tail}"
