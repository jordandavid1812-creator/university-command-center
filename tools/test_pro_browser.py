"""UniCommand Pro waitlist page in a real browser (owner's choice): phones never scroll sideways, the
join button is full width on phones, and the text is readable in light and dark, both before and after
joining. Real templates and static files, synthetic data, no network."""
import os
import re
import sys
from datetime import datetime, timezone
import unittest

import test_class_bands_browser as bands
import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from playwright.sync_api import sync_playwright


def page_html(joined, signed_in=True):
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    context = bands.context_for('/pro/', None)
    context.update(joined=datetime(2026, 11, 30, tzinfo=timezone.utc) if joined else None, price='₦3,500',
                   founding_price='₦2,500', founding_members=100, free_ai=10,
                   signed_in=signed_in)
    return render_to_string('student_web/pro.html', context)


class ProBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {False: page_html(False), True: page_html(True), 'visitor': page_html(False, signed_in=False)}
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, joined=False, width=1280, scheme='light'):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce', color_scheme=scheme)
        self.addCleanup(context.close)
        context.set_default_timeout(15000)
        html = self.pages[joined]

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+\.(?:css|js))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                return route.fulfill(status=200 if file.is_file() else 404, content_type=redesign.TYPES[file.suffix],
                                     body=file.read_text() if file.is_file() else '')
            if path.startswith('/static/') or path.startswith('/profile/photo'):
                return route.fulfill(status=404, body='')
            return route.fulfill(status=200, content_type='text/html', body=html)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/pro/')
        page.wait_for_load_state('networkidle')
        return page

    def test_phones_never_scroll_sideways_and_text_is_readable(self):
        for joined in (False, True, 'visitor'):
            for scheme in ('light', 'dark'):
                for width in (320, 390, 1280):
                    with self.subTest(joined=joined, scheme=scheme, width=width):
                        page = self.open(joined, width, scheme)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                        # The whole table is visible: its right edge stays inside its panel.
                        edges = page.locator('.pro-compare').evaluate(
                            "t => [t.getBoundingClientRect().right, t.closest('.panel').getBoundingClientRect().right]")
                        self.assertLessEqual(edges[0], edges[1], (joined, scheme, width))
                        for selector in ('.pro-amount strong', '.pro-founding', '.pro-compare tbody th', '.pro-compare td', '.pro-join .muted, .pro-status'):
                            pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(selector).first)
                            self.assertGreaterEqual(redesign.contrast(pair), 4.5, (joined, scheme, width, selector, pair))

    def test_on_laptops_the_features_are_cards_and_no_text_spills_out(self):
        for width in (1024, 1280, 1366, 1920):
            with self.subTest(width=width):
                page = self.open(width=width)
                columns = page.evaluate("getComputedStyle(document.querySelector('.pro-compare tbody')).gridTemplateColumns")
                self.assertGreaterEqual(len(columns.split()), 2, (width, columns))  # at least two cards per row
                spilled = page.evaluate("""() => [...document.querySelectorAll('.pro-compare tbody th, .pro-compare tbody td')]
                    .filter(cell => { const card = cell.closest('tr').getBoundingClientRect(), box = cell.getBoundingClientRect();
                                      return cell.scrollWidth > cell.clientWidth + 1 || box.right > card.right + 1; }).length""")
                self.assertEqual(spilled, 0, width)

    def test_the_join_button_is_easy_to_tap_on_phones(self):
        page = self.open(width=390)
        box = page.get_by_role('button', name='Join the waitlist').bounding_box()
        self.assertGreaterEqual(box['height'], 44)
        inner = page.locator('.pro-join').evaluate(
            "e => e.clientWidth - parseFloat(getComputedStyle(e).paddingLeft) - parseFloat(getComputedStyle(e).paddingRight)")
        self.assertAlmostEqual(box['width'], inner, delta=1)  # full width of its box
        joined = self.open(joined=True, width=390)
        self.assertTrue(joined.get_by_role('button', name='Leave the waitlist').is_visible())
        self.assertIn("You're on the waitlist", joined.locator('.pro-status').inner_text())
        visitor = self.open(joined='visitor', width=390)
        for name in ('Sign up free to join', 'Log in to join'):
            link = visitor.get_by_role('link', name=name)
            self.assertGreaterEqual(link.bounding_box()['height'], 44)
            self.assertTrue(link.get_attribute('href').endswith('?then=pro'))


if __name__ == '__main__':
    unittest.main()
