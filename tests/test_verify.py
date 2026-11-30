import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar import article, verify


class RobotsTest(unittest.TestCase):
    def test_wildcard_rules_parse_like_retaildive(self):
        # the real file: article pages allowed, admin paths blocked, 5s delay
        text = ("User-agent: *\nCrawl-delay: 5\nDisallow: /admin/\nDisallow: /api/\n"
                "Allow: /api/public/\nUser-agent: Twitterbot\nDisallow:\n")
        rules = article._parse_robots(text)
        self.assertEqual(rules["delay"], 5.0)
        self.assertIn("/admin/", rules["disallow"])

    def test_other_agents_do_not_leak_into_wildcard(self):
        text = "User-agent: *\nDisallow: /a/\nUser-agent: Googlebot\nDisallow: /b/\n"
        rules = article._parse_robots(text)
        self.assertEqual(rules["disallow"], ["/a/"])

    def test_longer_allow_beats_shorter_disallow(self):
        article._robots = {"h.example": {"allow": ["/api/public/"], "disallow": ["/api/"],
                                         "delay": 1.0}}
        self.assertTrue(article.allowed("https://h.example/api/public/x")[0])
        self.assertFalse(article.allowed("https://h.example/api/secret")[0])


class ExtractTest(unittest.TestCase):
    def test_article_scope_wins_over_page_chrome(self):
        page = ("<html><body><nav><p>" + "x" * 200 + "</p></nav>"
                "<article><p>" + "The retailer reported higher sales this quarter. " * 4 +
                "</p></article><footer><p>All rights reserved here</p></footer></body></html>")
        text = article.extract(page)
        self.assertIn("retailer reported", text)
        self.assertNotIn("rights reserved", text)

    def test_scripts_and_navigation_are_dropped(self):
        page = ("<article><p>Sign up for our newsletter to read more about this topic today.</p>"
                "<script>var x = '<p>fake paragraph text here for the test</p>';</script>"
                "<p>" + "Real reporting sentence about the event. " * 4 + "</p></article>")
        text = article.extract(page)
        self.assertIn("Real reporting", text)
        self.assertNotIn("fake paragraph", text)

    def test_short_page_is_reported_as_unreadable(self):
        with patch.object(article.urllib.request, "urlopen") as opener:
            response = opener.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b"<p>too short</p>"
            with patch.object(article, "allowed", return_value=(True, 0)):
                result = article.fetch_body("https://x.example/a")
            self.assertEqual(result["reason"], "no_readable_text")
            self.assertEqual(result["text"], "")

    def test_blocked_and_disallowed_are_distinct(self):
        with patch.object(article, "allowed", return_value=(False, 0)):
            self.assertEqual(article.fetch_body("https://x.example/a")["reason"],
                             "robots_disallowed")
        import urllib.error
        with patch.object(article, "allowed", return_value=(True, 0)), \
                patch.object(article.urllib.request, "urlopen",
                             side_effect=urllib.error.HTTPError("u", 403, "no", {}, None)):
            result = article.fetch_body("https://x.example/a")
            self.assertEqual((result["reason"], result["status"]), ("blocked", 403))


def news(identifier, title, publisher):
    return {"id": identifier, "title": title, "publisher": publisher, "kind": "news",
            "url": f"https://example.com/{identifier}",
            "published_at": "2026-11-27T09:00:00+00:00", "topics": [{"name": "fashion"}]}


class SelectTest(unittest.TestCase):
    def test_one_article_per_publisher_and_needs_two(self):
        items = [news("a", "Nike opens store", "WWD"), news("b", "Nike sale", "WWD"),
                 news("c", "Nike launches", "Hypebeast"),
                 news("d", "Salomon expands", "WWD")]
        events = verify.select_events(items)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["subject"], "nike")
        publishers = [row["publisher"] for row in events[0]["articles"]]
        self.assertEqual(publishers.count("WWD"), 1)   # one article per publisher
        self.assertEqual(len(publishers), 2)

    def test_cap_on_events(self):
        items = []
        for index, brand in enumerate(["Nike", "Adidas", "Puma", "Gucci", "Zara", "Bape"]):
            items.append(news(f"{brand}a", f"{brand} launches", "WWD"))
            items.append(news(f"{brand}b", f"{brand} expands", "Glossy"))
        self.assertLessEqual(len(verify.select_events(items, limit=3)), 3)


