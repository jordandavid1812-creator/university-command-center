"""Dancing dots (owner's choice; frontend/src/busy.ts): a pressed submit button shows three bouncing dots
instead of the word "Working…", keeps its size and colour, still says "Working…" to screen readers, and
the dots stand still with reduced motion. Icon-only buttons keep their icon. Synthetic values, no network."""
import os
import re
import unittest

import test_password_eye_browser as eye
import test_redesign_browser as redesign
from playwright.sync_api import sync_playwright

# Keep the page: the form is marked busy as usual, then the real navigation is cancelled.
HOLD = "window.addEventListener('submit', (event) => event.preventDefault())"


class BusyDotsBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = eye.page_html()
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, motion='no-preference'):
        context = self.browser.new_context(viewport={'width': 390, 'height': 900}, reduced_motion=motion)
        self.addCleanup(context.close)
        context.set_default_timeout(15000)

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+\.(?:css|js))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                return route.fulfill(status=200 if file.is_file() else 404, content_type=redesign.TYPES[file.suffix],
                                     body=file.read_text() if file.is_file() else '')
            return route.fulfill(status=200, content_type='text/html', body=self.html)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/accounts/register/')
        page.wait_for_load_state('networkidle')
        page.evaluate(HOLD)
        return page

    def press(self, page):
        button = page.locator('form.auth-form button[type="submit"], form button[type="submit"]').last
        before = button.bounding_box()
        button.evaluate('b => { b.form.noValidate = true; b.form.requestSubmit(b); }')
        page.wait_for_selector('.is-busy .busy-dots')
        return button, before

    def test_a_pressed_button_shows_three_dancing_dots_not_the_word(self):
        page = self.open()
        button, before = self.press(page)
        self.assertEqual(button.locator('.busy-dots i').count(), 3)
        self.assertEqual(button.inner_text(), 'Working…')  # still said to screen readers
        self.assertEqual(button.locator('.busy-dots').get_attribute('aria-hidden'), 'true')
        self.assertEqual(button.evaluate('b => getComputedStyle(b).webkitTextFillColor'), 'rgba(0, 0, 0, 0)')
        after = button.bounding_box()
        self.assertAlmostEqual(after['width'], before['width'], delta=1)  # the button keeps its size
        self.assertAlmostEqual(after['height'], before['height'], delta=1)
        dot = button.locator('.busy-dots i').first
        self.assertNotEqual(dot.evaluate('d => getComputedStyle(d).backgroundColor'), 'rgba(0, 0, 0, 0)')
        self.assertEqual(dot.evaluate('d => getComputedStyle(d).animationName'), 'busy-dot')
        box = dot.bounding_box()
        self.assertGreaterEqual(box['x'], after['x'])
        self.assertLessEqual(box['x'] + box['width'], after['x'] + after['width'])

    def test_with_reduced_motion_the_dots_stay_still(self):
        page = self.open('reduce')
        button, _ = self.press(page)
        self.assertEqual(button.locator('.busy-dots i').first.evaluate('d => getComputedStyle(d).animationName'), 'none')

    def test_coming_back_restores_the_button(self):
        page = self.open()
        button, _ = self.press(page)
        page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow', {persisted: true}))")
        self.assertEqual(button.locator('.busy-dots').count(), 0)
        self.assertFalse(button.evaluate("b => b.classList.contains('is-busy')"))
        self.assertNotEqual(button.inner_text(), 'Working…')


if __name__ == '__main__':
    unittest.main()
