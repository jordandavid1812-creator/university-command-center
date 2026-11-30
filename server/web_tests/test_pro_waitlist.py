"""UniCommand Pro waitlist page (owner's choice): /pro/ shows the planned Pro plan and its semester price,
and a signed-in student joins or leaves the waitlist with one tap, without JavaScript. Owner-only, CSRF
protected, in Download my data and the privacy notice. Synthetic data, real PostgreSQL."""
import json

from django.test import Client
from django.urls import reverse

from academics import services
from auth_tests.base import PASSWORD
from .base import WebsiteCase

PAGE = reverse('student_web:pro')


class ProWaitlistPageTests(WebsiteCase):
    def setUp(self):
        super().setUp()
        self.seed()

    def test_anyone_can_open_the_page_but_only_students_can_join(self):
        page = Client().get(PAGE)
        self.assertEqual(page.status_code, 200)
        for text in ('₦3,500', 'Sign up free to join', 'Log in to join', reverse('accounts:register') + '?then=pro',
                     reverse('accounts:login') + '?then=pro'):
            self.assertContains(page, text)
        self.assertNotContains(page, reverse('student_web:pro-join'))
        self.assertIn('no-store', page['Cache-Control'])
        for url in (reverse('student_web:pro-join'), reverse('student_web:pro-leave')):
            with self.subTest(url=url):
                self.assertRedirects(Client().post(url), reverse('accounts:login'), fetch_redirect_response=False)

    def test_log_in_to_join_comes_back_to_the_pro_page_and_nothing_else(self):
        login = reverse('accounts:login')
        self.assertContains(Client().get(login + '?then=pro'), 'Login')
        back = Client().post(login + '?then=pro', {'username': 'alpha', 'password': PASSWORD})
        self.assertRedirects(back, PAGE, fetch_redirect_response=False)
        for bad in ('https://bad.example/', '//bad.example', '/pro/', 'PRO', 'dashboard'):
            with self.subTest(bad=bad):
                response = Client().post(login + '?then=' + bad, {'username': 'alpha', 'password': PASSWORD})
                self.assertRedirects(response, reverse('student_web:dashboard'), fetch_redirect_response=False)

    def test_sign_up_carries_the_way_back_through_the_code_page(self):
        with self.settings(UCC_SIGNUP_CODE=True, UCC_REQUIRE_INVITE=False):
            page = Client().post(reverse('accounts:register') + '?then=pro', {
                'full_name': '', 'username': 'new-student', 'email': 'new-student@example.invalid',
                'password1': PASSWORD, 'password2': PASSWORD, 'agree_terms': 'on'})
            self.assertContains(page, reverse('accounts:verify-code') + '?then=pro')
            self.assertContains(page, reverse('accounts:login') + '?then=pro')
            plain = Client().get(reverse('accounts:verify-code'))
            self.assertNotContains(plain, '?then=')
            self.assertNotContains(Client().get(reverse('accounts:verify-code') + '?then=https://bad.example'), '?then=')

    def test_the_page_shows_the_price_and_that_free_stays_free(self):
        page = self.client_a.get(PAGE)
        for text in ('UniCommand Pro', '₦3,500', '₦2,500', 'first 100 students', 'Nothing is charged again',
                     'Join the waitlist', "doesn't commit you to buy", 'Always free', '10 a day', '50 a day',
                     'CBT exam simulator', 'marking guides', 'Deep-thinking mode'):
            self.assertContains(page, text)
        self.assertIn('no-store', page['Cache-Control'])
        self.assertContains(self.client_a.get(reverse('student_web:profile')), PAGE)
        self.assertContains(self.client_a.get(reverse('student_web:settings')), PAGE)

    def test_join_and_leave_work_without_javascript_and_only_for_yourself(self):
        response = self.client_a.post(reverse('student_web:pro-join'))
        self.assertRedirects(response, PAGE, fetch_redirect_response=False)
        page = self.client_a.get(PAGE)
        self.assertContains(page, "You're on the waitlist")
        self.assertContains(page, 'Leave the waitlist')
        self.client_a.post(reverse('student_web:pro-join'))  # twice: still one row
        self.assertIsNotNone(services.pro_waitlist.joined(self.identity_a))
        self.assertIsNone(services.pro_waitlist.joined(self.identity_b))
        self.assertContains(self.client_b.get(PAGE), 'Join the waitlist')
        self.assertRedirects(self.client_a.post(reverse('student_web:pro-leave')), PAGE, fetch_redirect_response=False)
        self.assertIsNone(services.pro_waitlist.joined(self.identity_a))
        self.assertEqual(self.client_a.get(reverse('student_web:pro-join')).status_code, 405)

    def test_join_and_leave_need_csrf(self):
        strict = Client(enforce_csrf_checks=True)
        strict.cookies = self.client_a.cookies
        self.assertEqual(strict.post(reverse('student_web:pro-join')).status_code, 403)
        self.assertEqual(strict.post(reverse('student_web:pro-leave')).status_code, 403)
        self.assertIsNone(services.pro_waitlist.joined(self.identity_a))

    def test_download_my_data_and_the_privacy_notice_mention_the_waitlist(self):
        export = lambda client: json.loads(client.get(reverse('student_web:data-export')).content)
        self.assertIsNone(export(self.client_a)['pro_waitlist_joined_at'])
        self.client_a.post(reverse('student_web:pro-join'))
        self.assertTrue(export(self.client_a)['pro_waitlist_joined_at'])
        self.assertIsNone(export(self.client_b)['pro_waitlist_joined_at'])
        self.assertContains(self.client.get(reverse('accounts:privacy')), 'UniCommand Pro waitlist:')