class VerdictTest(unittest.TestCase):
    def bodies(self, *texts):
        return [{"url": "u", "publisher": f"P{i}", "title": "t", "status": 200,
                 "reason": "ok", "text": text, "words": len(text.split())}
                for i, text in enumerate(texts)]

    def test_agreement_is_corroborated(self):
        with patch.object(verify.article, "fetch_body", side_effect=[
                {"url": "u", "status": 200, "text": "a " * 100, "reason": "ok"},
                {"url": "u", "status": 200, "text": "b " * 100, "reason": "ok"}]), \
                patch.object(verify, "_judge", return_value={
                    "same_event": True, "contradiction": False, "confidence": 0.9,
                    "reason": "same store opening"}):
            events = verify.verify_events(
                [{"subject": "nike", "publishers": ["A", "B"], "publisher_count": 2,
                  "articles": [news("a", "t", "A"), news("b", "t", "B")]}],
                "http://127.0.0.1/x", "m")
        self.assertEqual(events[0]["evidence_strength"], "corroborated")

    def test_disagreement_is_conflicting(self):
        with patch.object(verify.article, "fetch_body", side_effect=[
                {"url": "u", "status": 200, "text": "a " * 100, "reason": "ok"},
                {"url": "u", "status": 200, "text": "b " * 100, "reason": "ok"}]), \
                patch.object(verify, "_judge", return_value={
                    "same_event": True, "contradiction": True, "confidence": 0.8,
                    "reason": "different sales figures"}):
            events = verify.verify_events(
                [{"subject": "nike", "publishers": ["A", "B"], "publisher_count": 2,
                  "articles": [news("a", "t", "A"), news("b", "t", "B")]}],
                "http://127.0.0.1/x", "m")
        self.assertEqual(events[0]["evidence_strength"], "conflicting")

    def test_no_judge_model_means_unconfirmed_not_guessed(self):
        with patch.object(verify.article, "fetch_body", side_effect=[
                {"url": "u", "status": 200, "text": "a " * 100, "reason": "ok"},
                {"url": "u", "status": 200, "text": "b " * 100, "reason": "ok"}]):
            events = verify.verify_events(
                [{"subject": "nike", "publishers": ["A", "B"], "publisher_count": 2,
                  "articles": [news("a", "t", "A"), news("b", "t", "B")]}], None, None)
        self.assertEqual(events[0]["evidence_strength"], "unconfirmed")
        self.assertEqual(events[0]["comparisons"], [])

    def test_all_unreadable(self):
        with patch.object(verify.article, "fetch_body",
                          return_value={"url": "u", "status": 403, "text": "",
                                        "reason": "blocked"}):
            events = verify.verify_events(
                [{"subject": "nike", "publishers": ["A", "B"], "publisher_count": 2,
                  "articles": [news("a", "t", "A"), news("b", "t", "B")]}],
                "http://127.0.0.1/x", "m")
        self.assertEqual(events[0]["evidence_strength"], "unreadable")

    def test_judge_failure_does_not_claim_agreement(self):
        with patch.object(verify, "_chat", side_effect=TimeoutError):
            verdict = verify._judge("http://127.0.0.1/x", "m", "a" * 500, "b" * 500)
        self.assertFalse(verdict["same_event"])
        self.assertIn("judge_unavailable", verdict["reason"])


class PrivacyTest(unittest.TestCase):
    def report(self):
        return {"date": "2026-11-27", "generated_at": "2026-11-27T10:00:00+00:00",
                "policy": {}, "summary": {"events": 1},
                "events": [{"subject": "nike", "publishers": ["A", "B"], "publisher_count": 2,
                            "readable_articles": 2, "evidence_strength": "corroborated",
                            "same_event_confirmations": 1, "comparisons": [],
                            "bodies": [{"url": "u", "publisher": "A", "title": "t",
                                        "status": 200, "reason": "ok", "words": 100},
                                       {"url": "u2", "publisher": "B", "title": "t2",
                                        "status": 200, "reason": "ok", "words": 90}]}]}

    def test_publishable_view_carries_no_article_text(self):
        view = verify.publishable_view(self.report())
        blob = json.dumps(view)
        self.assertNotIn('"text"', blob)
        self.assertNotIn('"words"', blob)
        self.assertIn("corroborated", blob)

    def test_report_file_is_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = verify.write_report(self.report(), Path(tmp))
            payload = json.loads(path.read_text())
            self.assertEqual(payload["events"][0]["subject"], "nike")


if __name__ == "__main__":
    unittest.main()
