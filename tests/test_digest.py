import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from radar.digest import (README_BEGIN, README_END, _highlights, build_digest, readme_block,
                          update_readme)


def sample(date="2026-11-26", items=3, ok=2, failed=1):
    sources = [{"id": f"src{index}", "kind": "rss", "status": "ok", "items": 5}
               for index in range(ok)]
    sources += [{"id": f"bad{index}", "kind": "rss", "status": "error", "items": 0,
                 "error": "http_403"} for index in range(failed)]
    rows = [{"id": f"id{index}", "title": f"Headline {index}", "url": f"https://example.com/{index}",
             "publisher": "WWD", "kind": "news", "published_at": "2026-11-26T08:00:00+00:00",
             "summary": "short summary", "topics": [{"name": "fashion", "score": 0.9}]}
            for index in range(items)]
    return {"date": date, "updated_at": "2026-11-26T09:07:12+00:00",
            "sources": sources, "items": rows,
            "stats": {"items": items, "by_topic": {"fashion": items},
                      "duplicates_in_run": 1, "title_duplicates": 0}}


class DigestTest(unittest.TestCase):
    def test_bilingual_sections_and_numbers(self):
        text = build_digest("2026-11-26", sample())
        self.assertIn("# Trend Radar — 2026-11-26", text)
        self.assertIn("# 趋势雷达 — 2026-11-26", text)
        self.assertIn("Items published on 2026-11-26 (UTC): 3", text)
        self.assertIn("当日（UTC）发布：3 条", text)
        self.assertIn("bad0 (http_403)", text)
        self.assertIn("Data updated: 2026-11-26 09:07 UTC", text)
        self.assertIn("数据更新时间：2026-11-26 09:07 UTC", text)
        self.assertIn("Headline 0", text)

    def test_bilingual_title_and_provenance(self):
        current = sample()
        current["items"][0].update({"title_zh": "中文标题", "via": "SearXNG",
                                    "search_engine": "bing", "collector": "us-west-3"})
        text = build_digest("2026-11-26", current)
        english_part, _, chinese_part = text.partition("# 趋势雷达")
        self.assertNotIn("（原文：", english_part)
        self.assertIn("（原文：Headline 0）", chinese_part)
        self.assertIn("· SearXNG/bing · us-west-3", english_part)
        self.assertIn("[中文标题](https://example.com/0)", chinese_part)

    def test_deterministic(self):
        current = sample()
        self.assertEqual(build_digest("2026-11-26", current),
                         build_digest("2026-11-26", current))

    def test_published_count_is_separated_from_collected_total(self):
        current = sample(items=5)
        # one more item was collected today but was published yesterday
        current["items"].append({**current["items"][0], "id": "old", "title": "Yesterday's story",
                                 "published_at": "2026-11-25T22:00:00+00:00"})
        current["stats"]["items"] = 6
        text = build_digest("2026-11-26", current)
        self.assertIn("Items published on 2026-11-26 (UTC): 5 of 6 collected today", text)
        self.assertNotIn("Yesterday's story", text)

    def test_no_items_is_stated(self):
        empty = sample(items=0)
        empty["items"] = []
        text = build_digest("2026-11-26", empty)
        # every highlight topic says plainly that nothing was published
        self.assertEqual(text.count("No items published on 2026-11-26"), 5)
        self.assertEqual(text.count("2026-11-26 当天没有新发布的条目"), 5)


class HighlightsByPublishDayTest(unittest.TestCase):
    def paper(self, identifier, published, topic="research"):
        return {"id": identifier, "title": f"Paper {identifier}", "url": f"https://arxiv.org/{identifier}",
                "published_at": published, "topics": [{"name": topic}]}

    def test_yesterdays_paper_is_not_repeated_today(self):
        items = [self.paper("a", "2026-11-25T18:01:00+00:00"),
                 self.paper("b", "2026-11-26T09:00:00+00:00")]
        self.assertEqual([item["id"] for _, item in _highlights(items, "2026-11-26")], ["b"])

    def test_no_cap_when_a_topic_has_many_new_items(self):
        items = [self.paper(str(n), "2026-11-26T09:00:00+00:00", "fashion") for n in range(9)]
        self.assertEqual(len(_highlights(items, "2026-11-26")), 9)

    def test_topic_with_nothing_new_is_stated_not_filled(self):
        items = [self.paper("a", "2026-11-25T18:01:00+00:00")]
        self.assertEqual(_highlights(items, "2026-11-26"), [])
        text = build_digest("2026-11-26", {"date": "2026-11-26", "items": items, "sources": [],
                                           "stats": {"items": 1, "by_topic": {"research": 1}}})
        self.assertIn("No items published on 2026-11-26", text)
        self.assertIn("2026-11-26 当天没有新发布的条目", text)
        self.assertNotIn("Paper a", text)

    def test_undated_item_counts_on_the_day_it_was_first_seen(self):
        item = {"id": "u", "title": "Undated", "url": "https://e.com/u", "published_at": "",
                "retrieved_at": "2026-11-26T10:00:00+00:00", "topics": [{"name": "retail"}]}
        self.assertEqual(len(_highlights([item], "2026-11-26")), 1)
        self.assertEqual(_highlights([item], "2026-11-27"), [])

    def test_newest_first_within_a_topic(self):
        items = [self.paper("old", "2026-11-26T01:00:00+00:00", "fashion"),
                 self.paper("new", "2026-11-26T23:00:00+00:00", "fashion")]
        self.assertEqual([item["id"] for _, item in _highlights(items, "2026-11-26")], ["new", "old"])

    def test_one_item_appears_under_one_topic_only(self):
        item = {"id": "x", "title": "Both", "url": "https://e.com/x",
                "published_at": "2026-11-26T09:00:00+00:00",
                "topics": [{"name": "fashion"}, {"name": "retail"}]}
        self.assertEqual([topic for topic, _ in _highlights([item], "2026-11-26")], ["fashion"])


class ReadmeTest(unittest.TestCase):
    def test_block_and_update(self):
        block = readme_block([{"date": "2026-11-26", "items": 3,
                               "by_topic": {"fashion": 3}, "sources_ok": 2,
                               "sources_total": 3}])
        self.assertIn("| 2026-11-26 | 3 |", block)
        text = f"# Title\n\n{README_BEGIN}\nold\n{README_END}\n\ntail\n"
        updated = update_readme(text, block)
        self.assertIn("| 2026-11-26 | 3 |", updated)
        self.assertNotIn("old", updated)
        self.assertTrue(updated.startswith("# Title"))
        self.assertTrue(updated.endswith("tail\n"))

    def test_missing_markers_raise(self):
        with self.assertRaises(ValueError):
            update_readme("no markers here", "x")


if __name__ == "__main__":
    unittest.main()


class IdentifierDigestTest(unittest.TestCase):
    def test_repository_name_says_it_is_kept_not_missing(self):
        item = {"id": "r", "title": "miloneetank/Virtual-Try-on", "url": "https://github.com/miloneetank/Virtual-Try-on",
                "published_at": "2026-11-29T09:00:00+00:00", "topics": [{"name": "tooling"}]}
        text = build_digest("2026-11-29", {"date": "2026-11-29", "items": [item], "sources": [],
                                           "stats": {"items": 1, "by_topic": {"tooling": 1}}})
        self.assertIn("（专有名称，保留原文）", text)
        self.assertNotIn("中文译名待补", text)
