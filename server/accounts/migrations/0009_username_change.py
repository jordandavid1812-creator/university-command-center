"""Changing your username (owner's choice): the held-usernames table and the only two ways to use it.

- public.ucc_username_available(name, student) says whether a name is free for that student (NULL for a
  new sign-up): no other account has it, capitals ignored, and nobody else changed away from it in the
  last 30 days.
- public.ucc_username_next_change(student) says when that student may change their name again (NULL: now).
- public.ucc_change_username(student, name) is the ONLY way a username changes. It checks the format,
  allows one change every 30 days, refuses names that are taken or held, keeps the old name held for
  30 days and returns 'changed', 'same', 'too_soon', 'taken' or 'invalid'. The website checks the
  student's password and signed session before calling it.

Both run as the table owner (SECURITY DEFINER, fixed search_path) and are callable only by the sign-in
login (configure_auth_role); PUBLIC, the runtime login and Supabase's Data API get nothing. The sign-in
login still has no UPDATE on accounts_student.username and no access to accounts_usernamehold."""

import django.db.models.deletion
import django.db.models.functions.text
import django.utils.timezone
import uuid
from django.conf import settings
from django.db import migrations, models

FUNCTIONS = r"""
CREATE FUNCTION public.ucc_username_available(p_username text, p_student uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $function$
    SELECT NOT EXISTS (SELECT 1 FROM public.accounts_student s
                       WHERE lower(s.username) = lower(p_username) AND s.id IS DISTINCT FROM p_student)
       AND NOT EXISTS (SELECT 1 FROM public.accounts_usernamehold h
                       WHERE h.username_key = lower(p_username) AND h.expires_at > now()
                         AND h.student_id IS DISTINCT FROM p_student)
$function$;
REVOKE ALL ON FUNCTION public.ucc_username_available(text, uuid) FROM PUBLIC;

CREATE FUNCTION public.ucc_username_next_change(p_student uuid) RETURNS timestamptz
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog
AS $function$
    SELECT max(h.created_at) + interval '30 days' FROM public.accounts_usernamehold h
     WHERE h.student_id = p_student AND h.created_at > now() - interval '30 days'
$function$;
REVOKE ALL ON FUNCTION public.ucc_username_next_change(uuid) FROM PUBLIC;

CREATE FUNCTION public.ucc_change_username(p_student uuid, p_username text) RETURNS text
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $function$
DECLARE
    old_name text;
BEGIN
    IF p_student IS NULL OR p_username IS NULL OR p_username !~ '^[A-Za-z0-9][A-Za-z0-9_.-]{2,29}$' THEN
        RETURN 'invalid';
    END IF;
    SELECT s.username INTO old_name FROM public.accounts_student s
     WHERE s.id = p_student AND s.is_active FOR UPDATE;
    IF old_name IS NULL THEN
        RETURN 'invalid';
    END IF;
    IF old_name = p_username THEN
        RETURN 'same';
    END IF;
    IF EXISTS (SELECT 1 FROM public.accounts_usernamehold h
               WHERE h.student_id = p_student AND h.created_at > now() - interval '30 days') THEN
        RETURN 'too_soon';
    END IF;
    -- Two students asking for the same name at once: one waits for the other.
    PERFORM pg_advisory_xact_lock(hashtextextended('ucc-username:' || lower(p_username), 0));
    IF NOT public.ucc_username_available(p_username, p_student) THEN
        RETURN 'taken';
    END IF;
    DELETE FROM public.accounts_usernamehold WHERE expires_at <= now();
    INSERT INTO public.accounts_usernamehold (id, student_id, username_key, created_at, expires_at)
    VALUES (gen_random_uuid(), p_student, lower(old_name), now(), now() + interval '30 days');
    UPDATE public.accounts_student SET username = p_username, updated_at = now() WHERE id = p_student;
    RETURN 'changed';
EXCEPTION WHEN unique_violation THEN
    RETURN 'taken';
END;
$function$;
REVOKE ALL ON FUNCTION public.ucc_change_username(uuid, text) FROM PUBLIC;
"""
UNDO_FUNCTIONS = """
DROP FUNCTION public.ucc_change_username(uuid, text);
DROP FUNCTION public.ucc_username_next_change(uuid);
DROP FUNCTION public.ucc_username_available(text, uuid);
"""


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0008_username_unique_ignoring_case"),
    ]

    operations = [
        migrations.CreateModel(
            name="UsernameHold",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("username_key", models.CharField(max_length=30)),
                ("created_at", models.DateTimeField(default=django.utils.timezone.now)),
                ("expires_at", models.DateTimeField()),
                (
                    "student",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="username_holds",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "indexes": [
                    models.Index(
                        fields=["username_key"], name="accounts_us_usernam_fbd06d_idx"
                    ),
                    models.Index(
                        fields=["student", "created_at"],
                        name="accounts_us_student_f0d126_idx",
                    ),
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "username_key",
                                django.db.models.functions.text.Lower("username_key"),
                            ),
                            models.Q(("username_key", ""), _negated=True),
                        ),
                        name="usernamehold_key_lower",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("expires_at__gt", models.F("created_at"))),
                        name="usernamehold_expiry",
                    ),
                ],
            },
        ),
        migrations.RunSQL(sql=FUNCTIONS, reverse_sql=UNDO_FUNCTIONS),
    ]
