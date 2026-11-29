"""Share-card look (owner's choice; frontend/src/share.ts): the saved 1080x1920 picture has the deep-emerald
gradient (#064E3B to #022C22), a bright big number that stays inside the picture, a frosted panel and the
unicommand.com.ng watermark at the bottom. Drawn on a 540x960 grid at 2x. Synthetic numbers, no network."""
import base64
import os
import re
import unittest

import test_redesign_browser as redesign
from playwright.sync_api import sync_playwright

PAGE = """<!doctype html><html><head><meta charset="utf-8"></head><body>
<button type="button" hidden data-share-card="cgpa" data-share-value="4.67" data-share-max="5.00">Share my CGPA</button>
<button type="button" hidden data-share-card="streak" data-share-value="14" data-share-best="21">Share my streak</button>
<button type="button" hidden data-share-card="quiz" data-share-value="8" data-share-total="10">Share my score</button>
<script type="module" src="/static/student_web/share.js"></script></body></html>"""

# Reads picture pixels in the browser: [r, g, b] at each picture point.
PIXELS = """async ([data, points]) => {
  const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
  const bitmap = await createImageBitmap(new Blob([bytes], {type: 'image/png'}));
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
  const context = canvas.getContext('2d');
  context.drawImage(bitmap, 0, 0);
  return points.map(([x, y]) => Array.from(context.getImageData(x, y, 1, 1).data.slice(0, 3)));
}"""

# The brightest pixel in a column band of rows: is any text drawn there?
BRIGHTEST = """async ([data, x0, x1, y0, y1]) => {
  const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
  const bitmap = await createImageBitmap(new Blob([bytes], {type: 'image/png'}));
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
  const context = canvas.getContext('2d');
  context.drawImage(bitmap, 0, 0);
  const pixels = context.getImageData(x0, y0, x1 - x0, y1 - y0).data;
  let best = 0;
  for (let i = 0; i < pixels.length; i += 4) best = Math.max(best, pixels[i] + pixels[i + 1] + pixels[i + 2]);
  return best;
}"""


def close(colour, hex_colour, tolerance=18):
    target = [int(hex_colour[i:i + 2], 16) for i in (1, 3, 5)]
    return all(abs(a - b) <= tolerance for a, b in zip(colour, target))


class ShareCardLookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))
        context = cls.browser.new_context(viewport={'width': 412, 'height': 900}, accept_downloads=True)
        context.set_default_timeout(20000)

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            match = re.fullmatch(r'/static/student_web/([a-z_-]+\.js)', path)
            if match:
                file = redesign.STATIC_DIRS['student_web'] / match.group(1)
                return route.fulfill(status=200, content_type='text/javascript', body=file.read_text())
            return route.fulfill(status=200, content_type='text/html', body=PAGE)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        page.goto('http://localhost/')
        cls.pictures = {}
        for name in ('CGPA', 'streak', 'score'):
            with page.expect_download() as download:
                page.get_by_role('button', name=f'Share my {name}').click()
            with open(download.value.path(), 'rb') as file:
                cls.pictures[name] = base64.b64encode(file.read()).decode()
        cls.page = page

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def test_the_background_runs_from_deep_emerald_to_darker_emerald(self):
        for name, data in self.pictures.items():
            with self.subTest(card=name):
                top_left, bottom_right = self.page.evaluate(PIXELS, [data, [[2, 2], [1077, 1917]]])
                self.assertTrue(close(top_left, '#064E3B'), top_left)
                self.assertTrue(close(bottom_right, '#022C22'), bottom_right)

    def test_the_big_number_is_bright_and_never_runs_off_the_picture(self):
        for name, data in self.pictures.items():
            with self.subTest(card=name):
                # The hero row (design y 230-360 at 2x) has white text, and the outer 40px of each side stays clear.
                self.assertGreater(self.page.evaluate(BRIGHTEST, [data, 80, 1000, 460, 720]), 740)
                for x0, x1 in ((0, 40), (1040, 1080)):
                    self.assertLess(self.page.evaluate(BRIGHTEST, [data, x0, x1, 460, 720]), 400)

    def test_the_watermark_and_frosted_panel_are_drawn(self):
        for name, data in self.pictures.items():
            with self.subTest(card=name):
                self.assertGreater(self.page.evaluate(BRIGHTEST, [data, 380, 700, 1830, 1870]), 450)  # unicommand.com.ng
                panel, outside = self.page.evaluate(PIXELS, [data, [[540, 1400], [540, 1080]]])
                self.assertGreater(sum(panel), sum(outside))  # the glass panel is lighter than the background


if __name__ == '__main__':
    unittest.main()
