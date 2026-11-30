"""AI Study Hub in a real browser (owner's choice; ai.js, ai_hub.css): the flashcard deck's top progress
bar, 3D flip and Hard / Good / Mastered buttons, and the quiz's finish card with its score ring,
breakdown pills and share button. Real templates and static files, synthetic results, no network."""
import os
import re
import unittest

import test_ai_browser as ai
import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from playwright.sync_api import sync_playwright

OUTPUT = redesign.OUTPUT
TYPES = {'.css': 'text/css', '.js': 'text/javascript', '.svg': 'image/svg+xml'}


class AiHubBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def page(self, tool, data, scheme='light', width=1280, motion='reduce'):
        # The fixture inlines site.js, which then cannot load share.js next to it: add it directly.
        html = ai.html_for(tool, data, scheme).replace('</body>', '<script type="module" src="/static/student_web/share.js"></script></body>')
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion=motion, color_scheme=scheme)
        self.addCleanup(context.close)
        context.set_default_timeout(8000)

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+(?:/[a-z0-9_-]+)?\.(?:css|js|svg))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                return route.fulfill(status=200 if file.is_file() else 404, content_type=TYPES[file.suffix],
                                     body=file.read_bytes() if file.is_file() else b'')
            return route.fulfill(status=200, content_type='text/html', body=html)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/ai-results/synthetic/')
        page.wait_for_load_state('networkidle')
        return page

    def test_deck_has_a_top_progress_bar_and_hard_good_mastered_buttons(self):
        page = self.page('flashcards', ai.CARDS)
        bar = page.get_by_role('progressbar', name='Card')
        self.assertEqual((bar.get_attribute('aria-valuenow'), bar.get_attribute('aria-valuemax')), ('1', '5'))
        self.assertLess(bar.bounding_box()['y'], page.locator('.ai-flip').bounding_box()['y'])  # at the top
        rates = page.locator('.ai-rate')
        self.assertEqual([rates.nth(i).inner_text().split('\n')[0] for i in range(3)], ['Hard', 'Good', 'Mastered'])
        page.get_by_role('button', name='Hard').click()
        page.get_by_role('button', name='Good').click()
        page.get_by_role('button', name='Mastered').click()
        self.assertEqual(page.locator('.ai-piles').inner_text(), 'Known 1 · Review again 1 · Good 1')
        self.assertEqual(bar.get_attribute('aria-valuenow'), '4')
        # Rating a card again moves it to the new pile (one pile per card).
        page.get_by_role('button', name='Previous').click()
        page.get_by_role('button', name='Hard').click()
        self.assertEqual(page.locator('.ai-piles').inner_text(), 'Known 0 · Review again 2 · Good 1')
        colours = [page.locator(f'.ai-rate.is-{tone}').evaluate('e => getComputedStyle(e).backgroundColor')
                   for tone in ('hard', 'good', 'mastered')]
        self.assertEqual(len(set(colours)), 3)  # rose, amber and emerald

    def test_cards_turn_in_3d_with_a_smooth_transition(self):
        page = self.page('flashcards', ai.CARDS, motion='no-preference')
        inner = page.locator('.ai-flip-inner')
        self.assertEqual(inner.evaluate('e => getComputedStyle(e).transformStyle'), 'preserve-3d')
        self.assertIn('0.7s', inner.evaluate('e => getComputedStyle(e).transitionDuration'))
        self.assertEqual(page.locator('.ai-flip').evaluate('e => getComputedStyle(e).perspective'), '1400px')
        page.locator('.ai-flip').click()
        self.assertEqual(page.locator('.ai-flip').get_attribute('aria-pressed'), 'true')

    def test_finished_quiz_shows_the_score_ring_breakdown_and_share_button(self):
        for scheme in ('light', 'dark'):
            for width in (390, 1280):
                with self.subTest(scheme=scheme, width=width):
                    page = self.page('quiz', ai.QUIZ, scheme=scheme, width=width)
                    questions = page.locator('.ai-question')
                    for index in range(5):  # the first two wrong, the rest right
                        correct = index % 4
                        questions.nth(index).locator('.ai-option').nth((correct + 1) % 4 if index < 2 else correct).click()
                    page.wait_for_selector('.ai-final:not([hidden])')
                    ring = page.get_by_role('img', name='3 of 5 correct')
                    self.assertEqual(ring.evaluate("e => e.style.getPropertyValue('--p')"), '60')
                    self.assertIn('3 / 5', ring.inner_text())
                    pills = page.locator('.ai-pills li')
                    self.assertEqual([pills.nth(i).inner_text() for i in range(3)],
                                     ['Correct 3', 'Needs Review 2', 'Saved to Mistake Bank 0'])
                    share = page.get_by_role('button', name=re.compile('Share my score'))
                    share.wait_for()
                    self.assertGreaterEqual(share.bounding_box()['height'], 40)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    page.wait_for_function('document.getAnimations().every(a => a.playState !== "running")')
                    for selector in ('.ai-ring strong', '.ai-pills .is-right', '.ai-pills .is-review', '.ai-pills .is-saved'):
                        pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(selector))
                        self.assertGreaterEqual(redesign.contrast(pair), 4.5, (scheme, selector, pair))
                    if OUTPUT:
                        page.locator('.ai-final').screenshot(path=str(OUTPUT / f'quiz-final-{scheme}-{width}.png'))

    def test_rate_buttons_are_readable_in_both_modes(self):
        for scheme in ('light', 'dark'):
            with self.subTest(scheme=scheme):
                page = self.page('flashcards', ai.CARDS, scheme=scheme, width=390)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 390)
                for tone in ('hard', 'good', 'mastered'):
                    for part in ('strong', 'span'):
                        pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(f'.ai-rate.is-{tone} {part}'))
                        self.assertGreaterEqual(redesign.contrast(pair), 4.5, (scheme, tone, part, pair))
                    self.assertGreaterEqual(page.locator(f'.ai-rate.is-{tone}').bounding_box()['height'], 44)
                if OUTPUT:
                    page.screenshot(path=str(OUTPUT / f'flashcards-{scheme}.png'), full_page=True)


if __name__ == '__main__':
    unittest.main()
