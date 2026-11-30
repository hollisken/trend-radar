"""The multi-outlet section must never invent agreement between articles.

These tests mostly hold a line. An earlier version tried to decide "these two
headlines are the same event" and produced confident, plainly wrong merges (two
different designers' Pre-Fall collections as one story). That approach was
removed. What remains is a lead list: subjects several outlets mentioned,
labelled as leads rather than proof.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from radar.corroborate import MIN_PUBLISHERS, load_dictionary, subject_leads, subjects


def news(identifier, title, publisher, kind="news"):
    return {"id": identifier, "title": title, "publisher": publisher, "kind": kind,
            "published_at": "2026-11-27T09:00:00+00:00",
            "url": f"https://example.com/{identifier}"}


class SubjectTest(unittest.TestCase):
    def test_dictionary_available(self):
        # if this fails the filter degrades to known brands only (safe, but the
        # tests below would be measuring the wrong thing)
        self.assertGreater(load_dictionary(), 1000)

    def test_brand_is_a_subject(self):
        self.assertIn("nike", subjects("Nike Opens First-ever Running Store in Shanghai"))

    def test_ordinary_capitalised_words_are_not_subjects(self):
        for title in ["The Best Black Friday Clothing Deals, According to My Most Stylish Colleagues",
                      "How Harry and Meghan Could Avoid Royal Headaches",
                      "Why Kohl's Footwear Sales Grew in Q3"]:
            got = subjects(title)
            for word in ("best", "black", "friday", "how", "why"):
                self.assertNotIn(word, got)

    def test_possessive_is_normalised(self):
        self.assertEqual(subjects("Salomon's Secret Black Friday Sale"),
                         subjects("Salomon Launches Holiday Capsule"))

    def test_unknown_lowercase_word_is_not_a_subject(self):
        self.assertNotIn("walking", subjects("Walking through the winter market"))


class LeadTest(unittest.TestCase):
    def test_one_publisher_is_not_a_lead(self):
        items = [news("a", "Nike launches a new runner", "WWD"),
                 news("b", "Nike opens a store", "WWD")]
        self.assertEqual(subject_leads(items), [])

    def test_two_publishers_make_a_lead(self):
        items = [news("a", "Nike launches a new runner", "WWD"),
                 news("b", "Nike opens a Shanghai store", "Hypebeast")]
        leads = subject_leads(items)
        self.assertEqual(len(leads), 1)
        self.assertEqual(leads[0]["subject"], "nike")
        self.assertEqual(leads[0]["publishers"], ["Hypebeast", "WWD"])
        self.assertEqual(leads[0]["article_count"], 2)

    def test_lead_keeps_every_article_for_the_reader_to_judge(self):
        items = [news("a", "Nike launches a new runner", "WWD"),
                 news("b", "Nike opens a Shanghai store", "Hypebeast"),
                 news("c", "Nike earnings beat forecasts", "Retail Dive")]
        lead = subject_leads(items)[0]
        self.assertEqual(lead["article_count"], 3)
        self.assertEqual([row["id"] for row in lead["items"]], ["a", "b", "c"])

    def test_papers_and_repos_are_not_leads(self):
        items = [news("p", "Nike data release", "arXiv", kind="paper"),
                 news("r", "Nike tools", "GitHub", kind="repo")]
        self.assertEqual(subject_leads(items), [])

    def test_leads_ranked_by_number_of_publishers(self):
        items = [news("a", "Nike launches", "P1"), news("b", "Nike opens", "P2"),
                 news("c", "Salomon launches", "P1"), news("d", "Salomon opens", "P2"),
                 news("e", "Salomon expands", "P3")]
        leads = subject_leads(items)
        self.assertEqual(leads[0]["subject"], "salomon")
        self.assertGreaterEqual(leads[0]["publisher_count"], 3)

    def test_threshold_is_two_publishers(self):
        self.assertEqual(MIN_PUBLISHERS, 2)


class NoFalseMergeTest(unittest.TestCase):
    """The specific mistakes the removed event-merging code made."""

    def test_two_designers_same_season_are_not_linked(self):
        items = [news("a", "McQueen Pre-Fall 2027: Midnight in the Garden", "WWD"),
                 news("b", "Victoria Beckham Pre-Fall 2027: Down to Earth", "Glossy")]
        self.assertEqual(subject_leads(items), [])

    def test_two_sale_roundups_are_not_linked(self):
        items = [news("a", "On's Under-the-Radar Black Friday Sale Includes Sneakers", "WWD"),
                 news("b", "Macy's Viral Black Friday Diamonds Sale, With Rings", "Glossy")]
        self.assertEqual(subject_leads(items), [])

    def test_different_shows_are_not_linked(self):
        items = [news("a", "Where to Watch Holiday Ever After: A Disney Special", "WWD"),
                 news("b", "Where to Watch the Postponed Macy's Thanksgiving Parade", "Glossy")]
        self.assertEqual(subject_leads(items), [])


if __name__ == "__main__":
    unittest.main()
