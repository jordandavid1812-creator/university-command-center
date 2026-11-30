"""Profile photo and bio (owner's choice, the profile page): raw SQL as the runtime role under forced
RLS. Each student sees, adds and removes only their own photo; a stored photo is never edited; the
database refuses wrong types, sizes and messy bios; account deletion removes the photo; the startup
check refuses a runtime role that could edit photos. Synthetic data, real PostgreSQL."""
import uuid
from django.core.exceptions import ImproperlyConfigured
from django.db import DatabaseError, connections
from psycopg import sql
from academics.models import MAX_PHOTO_BYTES
from academics.ownership import require_runtime_role, student_transaction
from academics.services import InvalidRecord, PhotoRejected, delete_account, profile_photos, profiles
from .base import StudentSecurityCase
from .photo_samples import jpeg, png


class ProfilePhotoSecurityTests(StudentSecurityCase):
    def sql(self, statement, parameters=None):
        with connections["runtime"].cursor() as cursor:
            cursor.execute(statement, parameters)
            return cursor.fetchall() if cursor.description else cursor.rowcount

    def denied(self, identity, statement, parameters=None):
        with self.assertRaises(DatabaseError):
            with student_transaction(identity):
                self.sql(statement, parameters)

    def setUp(self):
        super().setUp()
        self.photo_a = profile_photos.replace(self.a, png())
        self.photo_b = profile_photos.replace(self.b, jpeg(b"Exif\x00\x00GPS 6.5244N 3.3792E"))

    def test_rls_is_forced_and_each_student_sees_only_their_own(self):
        self.assertEqual(self.sql("""SELECT relrowsecurity, relforcerowsecurity FROM pg_class
                                     WHERE relname = 'academics_profilephoto'"""), [(True, True)])
        with student_transaction(self.a):
            self.assertEqual(self.sql("SELECT content_type FROM academics_profilephoto"), [("image/png",)])
        with student_transaction(self.b):
            self.assertEqual(self.sql("SELECT content_type FROM academics_profilephoto"), [("image/jpeg",)])
            self.assertEqual(self.sql("DELETE FROM academics_profilephoto WHERE id = %s", [self.photo_a.pk]), 0)
        self.assertEqual(self.sql("SELECT count(*) FROM academics_profilephoto"), [(0,)])  # no signed context
        self.denied(self.b, """INSERT INTO academics_profilephoto (id, owner_id, content_type, size, content, created_at, updated_at)
                               VALUES (%s, %s, 'image/png', 1, '\\x00', now(), now())""", [uuid.uuid4(), self.a.student_id])
        self.assertEqual(profile_photos.current(self.a)[0], "image/png")

    def test_a_stored_photo_is_never_edited_and_bad_rows_are_refused(self):
        self.denied(self.a, "UPDATE academics_profilephoto SET content = '\\x00', size = 1")
        self.denied(self.a, "UPDATE academics_profilephoto SET content_type = 'image/gif'")
        profile_photos.remove(self.a)
        for content_type, size, content in (("image/gif", 1, b"\x00"), ("image/png", 2, b"\x00"),
                                            ("image/png", MAX_PHOTO_BYTES + 1, b"\x00" * (MAX_PHOTO_BYTES + 1))):
            with self.subTest(content_type=content_type, size=size):
                self.denied(self.a, """INSERT INTO academics_profilephoto (id, owner_id, content_type, size, content, created_at, updated_at)
                                       VALUES (%s, %s, %s, %s, %s, now(), now())""",
                            [uuid.uuid4(), self.a.student_id, content_type, size, content])

    def test_a_new_photo_replaces_the_old_one_and_metadata_is_removed(self):
        replaced = profile_photos.replace(self.a, jpeg(b"Exif\x00\x00Synthetic camera"))
        with student_transaction(self.a):
            self.assertEqual(self.sql("SELECT id, content_type FROM academics_profilephoto"), [(replaced.pk, "image/jpeg")])
        stored = profile_photos.current(self.b)[1]
        self.assertNotIn(b"GPS", stored)
        self.assertNotIn(b"comment", stored)
        for bad, reason in ((b"GIF89a....", "type"), (b"\xff\xd8\xff\xe0broken", "damaged"),
                            (b"\x89PNG\r\n\x1a\n" + b"\x00" * (MAX_PHOTO_BYTES), "size")):
            with self.subTest(reason=reason), self.assertRaises(PhotoRejected) as caught:
                profile_photos.replace(self.a, bad)
            self.assertEqual(caught.exception.reason, reason)
        self.assertTrue(profile_photos.remove(self.a))
        self.assertFalse(profile_photos.remove(self.a))
        self.assertIsNone(profile_photos.current(self.a))

    def test_bio_is_one_clean_line_in_the_database_too(self):
        profiles.create(self.a, display_name="A", bio="Final-year student who loves data.")
        self.assertEqual(profiles.current(self.a).bio, "Final-year student who loves data.")
        for bad in (" leading", "trailing ", "two\nlines", "tab\there", "x" * 161):
            with self.subTest(bad=bad):
                with self.assertRaises((DatabaseError, InvalidRecord)):
                    with student_transaction(self.a):
                        self.sql("UPDATE academics_studentprofile SET bio = %s", [bad])

    def test_account_deletion_removes_the_photo(self):
        self.assertTrue(delete_account(self.a))
        with student_transaction(self.b):
            self.assertEqual(self.sql("SELECT count(*) FROM academics_profilephoto"), [(1,)])
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT count(*) FROM academics_profilephoto WHERE owner_id = %s", [self.student_a.pk])
            self.assertEqual(cursor.fetchone(), (0,))

    def test_startup_check_refuses_a_runtime_role_that_could_edit_photos(self):
        runtime = connections["runtime"]
        role = runtime.settings_dict["USER"]
        with connections["default"].cursor() as cursor:
            cursor.execute(sql.SQL("GRANT UPDATE (content) ON academics_profilephoto TO {}").format(sql.Identifier(role)))
        try:
            with self.assertRaises(ImproperlyConfigured):
                require_runtime_role(runtime)
        finally:
            with connections["default"].cursor() as cursor:
                cursor.execute(sql.SQL("REVOKE UPDATE (content) ON academics_profilephoto FROM {}").format(sql.Identifier(role)))
        require_runtime_role(runtime)
