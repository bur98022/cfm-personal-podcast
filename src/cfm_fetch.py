import re
from urllib.parse import urlsplit
import requests
from bs4 import BeautifulSoup

def fetch_cfm_week_text(url: str, timeout: int = 30, *, strict_lesson: bool = False) -> str:
    """
    Fetch and extract readable text from a Come, Follow Me week page.
    This is a best-effort HTML extraction for personal use.
    """
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; CFMPersonalPodcast/1.0)"
    }
    resp = requests.get(url, headers=headers, timeout=timeout)
    resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "lxml")

    # Try common containers first
    candidates = []
    for selector in [
        "article",
        "main",
        "div.manual-page",
        "div.content",
        "div.page-content",
    ]:
        node = soup.select_one(selector)
        if node:
            candidates.append(node)

    root = candidates[0] if candidates else soup
    if strict_lesson:
        requested = urlsplit(url)
        article = soup.select_one("article[data-content-type='chapter']")
        expected_uri = requested.path.removeprefix("/study")
        if (requested.scheme != "https"
                or requested.hostname != "www.churchofjesuschrist.org"
                or not re.fullmatch(r"/manual/come-follow-me-for-home-and-church-new-testament-2027/\d{2}", expected_uri)
                or urlsplit(resp.url).hostname != requested.hostname
                or not article
                or article.get("data-uri") != expected_uri
                or article.get("lang") not in ("en", "eng")
                or not article.select_one(".body-block")):
            raise ValueError("The Church site did not return the requested 2027 English lesson.")
        root = article

    # Remove obvious non-content
    for tag in root.select("nav, header, footer, aside, script, style"):
        tag.decompose()

    text = root.get_text("\n", strip=True)

    # Clean up excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    if strict_lesson and len(text) < 500:
        raise ValueError("The 2027 lesson did not contain sufficient readable text.")

    # Keep it from being absurdly large (rare, but safe)
    if len(text) > 120_000:
        text = text[:120_000] + "\n\n[TRUNCATED]"
    return text
