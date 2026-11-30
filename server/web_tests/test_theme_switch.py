"""Instant display switch (owner's choice; frontend/src/theme.ts): theme.js saves the choice in the background
with X-UCC-Fetch: 1 and gets an empty 204 with the same ucc_display cookie; a plain post is unchanged."""
from pathlib import Path

from django.urls import reverse
from .base import WebsiteCase

STATIC = Path(__file__).resolve().parents[1] / 'student_web/static/student_web'


class ThemeSwitchTests(WebsiteCase):
    def test_a_background_save_gets_an_empty_204_with_the_same_cookie(self):
        self.seed()
        url = reverse('student_web:display-preference') + '?next=/courses/'
        response = self.client_a.post(url, {'theme': 'dark'}, HTTP_X_UCC_FETCH='1')
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b'')
        cookie = response.cookies['ucc_display']
        self.assertEqual((cookie.value, cookie['samesite'], cookie['max-age']), ('dark', 'Lax', 365 * 24 * 60 * 60))
        self.assertTrue(cookie['httponly'])
        page = self.client_a.get('/courses/').content.decode()
        self.assertIn('value="dark" aria-pressed="true"', page)
        self.assertNotIn('Display set to Dark.', page)  # theme.js already said it on the page

    def test_a_background_save_is_still_checked(self):
        self.seed()
        url = reverse('student_web:display-preference')
        self.assertEqual(self.client_a.post(url, {'theme': 'purple'}, HTTP_X_UCC_FETCH='1').status_code, 400)
        self.assertNotIn('ucc_display', self.client_a.cookies)
        self.assertRedirects(self.client.post(url, {'theme': 'dark'}, HTTP_X_UCC_FETCH='1'),
                             reverse('accounts:login'), fetch_redirect_response=False)

    def test_theme_js_is_loaded_and_uses_only_the_cookie(self):
        self.assertIn("'theme.js'", (STATIC / 'site.js').read_text())
        for path in (STATIC / 'theme.js', Path(__file__).resolve().parents[2] / 'frontend/src/theme.ts'):
            code = path.read_text()
            for forbidden in ('localStorage', 'sessionStorage', 'indexedDB', 'document.cookie', 'innerHTML'):
                with self.subTest(path=path.name, forbidden=forbidden):
                    self.assertNotIn(forbidden, code)
            self.assertIn("'X-UCC-Fetch': '1'", code)
