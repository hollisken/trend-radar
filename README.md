# Trend Radar

**English** · [中文](#中文)

A small, dependency-free pipeline that turns public feeds, papers and repositories
into a daily, machine-readable signal set. It publishes **metadata only**: titles,
canonical links, dates, publisher-provided summaries and our own topic labels.
No article bodies, images or paywalled text — see [POLICY.md](POLICY.md).

Built for cheap, interruptible CPU workers: every step is a bounded batch that can
be killed and resumed, and the output is plain JSON in git.

**Live site / 在线站点**: <https://hollisken.github.io/trend-radar/> — daily digests as HTML.

## What it collects / 采集范围

| Family / 类别 | Source / 来源 | Fields / 字段 |
|---|---|---|
| Publisher news / 媒体资讯 | Public RSS feeds (WWD, Retail Dive, Glossy, Hypebeast, Footwear News) | title, link, date, publisher summary |
| Papers / 论文 | arXiv API, keyword queries | title, abstract, authors, date, link |
| Repositories / 仓库 | GitHub Search API, newly created with traction | repo name, description, stars, language, link |

## Daily artifact / 每日产物

`data/<YYYY-MM-DD>.json`

```json
{
  "schema_version": 1,
  "date": "2026-11-26",
  "sources": [{"id": "wwd", "kind": "rss", "status": "ok", "items": 10}],
  "items": [{
    "id": "8f2c…", "title": "…", "url": "https://…", "publisher": "WWD",
    "kind": "news", "published_at": "2026-11-26T08:00:00+00:00",
    "summary": "…", "topics": [{"name": "fashion", "score": 0.83}],
    "retrieved_at": "2026-11-26T09:00:03+00:00",
    "sightings": [{"source_id": "wwd", "retrieved_at": "2026-11-26T09:00:03+00:00"}]
  }],
  "stats": {"items": 1, "by_topic": {"fashion": 1}},
  "terms_note": "Metadata only…"
}
```

One record per canonical URL. When several sources report the same link, the record
keeps every sighting, so provenance is never collapsed away.

## Usage / 使用

```bash
python3 -m radar.cli collect --date 2026-11-26 --out out      # any host with network
python3 -m radar.cli merge --run out/run-2026-11-26-090000Z.json
python3 -m radar.cli digest --date 2026-11-26
python3 -m radar.cli site
```

`collect` is safe to run hourly; `merge` is idempotent per item id; `digest` is
deterministic for a given day file, so re-running it produces the same page.

To fill Chinese headlines before rendering the digest, run the optional translation
step with a local chat-completions server. It stores translations in `title_zh` and
preserves the original `title`. A later run can retry missing headlines.

```bash
python3 -m radar.translate_titles --endpoint "$LOCAL_CHAT_URL" --model "$LOCAL_CHAT_MODEL" 2026-11-26
```

中文日报同时显示中文译名和原题。可选翻译步骤只处理日报要点，并复用已保存的译名。

Tests use only the standard library:

```bash
python3 -m unittest discover -s tests -v
python3 -m pytest -q        # if pytest is available
```

## Event verification / 事件核验

Once a day, the day's most-covered subjects are checked against **article
bodies** read locally: are these reports about the same occurrence, and do they
disagree on a checkable fact? The digest shows only the verdict — how many
outlets, how many bodies were readable, and whether they agree, conflict, or
could not be confirmed.

Bodies never leave this machine. They are fetched only after the host's
robots.txt allows the path and its crawl-delay is waited out, are stored in a
gitignored `data-verify/`, and are never published: the publishable view is
built to carry counts and booleans only, so a model's free-text reasoning cannot
smuggle article sentences onto the page.

A "corroborated" verdict means independent reports agree. It is still not a
claim that the story is *true* — only that the sources are consistent.

每天自动挑出当天被最多媒体覆盖的主体，在本机读取原文正文，判断这些报道是否
讲同一件事、是否在可核查的事实上互相矛盾。页面只发布结论（几家媒体、几篇正文
可读、结论是吻合/矛盾/未确认），**正文永不公开**。抓取前先读 robots.txt 并遵守
crawl-delay，正文存放在不入库的 `data-verify/`。「已核实」只代表报道之间一致，
不代表新闻本身为真。

## Multi-outlet leads / 多源线索

Each digest lists subjects — brands, companies, works — that several publishers
mentioned on the same day, with every article about them. It is a **lead list,
not fact-checking**: it does not claim the articles describe one event, and it
does not verify the claims. The reader opens the sources and judges.

This is deliberately weaker than it could look. Deciding "these two headlines
are the same event" from titles alone was attempted and abandoned: it merged two
different designers' Pre-Fall collections into one story and joined every Black
Friday sale roundup into a single fake event. Grouping by a shared *name* is the
strongest claim the data can honestly support without article bodies.

日报会列出当天被多家媒体提到的**主体**（品牌、公司、作品）及全部相关文章。
这是线索，**不是事实核验**：不声称文章讲同一件事，也不判定内容真伪。

## Design notes / 设计说明

- **Politeness**: per-host minimum interval, bounded response size, descriptive
  User-Agent, no retries against a failing host in the same run.
- **Failures are data**: each source reports `ok` or an error string; one broken
  source never stops the run.
- **Deterministic labels**: keyword rules with a version string, so label changes
  are visible in the data (`stats.rules_version`).
- **No credentials**: the pipeline uses public endpoints only. Publishing is done
  outside this code by whoever runs it.

## Roadmap / 路线

- Embedding-based topic clustering as an alternative to keyword rules, scored
  against a frozen sample set.
- Per-source history so a feed that disappears is visible in the digest.
- Optional static site publishing from `data/`.

## Latest data / 最新数据

<!-- BEGIN LATEST -->
| Date / 日期 | Items / 条目 | Top topics / 主要主题 | Sources / 来源 | Digest / 日报 |
|---|---|---|---|---|
| 2026-12-14 | 112 | Tooling 20, Fashion 17, Research 16 | 7/9 | [EN · 中文](digest/2026-12-14.md) |
| 2026-12-13 | 137 | Tooling 23, Fashion 22, Research 16 | 9/9 | [EN · 中文](digest/2026-12-13.md) |
| 2026-12-12 | 119 | Tooling 21, Fashion 20, Research 16 | 9/9 | [EN · 中文](digest/2026-12-12.md) |
| 2026-12-11 | 240 | Fashion 36, Tooling 28, Research 25 | 9/9 | [EN · 中文](digest/2026-12-11.md) |
| 2026-12-10 | 160 | Fashion 21, Tooling 21, Retail 19 | 9/9 | [EN · 中文](digest/2026-12-10.md) |
| 2026-12-09 | 153 | Research 23, Tooling 22, AI video 20 | 9/9 | [EN · 中文](digest/2026-12-09.md) |
| 2026-12-08 | 262 | Research 34, Tooling 28, Fashion 27 | 9/9 | [EN · 中文](digest/2026-12-08.md) |
<!-- END LATEST -->

## License / 许可

MIT. Aggregated items belong to their publishers; see [POLICY.md](POLICY.md).
