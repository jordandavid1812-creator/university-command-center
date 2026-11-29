"""Daily tasks: raw SQL as the runtime role under forced RLS. Each student sees and changes only
their own tasks; the website may change only whether a task is done; the daily limit holds; old
days are removed on add; account deletion removes them; the startup check refuses a runtime role
that could edit task titles. Synthetic data, real PostgreSQL."""
import uuid
from datetime import date, timedelta
from django.core.exceptions import ImproperlyConfigured
from django.db import connections, DatabaseError
from psycopg import sql
from academics.models import MAX_DAILY_TASKS
from academics.ownership import require_runtime_role, student_transaction
from academics.services import DailyTaskLimit, InvalidRecord, RecordNotFound, daily_tasks, delete_account
from .base import StudentSecurityCase

TODAY = date(2026, 11, 29)


class DailyTaskSecurityTests(StudentSecurityCase):
    def sql(self, statement, parameters=None):
        with connections["runtime"].cursor() as cursor:
            cursor.execute(statement, parameters)
            return cursor.fetchall() if cursor.description else cursor.rowcount

    def denied(self, identity, statement, parameters=None):
        with self.assertRaises(DatabaseError):
            with student_transaction(identity):
                self.sql(statement, parameters)

    def titles(self, identity):
        with student_transaction(identity):
            return [row[0] for row in self.sql("SELECT title FROM academics_dailytask ORDER BY created_at, id")]

    def setUp(self):
        super().setUp()
        self.task_a = daily_tasks.add(self.a, "Read chapter 3", TODAY)
        self.task_b = daily_tasks.add(self.b, "Synthetic B task", TODAY)

    def test_rls_is_forced_and_each_student_sees_only_their_own(self):
        self.assertEqual(self.sql("""SELECT relrowsecurity, relforcerowsecurity FROM pg_class
                                     WHERE relname = 'academics_dailytask'"""), [(True, True)])
        self.assertEqual(self.titles(self.a), ["Read chapter 3"])
        self.assertEqual(self.titles(self.b), ["Synthetic B task"])
        with student_transaction(self.b):
            self.assertEqual(self.sql("DELETE FROM academics_dailytask WHERE id = %s", [self.task_a.pk]), 0)
            self.assertEqual(self.sql("UPDATE academics_dailytask SET done = true WHERE id = %s", [self.task_a.pk]), 0)
        self.assertEqual(self.sql("SELECT count(*) FROM academics_dailytask"), [(0,)])  # no signed context
        self.denied(self.b, """INSERT INTO academics_dailytask (id, owner_id, day, title, done, created_at, updated_at)
                               VALUES (%s, %s, %s, 'x', false, now(), now())""", [uuid.uuid4(), self.a.student_id, TODAY])

    def test_services_never_reach_another_students_task(self):
        for call in (lambda: daily_tasks.set_done(self.b, self.task_a.pk, True),
                     lambda: daily_tasks.remove(self.b, self.task_a.pk),
                     lambda: daily_tasks.remove(self.b, "not-a-uuid")):
            with self.assertRaises(RecordNotFound):
                call()
        daily_tasks.set_done(self.a, self.task_a.pk, True)
        with student_transaction(self.a):
            self.assertEqual(self.sql("SELECT done FROM academics_dailytask"), [(True,)])

    def test_only_done_can_be_changed_and_titles_are_checked(self):
        self.denied(self.a, "UPDATE academics_dailytask SET title = 'changed'")
        self.denied(self.a, "UPDATE academics_dailytask SET day = %s", [TODAY - timedelta(days=1)])
        self.denied(self.a, """INSERT INTO academics_dailytask (id, owner_id, day, title, done, created_at, updated_at)
                               VALUES (%s, %s, %s, '   ', false, now(), now())""", [uuid.uuid4(), self.a.student_id, TODAY])
        for bad in ("", "   ", "x" * 121, "tab\x00null", None, 5):
            with self.subTest(bad=bad), self.assertRaises(InvalidRecord):
                daily_tasks.add(self.a, bad, TODAY)
        with self.assertRaises(InvalidRecord):
            daily_tasks.set_done(self.a, self.task_a.pk, "yes")
        self.assertEqual(daily_tasks.add(self.a, "  Two   spaces\nnewline ", TODAY).title, "Two spaces newline")

    def test_ten_a_day_and_old_days_are_removed_on_add(self):
        daily_tasks.add(self.a, "Last week", TODAY - timedelta(days=8))
        daily_tasks.add(self.a, "Seven days ago", TODAY - timedelta(days=7))
        for n in range(MAX_DAILY_TASKS - 1):
            daily_tasks.add(self.a, f"Synthetic {n}", TODAY)
        with self.assertRaises(DailyTaskLimit):
            daily_tasks.add(self.a, "One too many", TODAY)
        titles = self.titles(self.a)
        self.assertNotIn("Last week", titles)  # older than 7 days: removed when a task was added
        self.assertIn("Seven days ago", titles)
        self.assertEqual(len(titles), MAX_DAILY_TASKS + 1)
        daily_tasks.add(self.a, "Tomorrow is a new day", TODAY + timedelta(days=1))
        self.assertEqual(self.titles(self.b), ["Synthetic B task"])

    def test_deleting_the_account_removes_its_tasks_only(self):
        self.assertTrue(delete_account(self.a))
        with connections["default"].cursor() as cursor:
            cursor.execute("ALTER TABLE academics_dailytask NO FORCE ROW LEVEL SECURITY")
            try:
                cursor.execute("SELECT owner_id FROM academics_dailytask")
                owners = {row[0] for row in cursor.fetchall()}
            finally:
                cursor.execute("ALTER TABLE academics_dailytask FORCE ROW LEVEL SECURITY")
        self.assertEqual(owners, {self.b.student_id})

    def test_startup_check_refuses_a_runtime_role_that_could_edit_titles(self):
        role = connections["runtime"].settings_dict["USER"]
        with connections["default"].cursor() as cursor:
            cursor.execute(sql.SQL("GRANT UPDATE (title) ON academics_dailytask TO {}").format(sql.Identifier(role)))
        try:
            with self.assertRaises(ImproperlyConfigured):
                require_runtime_role(connections["runtime"])
        finally:
            with connections["default"].cursor() as cursor:
                cursor.execute(sql.SQL("REVOKE UPDATE (title) ON academics_dailytask FROM {}").format(sql.Identifier(role)))
        require_runtime_role(connections["runtime"])

    def test_startup_check_refuses_when_rls_is_switched_off(self):
        with connections["default"].cursor() as cursor:
            cursor.execute("ALTER TABLE academics_dailytask NO FORCE ROW LEVEL SECURITY")
        try:
            with self.assertRaises(ImproperlyConfigured):
                require_runtime_role(connections["runtime"])
        finally:
            with connections["default"].cursor() as cursor:
                cursor.execute("ALTER TABLE academics_dailytask FORCE ROW LEVEL SECURITY")
