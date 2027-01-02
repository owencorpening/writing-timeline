"""The page, opened from disk in headless Chrome. No network is used.

    python3 -m venv .venv
    .venv/bin/pip install playwright
    .venv/bin/python -m unittest discover -s tests

It uses Google Chrome, or Chromium from `.venv/bin/playwright install chromium`.
"""
import os
import sys
import unittest
from collections import Counter

from playwright.sync_api import Error, sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import check_links  # noqa: E402

# PAGE=another.html runs the same tests on another copy of the page.
URL = 'file://' + os.path.abspath(os.environ.get('PAGE', os.path.join(ROOT, 'index.html')))
GROUPS = ['Mesopotamian', 'Egyptian', 'East Asian', 'South Asian', 'Semitic', 'European', 'Other', 'Aegean']


def setUpModule():
    global PW, BROWSER
    PW = sync_playwright().start()
    try:
        BROWSER = PW.chromium.launch(channel='chrome')
    except Error:
        BROWSER = PW.chromium.launch()


def tearDownModule():
    BROWSER.close()
    PW.stop()


def year(y):
    return f'{-y} BCE' if y < 0 else f'{y} CE'


class Page(unittest.TestCase):
    def setUp(self):
        self.errors, self.requests = [], []

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertEqual([u for u in self.requests if u != URL], [], 'the page asked for something else')

    def open(self, width=1280, **options):
        ctx = BROWSER.new_context(viewport={'width': width, 'height': 800}, **options)
        ctx.set_default_timeout(5000)
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.on('request', lambda r: self.requests.append(r.url))
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.on('console', lambda m: self.errors.append(m.text) if m.type in ('error', 'warning') else None)
        page.goto(URL)
        return page

    def slide(self, page, which, value):
        page.evaluate('''([id, v]) => { const e = document.getElementById(id); e.value = v;
                         e.dispatchEvent(new Event('input', {bubbles: true})); }''', [which, str(value)])

    def drawn(self, page):
        """[name, year, left of the dot] for each entry, in the order a screen reader meets them."""
        return page.evaluate('''() => [...document.querySelectorAll('.ev-g')].map(g =>
            [...[...g.querySelectorAll('text')].map(t => t.textContent), +g.querySelector('circle').getAttribute('cx')])''')


class Entries(Page):
    def setUp(self):
        super().setUp()
        self.page = self.open()
        self.entries = self.page.evaluate('events')

    def test_none_is_empty(self):
        self.assertTrue(self.entries)
        for e in self.entries:
            with self.subTest(e.get('n')):
                self.assertEqual(sorted(e), ['c', 'd', 'n', 'r', 'up', 'y'])
                self.assertIsInstance(e['y'], int)
                self.assertNotEqual(e['y'], 0, 'there was no year 0')
                self.assertIn(e['up'], (0, 1))
                self.assertIn(e['c'], GROUPS)
                for key in 'ndr':
                    self.assertEqual(e[key], e[key].strip())
                    self.assertTrue(e[key])

    def test_none_is_doubled(self):
        for key in 'nd':
            count = Counter(' '.join(e[key].lower().split()) for e in self.entries)
            self.assertEqual([k for k, n in count.items() if n > 1], [])

    def test_all_are_drawn_in_order_of_date(self):
        drawn = self.drawn(self.page)
        self.assertEqual(sorted((n, y) for n, y, _ in drawn), sorted((e['n'], year(e['y'])) for e in self.entries))
        when = {e['n']: e['y'] for e in self.entries}
        years = [when[n] for n, _, _ in drawn]
        self.assertEqual(years, sorted(years), 'oldest first')
        left = [x for _, _, x in drawn]
        self.assertEqual(left, sorted(left), 'left to right')
        start, end = self.page.evaluate('[START, END]')
        self.assertTrue(all(start <= y <= end for y in years), 'on the axis')

    def test_each_opens_its_own_text_and_source(self):
        by_name = {e['n']: e for e in self.entries}
        for i, (name, when, _) in enumerate(self.drawn(self.page)):
            with self.subTest(name):
                self.page.locator('.ev-g').nth(i).locator('circle').dispatch_event('click')
                e = by_name[name]
                self.assertEqual(self.page.locator('#detail > *').all_text_contents(), [f'{name} — {when}', e['d'], f'Source: {e["r"]}'])

    def test_the_buttons_show_one_group(self):
        names = self.page.locator('.fbtn').all_inner_texts()
        self.assertEqual(names, ['All', *GROUPS])
        for name in [*names[1:], 'All']:
            self.page.get_by_role('button', name=name, exact=True).first.click()
            want = sum(name in ('All', e['c']) for e in self.entries)
            self.assertGreater(want, 0, name)
            self.assertEqual(self.page.locator('.ev-g[tabindex="0"]').count(), want, name)
            self.assertEqual(self.page.locator('.fbtn[aria-pressed=true]').all_inner_texts(), [name])
            self.slide(self.page, 'zoom', 3)  # drawing it again keeps the choice
            self.assertEqual(self.page.locator('.ev-g[tabindex="0"]').count(), want, name)


