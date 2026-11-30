"""Profile page in a real browser (owner's choice; frontend/src/profile.ts): tapping the photo circle (with
its pen badge) opens the file picker; the chosen picture is cropped to a 512 x 512 JPEG in the browser and
previewed inside the circle, and "Save photo" appears. Phones never scroll sideways and the text is readable
in light and dark. Real templates and static files, synthetic data, no network."""
import os
import re
import struct
import sys
from types import SimpleNamespace as NS
import unittest
import zlib

import test_class_bands_browser as bands
import test_frontend_foundation_browser as foundation
import test_redesign_browser as redesign
from django.template.loader import render_to_string
from playwright.sync_api import sync_playwright

HERO_START = 'rgb(6, 78, 59)'   # #064E3B
HERO_END = 'rgb(2, 44, 34)'     # #022C22


def picture(width=900, height=600):
    """A synthetic PNG (a plain green rectangle), made here."""
    def chunk(name, data):
        return struct.pack('>I', len(data)) + name + data + struct.pack('>I', zlib.crc32(name + data))
    rows = b''.join(b'\x00' + b'\x10\xb9\x81' * width for _ in range(height))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


def page_html():
    sys.path.insert(0, str(redesign.ROOT / 'server'))
    from datetime import datetime, timezone
    from student_web.forms import PhotoForm
    context = bands.context_for('/profile/', None)
    profile = NS(bio='Final-year student who loves data.', institution='Synthetic University of Technology',
                 programme='B.Sc. Computer Science', level='400', get_level_display=lambda: '400 level')
    student = NS(username='synthetic-student-with-a-long-name', email='synthetic@example.invalid',
                 email_verified_at=datetime(2026, 11, 1, tzinfo=timezone.utc), created_at=datetime(2026, 9, 1, tzinfo=timezone.utc))
    snapshot = {'cgpa': 4.21, 'scale': {'max': '5.00', 'name': '5-point'}, 'standing': {'current': {'name': 'Second Class Upper'}},
                'streak': {'current': 12, 'best': 20}, 'level': {'number': 4, 'name': 'Scholar', 'percent': 40, 'xp': 620},
                'courses': 14, 'graded': 10}
    context.update(profile=profile, has_photo=False, photo_version=0, student=student, name='Synthetic Student',
                   photo_form=PhotoForm(), snapshot=snapshot, max_photo_mb=1)
    return render_to_string('student_web/profile_page.html', context)


class ProfileBrowserTests(unittest.TestCase):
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
            if path == '/profile/photo/':
                return route.fulfill(status=200, content_type='image/svg+xml',
                                     body='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" fill="#10B981"/></svg>')
            return route.fulfill(status=200, content_type='text/html', body=self.html)
        context.route('http://localhost/**', respond)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(errors, []))
        page.goto('http://localhost/profile/')
        page.wait_for_load_state('networkidle')
        return page

    def test_tapping_the_circle_picks_crops_and_previews_a_photo(self):
        page = self.open()
        save = page.get_by_role('button', name='Save photo')
        self.assertFalse(save.is_visible())  # appears once a picture is chosen
        self.assertTrue(page.locator('.profile-photo-pen').is_visible())
        with page.expect_file_chooser() as chooser:
            page.locator('label.profile-photo-wrap').click()
        chooser.value.set_files(files=[{'name': 'synthetic.png', 'mimeType': 'image/png', 'buffer': picture()}])
        page.wait_for_selector('canvas[data-profile-canvas]')
        self.assertTrue(save.is_visible())
        sent = page.evaluate("""() => { const f = document.querySelector('#id_photo').files[0];
            return {name: f.name, type: f.type, size: f.size}; }""")
        self.assertEqual((sent['name'], sent['type']), ('profile.jpg', 'image/jpeg'))
        self.assertLess(sent['size'], 1024 * 1024)
        canvas = page.locator('canvas[data-profile-canvas]')
        self.assertEqual(canvas.evaluate('e => [e.width, e.height]'), [512, 512])
        self.assertEqual(canvas.get_attribute('aria-label'), 'Preview of your new profile photo')
        self.assertIn('Save photo', page.locator('[data-profile-status]').inner_text())

    def test_the_circle_is_reachable_and_labelled_for_keyboard_and_screen_readers(self):
        page = self.open()
        self.assertEqual(page.locator('label.profile-photo-wrap').inner_text().strip(), 'Add a profile photo')
        page.locator('#id_photo').focus()
        self.assertTrue(page.evaluate('document.activeElement.id === "id_photo"'))
        outline = page.locator('label.profile-photo-wrap').evaluate('e => getComputedStyle(e).outlineStyle')
        self.assertEqual(outline, 'solid')

    def test_without_javascript_the_form_still_uploads(self):
        page = self.open(script=False)
        form = page.locator('form[data-profile-photo]')
        self.assertEqual(form.get_attribute('enctype'), 'multipart/form-data')
        self.assertEqual(form.get_attribute('action'), '/profile/photo/upload/')
        self.assertTrue(page.get_by_role('button', name='Save photo').is_visible())

    def test_phones_never_scroll_sideways_and_text_is_readable(self):
        for scheme in ('light', 'dark'):
            for width in (320, 390, 1280):
                with self.subTest(scheme=scheme, width=width):
                    page = self.open(width=width, scheme=scheme)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                    # The hero is a fixed deep-emerald gradient: its text must read on both ends of it.
                    for selector in ('#profile-name', '.profile-handle', '.profile-bio', '.profile-school li',
                                     '.profile-photo-help'):
                        colour = page.locator(selector).first.evaluate('e => getComputedStyle(e).color')
                        for end in (HERO_START, HERO_END):
                            self.assertGreaterEqual(redesign.contrast((colour, end)), 4.5, (scheme, width, selector, colour, end))
                    for selector in ('.profile-stat dt', '.profile-stat strong', '.profile-account dt', '.profile-account dd'):
                        pair = foundation.FoundationBrowserTests.painted_colors(self, page.locator(selector).first)
                        self.assertGreaterEqual(redesign.contrast(pair), 4.5, (scheme, width, selector, pair))


if __name__ == '__main__':
    unittest.main()
