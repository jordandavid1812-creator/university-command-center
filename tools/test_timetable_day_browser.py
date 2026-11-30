"""Timetable day view in a real browser (owner's choice; frontend/src/command.ts): the day strip and the
Day View | Week Grid toggle switch in place (and are plain links without JavaScript), cards and free
study windows are readable in light and dark, and phones never scroll sideways. Synthetic classes only."""
from datetime import date, time
import os
import re
import sys
from types import SimpleNamespace as NS
import unittest
import uuid

import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve
from playwright.sync_api import sync_playwright

WEDNESDAY = date(2026, 11, 18)
DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
KINDS = {'lecture': 'Lecture', 'study': 'Study block'}


def page_html(view='day'):
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    from student_web.data import timetable_days, week_view
    request = RequestFactory().get('/timetable/')
    request.resolver_match = resolve('/timetable/')
    request.student_identity = object()  # Static presentation marker, never a web capability.
    request.user = NS(username='Synthetic preview')
    with override_settings(STUDENT_WEBSITE_ENABLED=True):
        context = foundation.navigation(request)
    course = NS(normalized_code='GST121', name='Use of English and communication skills')
    rows = [NS(pk=uuid.UUID(int=n + 1), weekday=day, start_time=time(*start), end_time=time(*end), course=course, kind=kind,
               venue=venue, get_kind_display=lambda kind=kind: KINDS[kind])
            for n, (day, start, end, kind, venue) in enumerate(((2, (10, 0), (12, 0), 'lecture', 'Lecture Theatre 2'),
                                                                (2, (13, 0), (15, 0), 'study', 'Library'),
                                                                (4, (8, 0), (10, 0), 'lecture', 'Room 5')))]
    days, clashes = timetable_days(rows)
    context.update(request=request, csrf_token='synthetic', messages=[], days=days, clashes=clashes, today=2,
                   has_classes=True, view=view, selected_day=2, week=week_view(days, WEDNESDAY, 2, []))
    return render_to_string('student_web/timetable.html', context)


class TimetableDayBrowserTests(unittest.TestCase):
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
        page.goto('http://localhost/timetable/')
        page.wait_for_load_state('networkidle')
        return page

    def test_the_day_strip_and_toggle_switch_in_place_and_keep_the_address(self):
        page = self.open()
        self.assertTrue(page.locator('#day-2').is_visible())
        self.assertFalse(page.locator('[data-week-grid]').is_visible())
        page.evaluate('window.ucc_marker = 1')  # gone if the page reloads
        page.get_by_role('link', name=re.compile('Friday')).click()
        self.assertTrue(page.locator('#day-4').is_visible())
        self.assertFalse(page.locator('#day-2').is_visible())
        self.assertIn('Room: Room 5', page.locator('#day-4').inner_text())
        self.assertTrue(page.url.endswith('?view=day&day=4'))
        self.assertIn('(selected)', page.locator('[data-tt-day="4"] .sr-only').inner_text())
        self.assertNotIn('(selected)', page.locator('[data-tt-day="2"] .sr-only').inner_text())
        page.get_by_role('link', name='Week Grid').click()
        self.assertTrue(page.locator('[data-week-grid]').is_visible())
        self.assertFalse(page.locator('[data-day-view]').is_visible())
        self.assertTrue(page.url.endswith('?view=week'))
        page.get_by_role('link', name=re.compile('Day View')).click()
        self.assertTrue(page.locator('#day-4').is_visible())  # back to the day you chose
        self.assertEqual(page.evaluate('window.ucc_marker'), 1)  # no reloads

    def test_without_javascript_the_strip_and_toggle_are_links(self):
        page = self.open(script=False)
        self.assertEqual(page.locator('[data-tt-day="4"]').get_attribute('href'), '?view=day&day=4')
        self.assertEqual(page.get_by_role('link', name='Week Grid').get_attribute('href'), '?view=week')
        self.assertTrue(page.locator('#day-2').is_visible())
        schedule = page.locator('#day-2 a.tl-schedule').first
        self.assertEqual(schedule.get_attribute('href'), '/timetable/new/?weekday=2&start_time=08:00&end_time=10:00&kind=study')

    def test_cards_and_free_windows_are_readable_and_phones_never_scroll_sideways(self):
        for scheme in ('light', 'dark'):
            for width in (320, 1280):
                with self.subTest(scheme=scheme, width=width):
                    page = self.open(width=width, scheme=scheme)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    for selector in ('#day-2 .tl-class .tl-code', '#day-2 .tl-study .tl-name', '#day-2 .tl-study .tl-kind',
                                     '#day-2 .tl-meta', '#day-2 .tl-free-title strong', '#day-2 .tl-time time',
                                     '.day-strip a.is-active', '.tt-toggle a.is-active'):
                        pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(selector).first)
                        self.assertGreaterEqual(redesign.contrast(pair), 4.5, (scheme, width, selector, pair))
                    for selector in ('.day-strip a', '#day-2 a.tl-schedule', '#day-2 .tl-actions a'):
                        self.assertGreaterEqual(page.locator(selector).first.bounding_box()['height'], 40, selector)


if __name__ == '__main__':
    unittest.main()