# Labels that are cut off, or that touch another label.
CROWDED = r'''() => {
  const edge = document.getElementById('tlsvg').getBoundingClientRect(), out = [];
  const all = [...document.querySelectorAll('#tlsvg text')].map(t => [t.textContent, t.getBoundingClientRect(), t.parentElement]);
  all.forEach(([a, r, g], i) => {
    if (r.left < edge.left - .5 || r.right > edge.right + .5 || r.top < edge.top || r.bottom > edge.bottom) out.push(`${a} is cut off`);
    all.slice(i + 1).forEach(([b, q, h]) => {
      const x = Math.min(r.right, q.right) - Math.max(r.left, q.left), y = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
      if (x > 1 && y > 3 && g !== h) out.push(`${a} touches ${b}`);
    });
  });
  return out; }'''

# Text or a dot too close to its background (WCAG 2.2 AA), tiny text, or anything off the side.
READABLE = r'''() => {
  const rgb = c => c.match(/[\d.]+/g).map(Number), out = [];
  const lum = c => { const [r, g, b] = c.map(v => { v /= 255; return v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
    return .2126 * r + .7152 * g + .0722 * b; };
  const behind = e => { for (; e; e = e.parentElement) { const c = rgb(getComputedStyle(e).backgroundColor);
    if (c.length < 4 || c[3] > 0) return c.slice(0, 3); } return [255, 255, 255]; };
  const ratio = (color, e) => {
    let see = color[3] ?? 1; for (let p = e; p; p = p.parentElement) see *= getComputedStyle(p).opacity;
    const back = behind(e), a = lum(color.slice(0, 3).map((v, i) => v * see + back[i] * (1 - see))), b = lum(back);
    return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); };
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const e = walk.currentNode.parentElement, text = walk.currentNode.data.trim();
    if (!text || e.matches('script') || !e.checkVisibility()) continue;
    const s = getComputedStyle(e), svg = !!e.closest('svg'), r = ratio(rgb(svg ? s.fill : s.color), e);
    if (r < 4.5) out.push(`${text.slice(0, 40)}: contrast ${r.toFixed(2)}`);
    if (parseFloat(s.fontSize) < 11) out.push(`${text.slice(0, 40)}: ${s.fontSize}`);
    const box = document.createRange(); box.selectNodeContents(walk.currentNode);
    const b = box.getBoundingClientRect();
    if (!svg && (b.left < 0 || b.right > innerWidth)) out.push(`${text.slice(0, 40)}: off the side`);
  }
  document.querySelectorAll('.ev-g circle').forEach(e => { const r = ratio(rgb(getComputedStyle(e).fill), e);
    if (r < 3) out.push(`dot of ${e.parentElement.textContent}: contrast ${r.toFixed(2)}`); });
  document.querySelectorAll('button, input').forEach(e => { const r = e.getBoundingClientRect();
    if (r.left < 0 || r.right > innerWidth) out.push(`${e.id || e.textContent} is off the side`);
    if (e.matches('button') && Math.min(r.width, r.height) < 24) out.push(`${e.textContent} is too small to press`); });
  if (document.documentElement.scrollWidth > innerWidth) out.push(`the page is ${document.documentElement.scrollWidth} wide`);
  return [...new Set(out)]; }'''


