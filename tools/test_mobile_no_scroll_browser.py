"""Phones never scroll sideways (owner's choice): from 320px to 767px the courses, semesters and GPA overview
pages fit the screen, tables marked .stack become labelled cards with every value visible, and the class
ladder shows every band name in full. At 768px and wider the tables are normal tables again.
Real templates and static files, synthetic data, no network."""
from decimal import Decimal
import os
import re
import sys
from types import SimpleNamespace as NS
import unittest
import uuid

import test_class_bands_browser as bands
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from playwright.sync_api import sync_playwright

PHONES = (320, 360, 390, 767)

# For each td[data-label]: the column header it sits under (colspans counted), its box and whether it is shown.
CELLS = """() => [...document.querySelectorAll('table.stack td[data-label]')].map(td => {
  let column = 0;
  for (const cell of td.parentElement.children) { if (cell === td) break; column += cell.colSpan; }
  let header = '', at = 0;
  for (const th of td.closest('table').querySelectorAll('thead th')) { if (at === column) header = th.textContent.trim(); at += th.colSpan; }
  const box = td.getBoundingClientRect();
  return {label: td.dataset.label, header, foot: !!td.closest('tfoot'), left: box.left, right: box.right, shown: box.width > 0 && box.height > 0};
})"""

SCROLLERS = """() => [...document.querySelectorAll('main *')].filter(e => {
  const s = getComputedStyle(e);
  return ['auto', 'scroll'].includes(s.overflowX) && e.scrollWidth > e.clientWidth + 1;
}).map(e => e.className || e.tagName)"""


def courses_html():
    from student_web.forms import CourseFilter
    from student_web.views import semester_tabs
    context = bands.context_for('/courses/', None)
    semesters = [NS(pk=uuid.UUID(int=n), label=f'Synthetic semester with a long name {n}', display_order=n) for n in range(1, 9)]
    items = [NS(pk=uuid.UUID(int=100 + n), original_code=f'SYNLONGCODE{n}', normalized_code=f'SYNLONGCODE{n}',
                name='Synthetic course with a very long title that has to wrap on a phone', semester=semesters[0],
                credit_units=Decimal('3.5'), actual_grade=grade) for n, grade in enumerate(('A', None, 'F'))]
    context.update(page=NS(items=items, number=1, pages=1, total=3, has_previous=False, has_next=False),
                   filter=CourseFilter(semesters=semesters), all_semesters=True, tabs=semester_tabs(semesters, ''))
    return render_to_string('student_web/courses.html', context)


def semesters_html():
    context = bands.context_for('/semesters/', None)
    items = [NS(pk=uuid.UUID(int=n), label=f'Synthetic semester {n}', display_order=n) for n in range(1, 3)]
    context.update(page=NS(items=items, number=1, pages=1, total=2, has_previous=False, has_next=False))
    return render_to_string('student_web/semesters.html', context)


PAGES = {'courses': courses_html, 'semesters': semesters_html,
         'overview': lambda: bands.overview_html(grades=[['A', 'B', None], ['C', None, 'B']])}


class MobileNoScrollBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(redesign.ROOT / 'server'))
        cls.html = {name: build() for name, build in PAGES.items()}
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, name, width, scheme='light'):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, reduced_motion='reduce', color_scheme=scheme)
        self.addCleanup(context.close)
        context.set_default_timeout(15000)

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+\.(?:css|js))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                return route.fulfill(status=200 if file.is_file() else 404, content_type=redesign.TYPES[file.suffix],
                                     body=file.read_text() if file.is_file() else '')
            return route.fulfill(status=200, content_type='text/html', body=self.html[name])
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/page/')
        page.wait_for_load_state('networkidle')
        return page

    def test_phones_fit_every_value_in_labelled_cards_without_sideways_scrolling(self):
        for name in PAGES:
            for width in PHONES:
                for scheme in ('light', 'dark') if width == 360 else ('light',):
                    with self.subTest(page=name, width=width, scheme=scheme):
                        page = self.open(name, width, scheme)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                        self.assertEqual(page.evaluate(SCROLLERS), [])
                        cells = page.evaluate(CELLS)
                        self.assertTrue(cells)
                        for cell in cells:
                            self.assertTrue(cell['shown'], cell)
                            self.assertGreaterEqual(cell['left'], 0, cell)
                            self.assertLessEqual(cell['right'], width, cell)
                            if not cell['foot']:  # a total row names what it sums, e.g. GPA
                                self.assertTrue(cell['header'].startswith(cell['label']), cell)
                        tables = page.locator('table.stack')
                        for index in range(tables.count()):
                            table = tables.nth(index)
                            self.assertEqual(table.evaluate('e => getComputedStyle(e).display'), 'block')
                            # Header cells stay for screen readers; the region stays focusable.
                            self.assertEqual(table.locator('thead th').first.evaluate('e => getComputedStyle(e).display'), 'block')
                            self.assertEqual(table.evaluate('e => e.closest(".table-scroll").tabIndex'), 0)
                        self.assertFalse(page.locator('.table-hint').first.is_visible() if page.locator('.table-hint').count() else False)

    def test_cells_with_pinned_markup_are_labelled_from_their_table(self):
        labels = {'overview': {'.grade-table td': '"Grade points"', '.working-table tbody td:nth-of-type(4)': '"Quality points"'},
                  'courses': {'.course-table td.course-title': '"Title"'}}
        for name, cells in labels.items():
            page = self.open(name, 360)
            for selector, label in cells.items():
                with self.subTest(selector=selector):
                    cell = page.locator(selector).first
                    self.assertEqual(cell.evaluate('e => getComputedStyle(e, "::before").content'), label)
                    box = cell.bounding_box()
                    self.assertLessEqual(box['x'] + box['width'], 360)

    def test_the_class_ladder_shows_every_band_name_in_full_on_phones(self):
        for width in PHONES:
            with self.subTest(width=width):
                page = self.open('overview', width)
                rows = page.locator('.milestone-track tbody th')
                self.assertEqual(rows.count(), 5)
                for index in range(5):
                    box = rows.nth(index).bounding_box()
                    self.assertGreaterEqual(box['x'], 0)
                    self.assertLessEqual(box['x'] + box['width'], width)
                    self.assertLessEqual(rows.nth(index).evaluate('e => e.scrollWidth - e.clientWidth'), 0)
                text = page.locator('.milestone-track').inner_text()
                for band in ('First Class', 'Second Class Upper', 'Second Class Lower', 'Third Class', 'Pass'):
                    self.assertIn(band, text)

    def test_semester_tabs_wrap_instead_of_scrolling(self):
        page = self.open('courses', 360)
        tabs = page.locator('.semester-tabs')
        self.assertLessEqual(tabs.evaluate('e => e.scrollWidth - e.clientWidth'), 0)
        last = page.locator('.semester-tabs li').last.bounding_box()
        self.assertLessEqual(last['x'] + last['width'], 360)

    def test_wide_screens_keep_the_classic_tables(self):
        for name in PAGES:
            with self.subTest(page=name):
                page = self.open(name, 1024)
                table = page.locator('table.stack').first
                self.assertEqual(table.evaluate('e => getComputedStyle(e).display'), 'table')
                self.assertTrue(table.locator('thead th').first.is_visible())
                self.assertEqual(table.locator('td[data-label]').first.evaluate(
                    'e => getComputedStyle(e, "::before").content'), 'none')


if __name__ == '__main__':
    unittest.main()
