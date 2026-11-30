"""Display switch in a real browser (owner's choice; frontend/src/theme.ts): pressing System, Light or Dark
in the top bar changes the page at once with no reload, marks the pressed button on every switch, and
saves the choice in the background (POST with X-UCC-Fetch: 1). If saving fails the page goes back.
Nothing covers the buttons. Real templates and static files, synthetic data, no network."""
import os
import re
import sys
from types import SimpleNamespace as NS
import unittest
from urllib.parse import parse_qs

import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve
from playwright.sync_api import sync_playwright

LIGHT_BG = 'rgb(246, 249, 247)'


def fields(body):
    """Form fields of a multipart (FormData) or ordinary form body, as {name: [values]}."""
    if body and 'Content-Disposition' not in body:
        return parse_qs(body)
    found = {}
    for name, value in re.findall(r'name="([^"]+)"\r\n\r\n([^\r]*)', body or ''):
        found.setdefault(name, []).append(value)
    return found
DARK_BG = 'rgb(11, 16, 14)'


def page_html(theme=None):
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    request = RequestFactory().get('/timetable/')
    if theme:
        request.COOKIES['ucc_display'] = theme
    request.resolver_match = resolve('/timetable/')
    request.student_identity = object()  # Static presentation marker, never a web capability.
    request.user = NS(username='Synthetic preview with a rather long name')
    with override_settings(STUDENT_WEBSITE_ENABLED=True):
        context = foundation.navigation(request)
    context.update(request=request, csrf_token='synthetic-token', messages=[], days=[], clashes=0, today=0,
                   has_classes=False, view='day', selected_day=0, week=None)
    return render_to_string('student_web/timetable.html', context)


class ThemeSwitchBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = {None: page_html(), 'light': page_html('light')}
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, theme=None, save_status=204, width=1280, script=True, block=None):
        context = self.browser.new_context(viewport={'width': width, 'height': 800}, reduced_motion='reduce',
                                           color_scheme='light', java_script_enabled=script)
        self.addCleanup(context.close)
        context.set_default_timeout(15000)
        saves, documents = [], []

        def respond(route):
            request = route.request
            path = request.url.split('localhost', 1)[1].split('?')[0]
            if path == '/settings/display/':
                saves.append({'fetch': request.headers.get('x-ucc-fetch'), 'body': fields(request.post_data)})
                return route.fulfill(status=save_status, body='')
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+\.(?:css|js))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                return route.fulfill(status=200 if file.is_file() else 404, content_type=redesign.TYPES[file.suffix],
                                     body=file.read_text() if file.is_file() else '')
            if request.resource_type == 'document':
                documents.append(request.method + ' ' + path)
            return route.fulfill(status=200, content_type='text/html', body=self.html[theme])
        context.route('http://localhost/**', respond)
        if block:
            context.route(f'**/{block}*', lambda route: route.abort())
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/timetable/')
        page.wait_for_load_state('networkidle')
        page.saves, page.documents = saves, documents
        return page

    def background(self, page):
        return page.evaluate('getComputedStyle(document.body).backgroundColor')

    def pressed(self, page):
        return page.locator('.theme-switch.topbar-tool button[aria-pressed="true"]').get_attribute('value')

    def test_each_button_changes_the_page_at_once_and_saves_in_the_background(self):
        page = self.open()
        page.evaluate('window.ucc_marker = 1')  # gone if the page reloads
        self.assertEqual(self.background(page), LIGHT_BG)
        for mode, colour in (('dark', DARK_BG), ('light', LIGHT_BG), ('system', LIGHT_BG), ('dark', DARK_BG)):
            with self.subTest(mode=mode):
                page.locator(f'.theme-switch.topbar-tool button[value="{mode}"]').click()
                page.wait_for_function(f'getComputedStyle(document.body).backgroundColor === "{colour}"')
                self.assertEqual(self.pressed(page), mode)
                self.assertEqual(page.evaluate('document.documentElement.dataset.theme'), mode)
                # The phone menu's switch shows the same choice.
                self.assertEqual(page.locator('.drawer-theme button[aria-pressed="true"]').get_attribute('value'), mode)
        page.wait_for_function('document.querySelector("[data-theme-status]")?.textContent === "Display set to Dark."')
        self.assertEqual(page.evaluate('window.ucc_marker'), 1)  # no reload
        self.assertEqual(page.documents, ['GET /timetable/'])
        self.assertEqual([save['body']['theme'] for save in page.saves], [['dark'], ['light'], ['system'], ['dark']])
        for save in page.saves:
            self.assertEqual(save['fetch'], '1')
            self.assertEqual(save['body']['csrfmiddlewaretoken'], ['synthetic-token'])

    def test_a_page_opened_in_light_can_still_turn_dark(self):
        page = self.open('light')
        self.assertEqual(page.evaluate('document.documentElement.dataset.theme'), 'light')
        page.locator('.theme-switch.topbar-tool button[value="dark"]').click()
        page.wait_for_function(f'getComputedStyle(document.body).backgroundColor === "{DARK_BG}"')
        self.assertEqual(self.pressed(page), 'dark')

    def test_if_saving_fails_the_page_goes_back_and_says_so(self):
        page = self.open(save_status=500)
        page.locator('.theme-switch.topbar-tool button[value="dark"]').click()
        page.wait_for_function('document.querySelector("[data-theme-status]")?.textContent.startsWith("Could not save")')
        self.assertEqual(self.background(page), LIGHT_BG)
        self.assertEqual(self.pressed(page), 'system')

    def test_nothing_covers_the_buttons_and_they_keep_their_icons(self):
        for width in (1024, 1280):
            with self.subTest(width=width):
                page = self.open(width=width)
                buttons = page.locator('.theme-switch.topbar-tool button')
                for index in range(3):
                    button = buttons.nth(index)
                    box = button.bounding_box()
                    hit = page.evaluate('([x, y]) => document.elementFromPoint(x, y).closest("button")?.value',
                                        [box['x'] + box['width'] / 2, box['y'] + box['height'] / 2])
                    self.assertEqual(hit, button.get_attribute('value'))
                greeting = page.locator('.topbar-greeting').bounding_box()
                switch = page.locator('.theme-switch.topbar-tool').bounding_box()
                self.assertLessEqual(greeting['x'] + greeting['width'], switch['x'])
                buttons.nth(2).click()
                for index in range(3):  # no "Working…" text squeezed into the icon buttons
                    self.assertEqual(buttons.nth(index).locator('.tool-icon').count(), 1)
                    self.assertNotIn('Working', buttons.nth(index).inner_text())

    def test_if_theme_js_cannot_load_the_busy_feedback_still_sends_the_pressed_button(self):
        # The original bug: site.js disabled the pressed button before the form was sent, so the
        # choice was missing and the server answered "Check your request".
        page = self.open(save_status=204, block='theme.js')
        page.locator('.theme-switch.topbar-tool button[value="dark"]').click()
        page.wait_for_function('document.querySelector("form.theme-switch.topbar-tool[aria-busy]") !== null')
        page.wait_for_timeout(300)
        self.assertEqual([save['body'].get('theme') for save in page.saves], [['dark']])
        self.assertEqual(page.locator('.theme-switch.topbar-tool .tool-icon').count(), 3)

    def test_without_javascript_the_buttons_post_the_choice(self):
        page = self.open(script=False)
        form = page.locator('form.theme-switch.topbar-tool')
        self.assertEqual(form.get_attribute('method'), 'post')
        self.assertEqual(form.get_attribute('action'), '/settings/display/?next=/timetable/')
        self.assertEqual(form.locator('button[type="submit"][name="theme"]').count(), 3)


if __name__ == '__main__':
    unittest.main()
