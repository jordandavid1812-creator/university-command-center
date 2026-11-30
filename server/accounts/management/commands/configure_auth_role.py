"""Offline migrator grants for a distinct authentication LOGIN, never academic access."""
import os
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from psycopg import sql


class Command(BaseCommand):
    help = 'Provision a separate existing restricted account/session role, without academic/key access.'

    def handle(self, *args, **options):
        role = os.environ.get('UCC_AUTH_ROLE', '')
        if not role or role == os.environ.get('UCC_RUNTIME_ROLE'):
            raise CommandError('Set UCC_AUTH_ROLE to a separate restricted login.')
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute('''SELECT rolsuper, rolbypassrls, rolcreatedb, rolcreaterole, rolinherit, rolcanlogin
                              FROM pg_roles WHERE rolname=%s''', [role])
            if cursor.fetchone() != (False, False, False, False, False, True):
                raise CommandError('Auth role must be LOGIN NOINHERIT with no privileged role flags.')
            cursor.execute('''SELECT EXISTS (SELECT 1 FROM pg_auth_members WHERE member=r.oid)
                OR EXISTS (SELECT 1 FROM pg_class WHERE relowner=r.oid)
                OR EXISTS (SELECT 1 FROM pg_namespace WHERE nspowner=r.oid)
                OR EXISTS (SELECT 1 FROM pg_database WHERE datdba=r.oid)
                OR EXISTS (SELECT 1 FROM pg_proc WHERE proowner=r.oid)
                FROM pg_roles r WHERE rolname=%s''', [role])
            if cursor.fetchone() != (False,):
                raise CommandError('Auth role must have no memberships or owned objects.')
            cursor.execute(sql.SQL('REVOKE ALL ON DATABASE {} FROM {}').format(
                sql.Identifier(connection.settings_dict['NAME']), sql.Identifier(role)))
            cursor.execute(sql.SQL('REVOKE ALL ON SCHEMA public, ucc_security, ucc_crypto FROM {}').format(sql.Identifier(role)))
            cursor.execute(sql.SQL('REVOKE ALL ON ALL TABLES IN SCHEMA public, ucc_security FROM {}').format(sql.Identifier(role)))
            cursor.execute(sql.SQL('REVOKE ALL ON FUNCTION ucc_security.current_student() FROM {}').format(sql.Identifier(role)))
            cursor.execute('''SELECT n.nspname, c.relname, array_agg(a.attname ORDER BY a.attnum)
                FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                JOIN pg_attribute a ON a.attrelid=c.oid
                WHERE n.nspname IN ('public','ucc_security') AND c.relkind IN ('r','p')
                  AND a.attnum>0 AND NOT a.attisdropped GROUP BY n.nspname,c.relname''')
            for schema, table, columns in cursor.fetchall():
                cursor.execute(sql.SQL('REVOKE ALL ({}) ON {}.{} FROM {}').format(
                    sql.SQL(', ').join(map(sql.Identifier, columns)), sql.Identifier(schema),
                    sql.Identifier(table), sql.Identifier(role)))
            cursor.execute(sql.SQL('GRANT CONNECT ON DATABASE {} TO {}').format(
                sql.Identifier(connection.settings_dict['NAME']), sql.Identifier(role)))
            cursor.execute(sql.SQL('GRANT USAGE ON SCHEMA public TO {}').format(sql.Identifier(role)))
            cursor.execute(sql.SQL('GRANT SELECT, INSERT ON accounts_student TO {}').format(sql.Identifier(role)))
            # email: only accounts.email_change, after the student's password and a code sent to the
            # new address. Username, active status and IDs stay unchangeable.
            cursor.execute(sql.SQL('GRANT UPDATE (password, last_login, email, email_verified_at, updated_at) ON accounts_student TO {}').format(sql.Identifier(role)))
            # Full-name column is absent when historical migration tests roll back accounts.
            cursor.execute("""SELECT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'public.accounts_student'::regclass
                              AND attname = 'full_name' AND NOT attisdropped)""")
            if cursor.fetchone()[0]:
                cursor.execute(sql.SQL('GRANT UPDATE (full_name) ON accounts_student TO {}').format(sql.Identifier(role)))
            cursor.execute(sql.SQL('GRANT SELECT, INSERT, DELETE ON accounts_accounttoken, accounts_auththrottle, django_session TO {}').format(sql.Identifier(role)))
            for table, fields in (
                ('accounts_accounttoken', ['consumed_at']),
                ('accounts_auththrottle', ['attempts', 'expires_at']),
                ('django_session', ['session_data', 'expire_date']),
            ):
                cursor.execute(sql.SQL('GRANT UPDATE ({}) ON {} TO {}').format(
                    sql.SQL(', ').join(map(sql.Identifier, fields)), sql.Identifier(table), sql.Identifier(role)))
            # S0-02A trusted-device/login-limit tables (accounts.0003). Granted only when the
            # migration is applied; middleware fails closed if they exist without these grants.
            # Identity binding (id, student_id, created_at, bucket, kind) is never updatable.
            # accounts_devicegeneration: no DELETE, so the revocation epoch can never restart.
            for table, privileges, fields in (
                ('accounts_trusteddevice', 'SELECT, INSERT, DELETE',
                 ['current_digest', 'previous_digest', 'rotated_at', 'last_used_at', 'expires_at']),
                ('accounts_loginlimit', 'SELECT, INSERT, DELETE', ['attempts', 'expires_at']),
                ('accounts_devicegeneration', 'SELECT, INSERT', ['generation']),
            ):
                cursor.execute('SELECT to_regclass(%s) IS NOT NULL', ['public.' + table])
                if cursor.fetchone()[0]:
                    cursor.execute(sql.SQL('GRANT {} ON {} TO {}').format(
                        sql.SQL(privileges), sql.Identifier(table), sql.Identifier(role)))
                    cursor.execute(sql.SQL('GRANT UPDATE ({}) ON {} TO {}').format(
                        sql.SQL(', ').join(map(sql.Identifier, fields)), sql.Identifier(table), sql.Identifier(role)))
            # Launch step 3 invites (accounts.0004): read a code by digest and mark it used. No
            # INSERT or DELETE; codes are created by the owner with the migrator login.
            cursor.execute('SELECT to_regclass(%s) IS NOT NULL', ['public.accounts_invitecode'])
            if cursor.fetchone()[0]:
                cursor.execute(sql.SQL('GRANT SELECT ON accounts_invitecode TO {}').format(sql.Identifier(role)))
                cursor.execute(sql.SQL('GRANT UPDATE (used_at) ON accounts_invitecode TO {}').format(sql.Identifier(role)))
            # Open sign-up codes (accounts.0005): create a code, count wrong tries, mark it used,
            # and delete old ones. Who it belongs to, its digest and its times never change.
            cursor.execute('SELECT to_regclass(%s) IS NOT NULL', ['public.accounts_signupcode'])
            if cursor.fetchone()[0]:
                cursor.execute(sql.SQL('GRANT SELECT, INSERT, DELETE ON accounts_signupcode TO {}').format(sql.Identifier(role)))
                cursor.execute(sql.SQL('GRANT UPDATE (attempts, consumed_at) ON accounts_signupcode TO {}').format(sql.Identifier(role)))
            # Changing your username (accounts.0009): only through these two functions, which check
            # the 30-day limit and held names themselves. The login never gets UPDATE on username and
            # has no access to accounts_usernamehold.
            for function in ('public.ucc_username_available(text, uuid)', 'public.ucc_username_next_change(uuid)',
                             'public.ucc_change_username(uuid, text)'):
                cursor.execute('SELECT to_regprocedure(%s) IS NOT NULL', [function])
                if cursor.fetchone()[0]:
                    cursor.execute(sql.SQL('GRANT EXECUTE ON FUNCTION {} TO {}').format(sql.SQL(function), sql.Identifier(role)))
        self.stdout.write('Separate authentication role configured; academic runtime privileges unchanged.')
