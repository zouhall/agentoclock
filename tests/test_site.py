from __future__ import annotations

import html
import os
import re
import unittest
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")

EXTERNAL = re.compile(r"^(?:[a-z][a-z0-9+.-]*:)?//", re.I)
CSS_URL = re.compile(r"""url\(\s*(['"]?)(.*?)\1\s*\)""")
QUIET_TAGS = {"script", "style", "pre", "code"}


def read(*parts, mode="r"):
    with open(os.path.join(*parts), mode, **({} if "b" in mode else {"encoding": "utf-8"})) as f:
        return f.read()


class Page(HTMLParser):
    """What the page fetches, what it links to, its ids, and the prose a reader sees."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.fetches = []
        self.links = []
        self.ids = set()
        self.prose = []
        self._quiet = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag == "link" and "href" in attrs and attrs.get("rel") != "canonical":
            self.fetches.append(attrs["href"])
        for name in ("src", "poster", "data"):
            if name in attrs:
                self.fetches.append(attrs[name])
        if "srcset" in attrs:
            self.fetches.extend(part.split()[0] for part in attrs["srcset"].split(",") if part.strip())
        if tag in QUIET_TAGS:
            self._quiet += 1

    def handle_endtag(self, tag):
        if tag in QUIET_TAGS:
            self._quiet -= 1

    def handle_data(self, data):
        if not self._quiet:
            self.prose.append(data)


def parse_page():
    page = Page()
    page.feed(read(SITE, "index.html"))
    return page


def local_file(url):
    path = os.path.join(SITE, urlsplit(url).path.lstrip("/"))
    if path.endswith("/"):
        path = os.path.join(path, "index.html")
    return os.path.normpath(path)


class SiteTest(unittest.TestCase):
    def test_prompt_txt_is_a_copy_of_the_prompt(self):
        self.assertEqual(read(SITE, "prompt.txt", mode="rb"), read(ROOT, "PROMPT.md", mode="rb"), "cp PROMPT.md site/prompt.txt")

    def test_the_page_carries_the_long_prompt(self):
        match = re.search(r'<code id="prompt-long">(.*?)</code>', read(SITE, "index.html"), re.S)
        self.assertIsNotNone(match)
        self.assertEqual(html.unescape(match.group(1)), read(ROOT, "PROMPT.md"), "paste html.escape(PROMPT.md, quote=False) into #prompt-long")

    def test_every_local_reference_exists(self):
        page = parse_page()
        refs = page.fetches + page.links + [m.group(2) for m in CSS_URL.finditer(read(SITE, "styles.css"))]
        self.assertTrue(refs)
        for url in refs:
            if EXTERNAL.match(url) or url.startswith(("mailto:", "data:")):
                continue
            with self.subTest(url=url):
                if url.startswith("#"):
                    self.assertIn(url[1:], page.ids)
                else:
                    self.assertTrue(os.path.isfile(local_file(url)), url)

    def test_nothing_loads_from_another_host(self):
        page = parse_page()
        css = read(SITE, "styles.css")
        loaded = page.fetches + [m.group(2) for m in CSS_URL.finditer(css)]
        self.assertEqual([url for url in loaded if EXTERNAL.match(url)], [])
        self.assertNotRegex(css, r"@import")
        self.assertNotRegex(read(SITE, "app.js"), r"https?://")

    def test_the_page_speaks_in_the_first_person_singular(self):
        prose = " ".join(parse_page().prose)
        self.assertEqual(re.findall(r"\b(?:we|our)\b", prose, re.I), [])


if __name__ == "__main__":
    unittest.main()
