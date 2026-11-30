"""Show/hide password in a real browser (owner's choice; frontend/src/password.ts): every password box gets
an eye button inside it that shows the password as text and hides it again, says what it will do for
screen readers, works with a real pointer press (the ripple effect must not move it), and goes back to
hidden before the form is sent. Without JavaScript the boxes are ordinary password boxes. Synthetic
values, no network."""
import os
import re
import sys
import unittest

import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from django.test import RequestFactory, override_settings
from django.urls import resolve
from playwright.sync_api import sync_playwright


def page_html():
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    from accounts.forms import RegistrationForm
    request = RequestFactory().get('/accounts/register/')
    request.resolver_match = resolve('/accounts/register/')
    from django.contrib.auth.models import AnonymousUser
    request.user = AnonymousUser()
    with override_settings(STUDENT_WEBSITE_ENABLED=True):
        context = foundation.navigation(request)
    context.update(request=request, csrf_token='synthetic-token', messages=[], workspace_authenticated=False,
                   title='Create account', submit='Register', form=RegistrationForm())
    return render_to_string('accounts/form.html', context)


class PasswordEyeBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = page_html()
        cls.driver = sync_playwright().start()
        cls.browser = cls.driver.chromium.launch(headless=True, executable_path=os.environ.get('UCC_CHROMIUM_EXECUTABLE'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.driver.stop()

    def open(self, width=390, script=True):
        context = self.browser.new_context(viewport={'width': width, 'height': 900}, java_script_enabled=script)
        self.addCleanup(context.close)
        context.set_default_timeout(15000)
        sent = []

        def respond(route):
            path = route.request.url.split('localhost', 1)[1].split('?')[0]
            match = re.fullmatch(r'/static/(student_web|accounts)/([a-z_-]+\.(?:css|js))', path)
            if match:
                file = redesign.STATIC_DIRS[match.group(1)] / match.group(2)
                return route.fulfill(status=200 if file.is_file() else 404, content_type=redesign.TYPES[file.suffix],
                                     body=file.read_text() if file.is_file() else '')
            if route.request.method == 'POST':
                sent.append(route.request.post_data or '')
                return route.fulfill(status=200, content_type='text/html', body='<p>Sent</p>')
            return route.fulfill(status=200, content_type='text/html', body=self.html)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/accounts/register/')
        page.wait_for_load_state('networkidle')
        page.sent = sent
        return page

    def test_each_password_box_has_an_eye_that_shows_and_hides_it(self):
        for width in (390, 1280):
            with self.subTest(width=width):
                page = self.open(width)
                box = page.locator('input[name="password1"]')
                box.fill('Synthetic-pass-123')
                self.assertEqual(page.get_by_role('button', name='Show password').count(), 2)
                eye = page.locator('.pw-toggle').first
                eye.click()  # a real pointer press, with the site's ripple effect
                self.assertEqual(box.get_attribute('type'), 'text')
                self.assertEqual(eye.get_attribute('aria-pressed'), 'true')
                self.assertEqual(eye.inner_text().strip(), 'Hide password')
                self.assertEqual(eye.get_attribute('aria-controls'), 'id_password1')
                eye.click()
                self.assertEqual(box.get_attribute('type'), 'password')
                self.assertEqual(eye.get_attribute('aria-pressed'), 'false')
                # The eye sits inside the box and never makes the page wider.
                inner, outer = eye.bounding_box(), box.bounding_box()
                self.assertGreaterEqual(inner['x'], outer['x'])
                self.assertLessEqual(inner['x'] + inner['width'], outer['x'] + outer['width'])
                self.assertGreaterEqual(inner['height'], 40)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)

    def test_the_keyboard_can_use_it_and_the_box_is_hidden_again_before_sending(self):
        page = self.open()
        box = page.locator('input[name="password1"]')
        box.fill('Synthetic-pass-123')
        page.locator('.pw-toggle').first.focus()
        page.keyboard.press('Enter')
        self.assertEqual(box.get_attribute('type'), 'text')
        box.evaluate('e => e.form.dispatchEvent(new Event("submit", {cancelable: true}))')
        self.assertEqual(box.get_attribute('type'), 'password')

    def test_without_javascript_the_boxes_are_plain_password_boxes(self):
        page = self.open(script=False)
        self.assertEqual(page.locator('.pw-toggle').count(), 0)
        self.assertEqual(page.locator('input[type="password"]').count(), 2)


if __name__ == '__main__':
    unittest.main()
