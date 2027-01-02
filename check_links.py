#!/usr/bin/env python3
"""Asks each site that index.html links to whether the page is still there.

    python3 check_links.py

Run it by hand. The tests only check how links are written, so that another
site's bad day never fails a pull request.
"""
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit

PAGE = Path(__file__).resolve().parent / 'index.html'


class Link(str):
    """A link, and whether the place it goes to inside the page exists."""
    target = True


def links(html):
    """Every href, and every address written out in the text, once each."""
    ids = set(re.findall(r'\bid="([^"]+)"', html))
    html = re.sub(r'xmlns(?::\w+)?="[^"]*"', '', html).replace('http://www.w3.org/2000/svg', '')
    hrefs = [unescape(h) for h in re.findall(r'\bhref\s*=\s*"([^"]*)"', html)]
    text = re.sub(r'\bhref\s*=\s*"[^"]*"', '', html)
    written = [u.rstrip('.,;:') for u in re.findall(r'https?://[^\s"\'<>`]+', text)]
    out = []
    for u in dict.fromkeys(hrefs + written):
        link = Link(u)
        link.target = not u.startswith('#') or u[1:] in ids
        out.append(link)
    return out


def badly_formed(found):
    def good(u):
        if u.startswith('#'):
            return u.target
        parts = urlsplit(u)
        return parts.scheme in ('http', 'https') and re.fullmatch(r'[\w-]+(\.[\w-]+)+(:\d+)?', parts.netloc) and not re.search(r'\s', u)
    return [u for u in found if not good(u)]


def answer(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (link check)'})
    try:
        with urllib.request.urlopen(request, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except (OSError, ValueError) as e:
        return str(getattr(e, 'reason', e))


def main():
    found = links(PAGE.read_text(encoding='utf-8'))
    bad = badly_formed(found)
    out = [u for u in found if u not in bad and not u.startswith('#')]
    if not found:
        print('The page has no links.')
    for u in bad:
        print(f'badly written  {u!r}')
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(answer, out))
    for u, a in zip(out, answers):
        print(f'{"ok" if a == 200 else "CHECK":5}  {a}  {u}')
    return 1 if bad or any(a != 200 for a in answers) else 0


if __name__ == '__main__':
    sys.exit(main())
