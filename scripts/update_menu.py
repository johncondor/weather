"""Find the current Cornwall lunch menu on the ACSD school meals page and
write its link to menu.json. Standard library only, so the GitHub Action
needs no installs.

How it finds the menu: it walks the page in order, remembers the last bit of
text that looks like "Cornwall <anything> Menu", and takes the first
resource-manager link after it. The month name can change freely.
"""
import json
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin

PAGE = "https://www.acsdvt.org/families/school-meals"
SCHOOL = "Cornwall"
OUT = sys.argv[1] if len(sys.argv) > 1 else "menu.json"

HEADERS = {"User-Agent": "Mozilla/5.0 (family weather page menu check)"}
TITLE_RE = re.compile(rf"\b{SCHOOL}\b.*\bmenu\b", re.I)


class MenuFinder(HTMLParser):
    def __init__(self):
        super().__init__()
        self.title = None    # last "Cornwall ... Menu" text seen
        self.found = None    # (title, href) once located

    def handle_data(self, data):
        text = " ".join(data.split())
        if self.found is None and TITLE_RE.search(text) and len(text) < 80:
            self.title = text

    def handle_starttag(self, tag, attrs):
        if self.found or tag != "a" or not self.title:
            return
        href = dict(attrs).get("href") or ""
        if "/resource-manager/view/" in href:
            self.found = (self.title, href)


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.geturl(), resp.read()


def main():
    _, body = fetch(PAGE)
    finder = MenuFinder()
    finder.feed(body.decode("utf-8", "replace"))
    if not finder.found:
        sys.exit(f"Could not find a '{SCHOOL} ... Menu' link on {PAGE}")

    title, href = finder.found
    view_url = urljoin(PAGE, href)
    image_url, _ = fetch(view_url)  # follows the redirect to the real file

    data = {
        "school": SCHOOL,
        "title": title,
        "view_url": view_url,
        "image_url": image_url,
        "source_page": PAGE,
    }

    # Keep the old timestamp if nothing changed, so the Action doesn't
    # make a pointless commit every day.
    try:
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    same = all(old.get(k) == v for k, v in data.items())
    data["checked"] = old.get("checked") if same else datetime.now(timezone.utc).isoformat(timespec="seconds")

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print(("unchanged: " if same else "updated: ") + json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
