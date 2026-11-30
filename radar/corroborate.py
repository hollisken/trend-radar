"""Surface stories that several outlets reported, without claiming they are verified.

Two different, honestly-labelled signals:

  subject   — one named subject (a brand, company or work) appears in headlines
              from two or more publishers on the same day. This is a *lead*:
              "these outlets all wrote about Nike today". It does not claim the
              articles are about the same event, and it is not confirmation.

The earlier attempt to decide "these two headlines are the same event" from
titles alone was abandoned: with no article body there is no reliable way to
separate "same event, different wording" from "same words, different events".
The tests below pin that decision so the code does not creep back into guessing.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

# Words that look like names in Title Case headlines but are not subjects.
NOT_SUBJECTS = {
    "the", "and", "for", "with", "from", "into", "over", "after", "before", "about",
    "this", "that", "these", "those", "its", "his", "her", "their", "new", "first",
    "best", "top", "why", "how", "what", "when", "where", "who", "not", "all", "more",
    "most", "here", "now", "you", "your", "our", "we", "they", "she", "he", "it",
    "off", "out", "up", "so", "but", "one", "two", "three", "four", "five", "usd",
    "black", "friday", "cyber", "monday", "sale", "sales", "deals", "week", "weekend",
    "year", "month", "day", "days", "time", "times", "style", "fashion", "collection",
    "holiday", "holidays", "winter", "summer", "spring", "fall", "season", "edition",
    "launch", "launches", "release", "released", "announces", "includes", "including",
    # fragments of hyphenated compounds that survive tokenisation
    "pre", "post", "mid", "anti", "pro", "non", "semi", "eco", "ultra", "super",
}
# A subject is a capitalised word, or an all-caps acronym; both appear mid-headline.
SUBJECT = re.compile(r"\b([A-Z][a-z]{1,}(?:['’]s)?|[A-Z]{2,})\b")
MIN_PUBLISHERS = 2

# Brands the system dictionary happens to contain. Everything else that is a
# dictionary word ("are", "watch", "inspired") is ordinary language, not a name.
KNOWN_BRANDS = {
    "nike", "adidas", "puma", "zara", "gucci", "salomon", "bape", "casetify", "macy",
    "amazon", "disney", "apple", "nvidia", "samsung", "sony", "kohl", "target",
    "walmart", "louis", "vuitton", "hermes", "chanel", "prada", "dior", "balenciaga",
    "kering", "lvmh", "shein", "temu", "tiktok", "google", "microsoft", "meta",
    "openai", "tesla", "netflix", "sephora", "ulta", "birkin", "hypebeast", "wwd",
}
DICTIONARY = "/usr/share/dict/american-english"
_WORDS: set[str] = set()


def _clean(word: str) -> str:
    lowered = unicodedata.normalize("NFKC", word).lower()
    return lowered.removesuffix("'s").removesuffix("’s").strip(".,")


def load_dictionary() -> int:
    global _WORDS
    if _WORDS:
        return len(_WORDS)
    try:
        import pathlib
        _WORDS = {word.strip().lower()
                  for word in pathlib.Path(DICTIONARY).read_text(errors="ignore").split()
                  if word.strip()}
    except OSError:
        _WORDS = set()
    return len(_WORDS)


def subjects(title: str) -> set[str]:
    """Named subjects in a headline, minus ordinary capitalised words.

    Title Case makes every first word look like a name, so the filter is
    linguistic: a word the English dictionary contains is ordinary language
    unless it is a known brand. Without a dictionary only known brands qualify,
    so the section degrades to fewer leads rather than to noise.
    """
    load_dictionary()
    found = set()
    for word in SUBJECT.findall(title or ""):
        name = _clean(word)
        if len(name) < 4 or name in NOT_SUBJECTS:
            continue
        if name not in KNOWN_BRANDS and (not _WORDS or name in _WORDS):
            continue
        found.add(name)
    return found


def subject_leads(items: list[dict]) -> list[dict]:
    """Subjects carried by two or more publishers in the given items.

    Each lead lists every article about that subject across outlets, so a reader
    can open them and judge for themselves whether they describe one event.
    """
    news = [item for item in items if item.get("kind", "news") == "news"]
    by_subject: dict[str, list[dict]] = defaultdict(list)
    for item in news:
        for name in subjects(item.get("title", "")):
            by_subject[name].append(item)

    leads = []
    for name, rows in by_subject.items():
        publishers = sorted({(row.get("publisher") or "").strip() for row in rows} - {""})
        if len(publishers) < MIN_PUBLISHERS:
            continue
        rows = sorted(rows, key=lambda row: row.get("published_at") or "")
        leads.append({
            "subject": name,
            "publishers": publishers,
            "publisher_count": len(publishers),
            "items": rows,
            "article_count": len(rows),
            "earliest": rows[0].get("published_at") or "",
        })
    leads.sort(key=lambda lead: (-lead["publisher_count"], -lead["article_count"], lead["subject"]))
    return leads
