"""GPA Predictor in a real browser (owner's choice; frontend/src/command.ts): tapping grade pills for
ungraded courses moves the sticky live simulated CGPA next to the saved CGPA and says when it reaches
a higher class. Real templates and static files, synthetic data, no network, nothing saved."""
from decimal import Decimal
import json
import os
import re
import sys
import unittest
import uuid
from types import SimpleNamespace as NS

import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve
from playwright.sync_api import sync_playwright

SAVED = (Decimal('26'), Decimal('6'))  # 26 points over 6 units: CGPA 4.33, Second Class Upper


def page_html():
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    from academic_logic import CLASS_NAMES, DEFAULT_CLASS_BANDS
    from grading_policy import LEGACY_POLICY
    from student_web.forms import PredictorForm
    from student_web.views import semester_tabs
    request = RequestFactory().get('/predictor/')
    request.resolver_match = resolve('/predictor/')
    request.student_identity = object()  # Static presentation marker, never a web capability.
    request.user = NS(username='Synthetic preview')
    with override_settings(STUDENT_WEBSITE_ENABLED=True):
        context = foundation.navigation(request)
    semester = NS(pk=uuid.UUID(int=1), label='Synthetic semester')
    courses = [NS(pk=uuid.UUID(int=10 + n), normalized_code=code, name='Synthetic course', credit_units=Decimal(units),
                  actual_grade=grade, semester_id=semester.pk)
               for n, (code, units, grade) in enumerate((('OPEN-1', 3, None), ('OPEN-2', 3, None), ('DONE-1', 6, 'B')))]
    form = PredictorForm(courses=courses, policy=LEGACY_POLICY)
    rows = sorted(({'course': c, 'field': form['grade_' + c.pk.hex], 'graded': bool(c.actual_grade)} for c in courses),
                  key=lambda row: row['graded'])
    live = {'points': float(SAVED[0]), 'units': float(SAVED[1]), 'max': 5.0,
            'grades': {k: float(v) for k, v in LEGACY_POLICY.grade_points.items()},
            'bands': [{'name': n, 'low': float(low)} for n, low in zip(CLASS_NAMES, DEFAULT_CLASS_BANDS)],
            'courses': {c.pk.hex: float(c.credit_units) for c in courses if not c.actual_grade}}
    context.update(request=request, csrf_token='synthetic-token', messages=[], form=form, rows=rows, live=live,
                   available=courses, result=None, note='', filter=NS(errors=None), saved_cgpa=SAVED[0] / SAVED[1],
                   tabs=semester_tabs([semester], ''), scale={'max': '5.00'})
    return render_to_string('student_web/predictor.html', context)


class GradesBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = page_html()
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, width=1280, scheme='light', script=True):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce',
                                           color_scheme=scheme, java_script_enabled=script)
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
        page.goto('http://localhost/predictor/')
        page.wait_for_load_state('networkidle')
        return page

    def pick(self, page, code, grade):
        page.get_by_role('group', name=code).get_by_role('radio', name=grade, exact=True).check()

    def test_pills_move_the_live_cgpa_and_a_higher_class_is_highlighted(self):
        page = self.open()
        bar, sim, status = page.locator('[data-live-bar]'), page.locator('[data-live-sim]'), page.locator('[data-live-class]')
        self.assertTrue(bar.is_visible())
        self.assertEqual(sim.inner_text(), '4.33')
        self.assertEqual(page.locator('.live-saved strong').inner_text(), '4.33')
        self.assertEqual(status.inner_text(), 'Tap a grade above to see your CGPA move.')
        self.pick(page, 'OPEN-1', 'A')
        self.assertEqual(sim.inner_text(), '4.56')  # (26 + 15) / 9
        self.assertEqual(status.inner_text(), 'Up to First Class!')
        self.assertIn('is-up', bar.get_attribute('class'))
        self.pick(page, 'OPEN-2', 'F')
        self.assertEqual(sim.inner_text(), '3.42')  # (26 + 15 + 0) / 12
        self.assertEqual(status.inner_text(), 'Down to Second Class Lower')
        self.assertNotIn('is-up', bar.get_attribute('class'))
        self.pick(page, 'OPEN-2', 'Skip')
        self.pick(page, 'OPEN-1', 'Skip')
        self.assertEqual(sim.inner_text(), '4.33')
        # A graded course's pick never moves the live CGPA (it only changes the selected-courses result).
        page.locator('details.predict-group summary').click()
        self.pick(page, 'DONE-1', 'F')
        self.assertEqual(sim.inner_text(), '4.33')

    def test_keyboard_moves_through_the_pills(self):
        page = self.open()
        page.get_by_role('group', name='OPEN-1').get_by_role('radio', name='Skip').focus()
        page.keyboard.press('ArrowRight')
        self.assertEqual(page.locator('[data-live-sim]').inner_text(), '4.56')  # A selected with the arrow key
        self.assertTrue(page.get_by_role('group', name='OPEN-1').get_by_role('radio', name='A', exact=True).is_checked())

    def test_without_javascript_the_bar_stays_hidden_and_the_form_still_posts(self):
        page = self.open(script=False)
        self.assertFalse(page.locator('[data-live-bar]').is_visible())
        self.assertTrue(page.get_by_role('button', name='Calculate prediction').is_visible())
        self.assertTrue(page.get_by_role('group', name='OPEN-1').get_by_role('radio', name='Skip').is_checked())

    def test_bar_text_is_readable_and_phones_never_scroll_sideways(self):
        for scheme in ('light', 'dark'):
            for width in (320, 1280):
                with self.subTest(scheme=scheme, width=width):
                    page = self.open(width=width, scheme=scheme)
                    self.pick(page, 'OPEN-1', 'A')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    for selector in ('.live-sim strong', '.live-figures span', '.live-saved strong', '.live-class',
                                     '.grade-choice input:checked + span', '.predict-note'):
                        pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(selector).first)
                        self.assertGreaterEqual(redesign.contrast(pair), 4.5, (scheme, selector, pair))
                    self.assertGreaterEqual(page.locator('.grade-choice span').first.bounding_box()['height'], 44)


if __name__ == '__main__':
    unittest.main()
