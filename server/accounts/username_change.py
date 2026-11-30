"""Changing your username (owner's choice; see docs/AUTHENTICATION.md "Changing your username").

The signed-in student types their current password and the new username (student_web checks the
password). The change itself happens only in the database function public.ucc_change_username
(accounts.0009), which allows one change every USERNAME_CHANGE_DAYS days, refuses names that another
account has (capitals ignored) or that someone else gave up in the last 30 days, and keeps the old
name held for 30 days. A notice goes to the account's email address. Sessions and passwords are not
touched: the student stays signed in.
"""
import logging
from django.conf import settings
from django.core.mail import send_mail
from django.db import connections, transaction
from .email_content import branded_html
from .models import Student

CHANGED, SAME, TOO_SOON, TAKEN, INVALID = 'changed', 'same', 'too_soon', 'taken', 'invalid'


def available(username, student_id=None):
    """True when nobody else has this username (capitals ignored) and nobody else gave it up in the
    last 30 days. student_id is the asking student (None for a new sign-up)."""
    with connections['auth'].cursor() as cursor:
        cursor.execute('SELECT public.ucc_username_available(%s, %s)', [username, student_id])
        return bool(cursor.fetchone()[0])


def change(student_id, new_username):
    """One of CHANGED, SAME, TOO_SOON, TAKEN or INVALID. Sends the notice email after a change."""
    with transaction.atomic(using='auth'):
        with connections['auth'].cursor() as cursor:
            cursor.execute('SELECT public.ucc_change_username(%s, %s)', [student_id, new_username])
            status = cursor.fetchone()[0]
    if status == CHANGED:
        _notify(student_id, new_username)
    return status


def _notify(student_id, new_username):
    student = Student.objects.using('auth').filter(pk=student_id).only('email').first()
    if not student or not student.email:
        return
    text = (f'Your UniCommand username is now {new_username}.\n\n'
            f'Use it the next time you sign in. Your password and your records have not changed.\n'
            f'If you did not do this, change your password now and contact us.')
    try:
        send_mail('Your UniCommand username was changed', text, settings.DEFAULT_FROM_EMAIL, [student.email],
                  html_message=branded_html(text))
    except Exception:
        logging.getLogger(__name__).warning('Username-change notice could not be sent.')
