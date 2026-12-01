"""Find the current Cornwall lunch menu and the ACSD school-year calendar on
the district website, and write their links to menu.json and calendar.json.
Standard library only, so the GitHub Action needs no installs.

How it finds them: it walks each page in order, remembers the last bit of
text that looks like a title ("Cornwall <month> Menu", "2026-2027 Calendar"),
and takes the first matching link after it. Month and year can change freely.

Usage: python scripts/update_menu.py [output folder]   (default: current folder)
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin

SCHOOL = "Cornwall"
MEALS_PAGE = "https://www.acsdvt.org/families/school-meals"
CALENDAR_PAGE = "https://www.acsdvt.org/families/school-calendar"
OUT_DIR = sys.argv[1] if len(sys.argv) > 1 else "."

HEADERS = {"User-Agent": "Mozilla/5.0 (family weather page menu check)"}
MENU_TITLE = re.compile(rf"\b{SCHOOL}\b.*\bmenu\b", re.I)
CALENDAR_TITLE = re.compile(r"\b\d{4}\s*[-–]\s*\d{4}\s+calendar\b", re.I)


class LinkAfterTitle(HTMLParser):
    """Finds the first link matching `want_href` that comes after text
    matching `title_re`."""

    def __init__(self, title_re, want_href):
        super().__init__()
        self.title_re = title_re
        self.want_href = want_href
        self.title = None    # last matching title text seen
        self.found = None    # (title, href) once located

    def handle_data(self, data):
        text = " ".join(data.split())
        if self.found is None and self.title_re.search(text) and len(text) < 80:
            self.title = text

    def handle_starttag(self, tag, attrs):
        if self.found or tag != "a" or not self.title:
            return
        href = dict(attrs).get("href") or ""
        if self.want_href(href):
            self.found = (self.title, href)


def fetch(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.geturl(), resp.read()


def find_link(page, title_re, want_href, what):
    _, body = fetch(page)
    finder = LinkAfterTitle(title_re, want_href)
    finder.feed(body.decode("utf-8", "replace"))
    if not finder.found:
        sys.exit(f"Could not find the {what} link on {page}")
    title, href = finder.found
    return title, urljoin(page, href)


def write_json(name, data):
    """Write data to OUT_DIR/name. Keep the old 'checked' timestamp if nothing
    changed, so the Action doesn't make a pointless commit every day."""
    path = os.path.join(OUT_DIR, name)
    try:
        with open(path, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = {}
    same = all(old.get(k) == v for k, v in data.items())
    data["checked"] = old.get("checked") if same else datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")
    print(f"{name} " + ("unchanged: " if same else "updated: ") + json.dumps(data, indent=2))


def update_menu():
    title, view_url = find_link(
        MEALS_PAGE, MENU_TITLE, lambda h: "/resource-manager/view/" in h,
        f"'{SCHOOL} ... Menu'")
    image_url, _ = fetch(view_url)  # follows the redirect to the real file
    write_json("menu.json", {
        "school": SCHOOL,
        "title": title,
        "view_url": view_url,
        "image_url": image_url,
        "source_page": MEALS_PAGE,
    })


def update_calendar():
    title, pdf_url = find_link(
        CALENDAR_PAGE, CALENDAR_TITLE, lambda h: h.lower().split("?")[0].endswith(".pdf"),
        "'YYYY-YYYY Calendar' PDF")
    write_json("calendar.json", {
        "title": title,
        "pdf_url": pdf_url,
        "source_page": CALENDAR_PAGE,
    })


def main():
    # Run both, then fail if either failed, so one broken page doesn't stop
    # the other link from updating.
    failed = []
    for step in (update_menu, update_calendar):
        try:
            step()
        except SystemExit as e:
            failed.append(str(e))
        except Exception as e:
            failed.append(f"{step.__name__}: {e!r}")
    if failed:
        sys.exit("\n".join(failed))


if __name__ == "__main__":
    main()
