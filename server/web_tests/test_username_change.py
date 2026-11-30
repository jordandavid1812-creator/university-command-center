"""Changing your username (owner's choice): password + new name on /settings/username/, at most once every
30 days, the old name held for 30 days, unique ignoring capitals, a notice email, and the change only through
public.ucc_change_username: the sign-in login still cannot UPDATE usernames or read the holds, and the
runtime login cannot call the functions. Synthetic data on real PostgreSQL."""
from datetime import timedelta

from django.conf import settings
from django.core import mail
from django.db import DatabaseError, connections, transaction
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from accounts import username_change
from accounts.models import Student, UsernameHold
from auth_tests.base import PASSWORD
from .base import WebsiteCase

URL = reverse('student_web:username-change')


# These tests send more than the real 5 tries an hour; the limit itself is tested on its own below.
@override_settings(AUTH_RATE_LIMITS={**settings.AUTH_RATE_LIMITS, 'change-username': (100, 3600)})
class UsernameChangeTests(WebsiteCase):
    def setUp(self):
        super().setUp()
        self.seed()
        mail.outbox = []

    def change(self, new, password=PASSWORD, client=None):
        return (client or self.client_a).post(URL, {'new_username': new, 'password': password})

    def username(self, student):
        return Student.objects.using('default').get(pk=student.pk).username

    def age_holds(self, days):
        """Move this student's holds into the past (the migrator login; the website cannot)."""
        with connections['default'].cursor() as cursor:
            cursor.execute("UPDATE accounts_usernamehold SET created_at = created_at - %s, expires_at = expires_at - %s",
                           [timedelta(days=days), timedelta(days=days)])

    def test_the_profile_links_to_the_page_and_a_change_works_without_signing_out(self):
        self.assertContains(self.client_a.get(reverse('student_web:profile')), URL)
        page = self.client_a.get(URL)
        self.assertContains(page, '@alpha')
        self.assertContains(page, 'once every 30 days')
        response = self.change('alpha-new')
        self.assertRedirects(response, reverse('student_web:profile'), fetch_redirect_response=False)
        self.assertEqual(self.username(self.a), 'alpha-new')
        self.assertContains(self.client_a.get(reverse('student_web:profile')), '@alpha-new')  # still signed in
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['alpha@example.invalid'])
        self.assertIn('alpha-new', mail.outbox[0].body)
        # Sign in with the new name; the old one no longer works.
        from django.test import Client
        fresh, old = Client(), Client()
        self.assertEqual(self.login(fresh, 'alpha-new').status_code, 302)
        self.assertNotEqual(self.login(old, 'alpha').status_code, 302)

    def test_a_wrong_password_or_bad_name_changes_nothing(self):
        self.assertContains(self.change('alpha-new', password='Wrong-Passphrase-99'), 'That password is not right',
                            status_code=400)
        for bad in ('ab', 'has space', '-starts-with-dash', 'x' * 31, 'émoji'):
            with self.subTest(bad=bad):
                self.assertEqual(self.change(bad).status_code, 400)
        self.assertContains(self.change('alpha'), 'That is already your username', status_code=400)
        self.assertEqual(self.username(self.a), 'alpha')
        self.assertEqual(mail.outbox, [])

    def test_names_are_unique_ignoring_capitals(self):
        for taken in ('bravo', 'BRAVO', 'Bravo'):
            with self.subTest(taken=taken):
                self.assertContains(self.change(taken), 'That username is taken', status_code=400)
        self.assertEqual(self.username(self.a), 'alpha')

    def test_once_every_30_days_and_the_old_name_is_held(self):
        self.change('alpha-new')
        page = self.client_a.get(URL)
        self.assertContains(page, 'You can change it again on')
        self.assertContains(self.change('alpha-third'), 'You changed your username recently', status_code=400)
        self.assertEqual(self.username(self.a), 'alpha-new')
        # Bravo cannot take the name Alpha just gave up, in any capitals, nor can a new sign-up.
        for held in ('alpha', 'ALPHA'):
            with self.subTest(held=held):
                self.assertContains(self.change(held, client=self.client_b), 'That username is taken', status_code=400)
        self.assertTrue(username_change.available('alpha', self.a.pk))  # its owner could change back
        self.assertFalse(username_change.available('alpha'))
        # 31 days later both limits are over.
        self.age_holds(31)
        self.assertTrue(username_change.available('alpha'))
        self.assertRedirects(self.change('alpha', client=self.client_b), reverse('student_web:profile'),
                             fetch_redirect_response=False)
        self.assertEqual(self.username(self.b), 'alpha')
        self.assertRedirects(self.change('alpha-third'), reverse('student_web:profile'), fetch_redirect_response=False)
        self.assertEqual(UsernameHold.objects.using('default').filter(username_key='alpha', student=self.a).count(), 0)

    def test_open_sign_up_cannot_take_a_held_name(self):
        self.change('alpha-new')
        with override_settings(UCC_SIGNUP_CODE=True, UCC_REQUIRE_INVITE=False):
            from django.test import Client
            response = Client().post(reverse('accounts:register'), {
                'full_name': '', 'username': 'Alpha', 'email': 'new-person@example.invalid',
                'password1': PASSWORD, 'password2': PASSWORD})
        self.assertContains(response, 'That username is already taken')

    @override_settings(AUTH_RATE_LIMITS={'change-username': (2, 60), 'login': (10, 900)})
    def test_it_is_rate_limited_and_needs_csrf(self):
        self.assertEqual([self.change('x-' + str(n), password='Wrong-Passphrase-99').status_code for n in range(3)],
                         [400, 400, 429])
        from django.test import Client
        strict = Client(enforce_csrf_checks=True)
        strict.cookies = self.client_b.cookies
        self.assertEqual(strict.post(URL, {'new_username': 'bravo-new', 'password': PASSWORD}).status_code, 403)

    def test_only_the_function_can_change_a_username(self):
        auth, runtime = connections['auth'], connections['runtime']
        for alias, statement in (('auth', "UPDATE accounts_student SET username='changed'"),
                                 ('auth', 'SELECT * FROM accounts_usernamehold'),
                                 ('auth', "INSERT INTO accounts_usernamehold VALUES (gen_random_uuid(), 'x', now(), now(), "
                                          "gen_random_uuid())"),
                                 ('runtime', "SELECT public.ucc_change_username(gen_random_uuid(), 'changed')"),
                                 ('runtime', "SELECT public.ucc_username_available('x', NULL)"),
                                 ('runtime', 'SELECT * FROM accounts_usernamehold')):
            with self.subTest(alias=alias, statement=statement), self.assertRaises(DatabaseError):
                with transaction.atomic(using=alias), connections[alias].cursor() as cursor:
                    cursor.execute(statement)
        self.assertIsNotNone(auth)
        self.assertIsNotNone(runtime)

    def test_account_deletion_removes_the_holds(self):
        self.change('alpha-new')
        from academics.services import delete_account
        self.assertTrue(delete_account(self.identity_a))
        self.assertEqual(UsernameHold.objects.using('default').count(), 0)
        self.assertTrue(username_change.available('alpha'))
