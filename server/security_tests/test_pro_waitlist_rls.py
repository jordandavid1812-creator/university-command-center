"""UniCommand Pro waitlist (owner's choice): raw SQL as the runtime role under forced RLS. Each student
sees, joins and leaves only their own waitlist row; a row is never edited; one row per student; account
deletion removes it; the startup check refuses a runtime role that could edit it. Synthetic data, real
PostgreSQL."""
import uuid
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, connections, transaction
from psycopg import sql
from academics.ownership import require_runtime_role, student_transaction
from academics.services import delete_account, pro_waitlist
from .base import StudentSecurityCase


class ProWaitlistSecurityTests(StudentSecurityCase):
    def sql(self, statement, parameters=None):
        with connections["runtime"].cursor() as cursor:
            cursor.execute(statement, parameters)
            return cursor.fetchall() if cursor.description else cursor.rowcount

    def denied(self, identity, statement, parameters=None):
        with self.assertRaises(DatabaseError):
            with student_transaction(identity):
                self.sql(statement, parameters)

    def test_rls_is_forced_and_each_student_sees_only_their_own(self):
        pro_waitlist.join(self.a)
        self.assertEqual(self.sql("""SELECT relrowsecurity, relforcerowsecurity FROM pg_class
                                     WHERE relname = 'academics_prowaitlist'"""), [(True, True)])
        with student_transaction(self.a):
            self.assertEqual(self.sql("SELECT count(*) FROM academics_prowaitlist"), [(1,)])
        with student_transaction(self.b):
            self.assertEqual(self.sql("SELECT count(*) FROM academics_prowaitlist"), [(0,)])
            self.assertEqual(self.sql("DELETE FROM academics_prowaitlist"), 0)
        self.assertEqual(self.sql("SELECT count(*) FROM academics_prowaitlist"), [(0,)])  # no signed context
        self.denied(self.b, """INSERT INTO academics_prowaitlist (id, owner_id, created_at, updated_at)
                               VALUES (%s, %s, now(), now())""", [uuid.uuid4(), self.a.student_id])
        self.assertIsNotNone(pro_waitlist.joined(self.a))
        self.assertIsNone(pro_waitlist.joined(self.b))

    def test_one_row_per_student_never_edited_and_leaving_removes_it(self):
        first = pro_waitlist.join(self.a)
        self.assertEqual(pro_waitlist.join(self.a), first)  # joining twice keeps the first date
        with student_transaction(self.a):
            self.assertEqual(self.sql("SELECT count(*) FROM academics_prowaitlist"), [(1,)])
        self.denied(self.a, "UPDATE academics_prowaitlist SET created_at = now() - interval '1 day'")
        self.denied(self.a, """INSERT INTO academics_prowaitlist (id, owner_id, created_at, updated_at)
                               VALUES (%s, %s, now(), now())""", [uuid.uuid4(), self.a.student_id])
        self.assertTrue(pro_waitlist.leave(self.a))
        self.assertFalse(pro_waitlist.leave(self.a))
        self.assertIsNone(pro_waitlist.joined(self.a))

    def test_account_deletion_removes_the_waitlist_row(self):
        pro_waitlist.join(self.a)
        pro_waitlist.join(self.b)
        self.assertTrue(delete_account(self.a))
        self.assertIsNotNone(pro_waitlist.joined(self.b))  # the other student's row stays
        # RLS is forced even on the table owner: lift it inside a transaction that is always rolled back.
        with transaction.atomic(using="default"), connections["default"].cursor() as cursor:
            cursor.execute("ALTER TABLE academics_prowaitlist NO FORCE ROW LEVEL SECURITY")
            cursor.execute("SELECT count(*) FROM academics_prowaitlist WHERE owner_id = %s", [self.student_a.pk])
            self.assertEqual(cursor.fetchone(), (0,))
            transaction.set_rollback(True, using="default")

    def test_startup_check_refuses_a_runtime_role_that_could_edit_the_waitlist(self):
        runtime = connections["runtime"]
        role = runtime.settings_dict["USER"]
        with connections["default"].cursor() as cursor:
            cursor.execute(sql.SQL("GRANT UPDATE (created_at) ON academics_prowaitlist TO {}").format(sql.Identifier(role)))
        try:
            with self.assertRaises(ImproperlyConfigured):
                require_runtime_role(runtime)
        finally:
            with connections["default"].cursor() as cursor:
                cursor.execute(sql.SQL("REVOKE UPDATE (created_at) ON academics_prowaitlist FROM {}").format(sql.Identifier(role)))
        require_runtime_role(runtime)