class Layout(Page):
    def test_labels_never_touch_or_get_cut_off(self):
        page = self.open()
        for zoom in (1, 2, 4.25, 8):
            for size in (9, 14, 17):
                with self.subTest(zoom=zoom, size=size):
                    self.slide(page, 'zoom', zoom)
                    self.slide(page, 'fsize', size)
                    self.assertEqual(page.evaluate(CROWDED), [])

    def test_readable_on_a_phone_and_a_desktop_light_and_dark(self):
        for scheme in ('light', 'dark'):
            for width in (320, 390, 1280):
                with self.subTest(scheme=scheme, width=width):
                    page = self.open(width, color_scheme=scheme)
                    self.assertEqual(page.evaluate(READABLE), [])
                    for group in GROUPS:  # the chosen entry's title has its group's colour
                        page.locator(f'.ev-g[data-c="{group}"]').first.locator('circle').dispatch_event('click')
                        self.assertEqual(page.evaluate(READABLE), [], group)
                    page.get_by_role('button', name='All', exact=True).hover()
                    self.assertEqual(page.evaluate(READABLE), [], 'under the pointer')

    def test_a_finger_can_scroll_the_page_from_the_timeline(self):
        page = self.open(320)
        self.assertEqual(page.evaluate("getComputedStyle(document.getElementById('tl-scroll')).touchAction"), 'auto')


FOCUS = '''() => { const e = document.activeElement, s = getComputedStyle(e), r = e.getBoundingClientRect();
  return {name: e.getAttribute('aria-label') || (e.labels && e.labels.length ? e.labels[0].textContent : e.textContent.trim()),
          ring: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) >= 2,
          seen: r.left >= -1 && r.left < innerWidth && r.bottom > 0 && r.top < innerHeight,
          body: e === document.body}; }'''


class Keyboard(Page):
    def test_tab_reaches_everything_with_a_ring_on_screen(self):
        for width in (320, 1280):
            with self.subTest(width=width):
                page = self.open(width)
                entries = page.evaluate('events')
                names = []
                for _ in range(len(entries) + 20):
                    page.keyboard.press('Tab')
                    at = page.evaluate(FOCUS)
                    if at['body']:
                        break
                    names.append(at['name'])
                    self.assertTrue(at['ring'], f'{at["name"]} has no ring')
                    self.assertTrue(at['seen'], f'{at["name"]} is off the screen')
                self.assertEqual(names[:11], ['Zoom', 'Font', 'All', *GROUPS])
                self.assertEqual(sorted(names[11:]), sorted(f'{e["n"]}, {year(e["y"])}, {e["c"]}' for e in entries))

    def test_enter_and_space_open_an_entry_and_the_keys_move_the_sliders(self):
        page = self.open()
        entry = page.locator('.ev-g')
        for i, key in enumerate(('Enter', 'Space')):
            entry.nth(i).focus()
            before = page.evaluate('scrollY')
            page.keyboard.press(key)
            self.assertIn(entry.nth(i).locator('text').first.text_content(), page.locator('#detail .dt').inner_text())
            self.assertEqual(page.evaluate('scrollY'), before)
        self.assertEqual(page.get_attribute('#detail', 'aria-live'), 'polite')
        page.focus('#zoom')
        page.keyboard.press('ArrowRight')
        self.assertEqual(page.inner_text('#zoom-out'), '2.25×')

    def test_entries_of_hidden_groups_are_skipped(self):
        page = self.open()
        page.get_by_role('button', name='Aegean', exact=True).first.press('Enter')
        names = []
        for _ in range(3):
            page.keyboard.press('Tab')
            names.append(page.evaluate(FOCUS)['name'])
        self.assertEqual(names[:2], ['Linear A, 1800 BCE, Aegean', 'Linear B, 1450 BCE, Aegean'])


class Links(unittest.TestCase):
    def test_well_formed(self):
        with open(os.path.join(ROOT, 'index.html'), encoding='utf-8') as f:
            self.assertEqual(check_links.badly_formed(check_links.links(f.read())), [])

    def test_the_check_itself(self):
        html = '''<a href="https://example.com/a">a</a> <a href="#detail">b</a> <p id="detail"></p>
                  {r:'See https://example.org/b_(c), 2001'} <a href="http//broken">c</a> <a href="">d</a>
                  <a href="#nowhere">e</a> <a href="https://exa mple.com">f</a> <svg xmlns="http://www.w3.org/2000/svg">'''
        found = check_links.links(html)
        self.assertEqual([u for u in found if u not in check_links.badly_formed(found)], ['https://example.com/a', '#detail', 'https://example.org/b_(c)'])


if __name__ == '__main__':
    unittest.main()
