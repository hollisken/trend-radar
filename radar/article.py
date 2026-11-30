"""Fetch and extract the readable body of a public article, for internal review only.

Rules this module enforces:
- robots.txt is consulted per host; a disallowed path is never fetched.
- The host's Crawl-delay is honoured (retaildive.com states 5 seconds).
- Responses are bounded; a 403/404 is recorded as unavailable, never retried.
- Extracted text is used locally to judge the story. It is never published and
  never written into the repository (see POLICY.md).
"""
from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request

USER_AGENT = "trend-radar/0.1 (+metadata only; see POLICY.md)"
MAX_BYTES = 1_500_000
TIMEOUT = 20
DEFAULT_DELAY = 3.0
MIN_PARAGRAPH = 80

_robots: dict[str, dict] = {}
_last_hit: dict[str, float] = {}

SCRIPT = re.compile(r"<(script|style|noscript|svg|form)[^>]*>.*?</\1>", re.S | re.I)
PARAGRAPH = re.compile(r"<p[^>]*>(.*?)</p>", re.S | re.I)
ARTICLE = re.compile(r"<article[^>]*>(.*?)</article>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
NAV_HINTS = re.compile(
    r"(sign up|subscribe|newsletter|cookie|privacy policy|all rights reserved|"
    r"advertisement|share this|follow us|terms of (use|service)|already a member|"
    r"got a tip|weekend\b.*beauty inc)", re.I)


def _parse_robots(text: str) -> dict:
    """Collect the rules for the wildcard agent.

    Python's urllib.robotparser mishandles a file whose first group is
    "User-agent: *" followed by other agents: it reports article pages on
    retaildive.com as disallowed when the rules only block admin paths. Parsing
    the small grammar here keeps the decision correct and auditable.
    """
    rules: dict = {"allow": [], "disallow": [], "delay": DEFAULT_DELAY}
    active = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        field, _, value = line.partition(":")
        field, value = field.strip().lower(), value.strip()
        if field == "user-agent":
            active = value == "*"
        elif not active:
            continue
        elif field == "disallow" and value:
            rules["disallow"].append(value)
        elif field == "allow" and value:
            rules["allow"].append(value)
        elif field == "crawl-delay":
            try:
                rules["delay"] = float(value)
            except ValueError:
                pass
    return rules


def _rules(host: str) -> dict:
    if host in _robots:
        return _robots[host]
    request = urllib.request.Request(f"https://{host}/robots.txt",
                                     headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            rules = _parse_robots(response.read(400_000).decode("utf-8", "replace"))
    except (urllib.error.URLError, OSError):
        rules = None                     # unreadable robots.txt: do not guess
    _robots[host] = rules
    return rules


def allowed(url: str) -> tuple[bool, float]:
    """Whether robots.txt permits fetching this path, and the crawl delay."""
    parts = urllib.parse.urlsplit(url)
    host = (parts.hostname or "").lower()
    if not host:
        return False, DEFAULT_DELAY
    rules = _rules(host)
    if rules is None:
        return False, DEFAULT_DELAY
    path = parts.path or "/"
    best_allow = max((rule for rule in rules["allow"] if path.startswith(rule)),
                     key=len, default=None)
    best_deny = max((rule for rule in rules["disallow"] if path.startswith(rule)),
                    key=len, default=None)
    if best_deny and (best_allow is None or len(best_allow) < len(best_deny)):
        return False, rules["delay"]
    return True, rules["delay"]


def _throttle(host: str, delay: float) -> None:
    previous = _last_hit.get(host)
    if previous is not None:
        wait = delay - (time.monotonic() - previous)
        if wait > 0:
            time.sleep(wait)
    _last_hit[host] = time.monotonic()


def _text(fragment: str) -> str:
    return html.unescape(TAG.sub(" ", fragment)).strip()


def extract(body: str) -> str:
    """Readable article text: paragraphs from <article> when present, else the page."""
    cleaned = SCRIPT.sub(" ", body)
    scope = cleaned
    if match := ARTICLE.search(cleaned):
        scope = match.group(1)
    paragraphs = [_text(chunk) for chunk in PARAGRAPH.findall(scope)]
    keep = [p for p in paragraphs
            if len(p) >= MIN_PARAGRAPH and not NAV_HINTS.search(p)]
    if not keep:                       # some sites put text outside <article>
        paragraphs = [_text(chunk) for chunk in PARAGRAPH.findall(cleaned)]
        keep = [p for p in paragraphs
                if len(p) >= MIN_PARAGRAPH and not NAV_HINTS.search(p)]
    text = " ".join(re.sub(r"\s+", " ", p) for p in keep)
    return text[:12000]


def fetch_body(url: str) -> dict:
    """Return {url, status, text, reason}. Never raises."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    ok, delay = allowed(url)
    if not ok:
        return {"url": url, "status": None, "text": "", "reason": "robots_disallowed"}
    _throttle(host, delay)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                   "Accept": "text/html"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read(MAX_BYTES)
            status = response.status
    except urllib.error.HTTPError as exc:
        return {"url": url, "status": exc.code, "text": "",
                "reason": "blocked" if exc.code in (401, 403, 429) else f"http_{exc.code}"}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return {"url": url, "status": None, "text": "",
                "reason": f"transport_{type(exc).__name__}"}
    text = extract(raw.decode("utf-8", "replace"))
    if len(text.split()) < 80:
        return {"url": url, "status": status, "text": "",
                "reason": "no_readable_text"}   # paywall, JS-only page, or a stub
    return {"url": url, "status": status, "text": text, "reason": "ok"}
