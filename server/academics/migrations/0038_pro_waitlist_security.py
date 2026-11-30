"""UniCommand Pro waitlist (owner's choice): forced row-level security, and account deletion that also
removes the student's waitlist row (academics_prowaitlist has no children)."""
from django.db import migrations

POLICY = """
    ALTER TABLE academics_prowaitlist ENABLE ROW LEVEL SECURITY;
    ALTER TABLE academics_prowaitlist FORCE ROW LEVEL SECURITY;
    CREATE POLICY student_owner ON academics_prowaitlist
    FOR ALL TO PUBLIC
    USING (owner_id = (SELECT ucc_security.current_student()))
    WITH CHECK (owner_id = (SELECT ucc_security.current_student()));
"""
UNDO_POLICY = """
    DROP POLICY student_owner ON academics_prowaitlist;
    ALTER TABLE academics_prowaitlist NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE academics_prowaitlist DISABLE ROW LEVEL SECURITY;
"""

# Children before parents (composite same-owner foreign keys are not deferrable).
ACADEMIC = ("academics_prowaitlist", "academics_profilephoto", "academics_dailytask", "academics_quizmistake",
            "academics_studyairesult", "academics_studyairequest", "academics_materialtext", "academics_materialfile",
            "academics_studytopic", "academics_studyplan", "academics_classsession", "academics_assignment",
            "academics_studymaterial", "academics_course", "academics_semester", "academics_studentprofile")
ACCOUNT = ("accounts_usernamehold", "accounts_accounttoken", "accounts_trusteddevice", "accounts_devicegeneration",
           "accounts_signupcode")


def function(tables):
    return """
CREATE OR REPLACE FUNCTION ucc_security.delete_my_account() RETURNS integer
LANGUAGE plpgsql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog
AS $function$
DECLARE
    me uuid := ucc_security.current_student();
    removed integer;
BEGIN
    IF me IS NULL THEN
        RAISE EXCEPTION 'A signed student context is required.' USING ERRCODE = '42501';
    END IF;
""" + "".join(f"    DELETE FROM public.{table} WHERE owner_id = me;\n" for table in tables) + \
        "".join(f"    DELETE FROM public.{table} WHERE student_id = me;\n" for table in ACCOUNT) + """
    DELETE FROM public.accounts_student WHERE id = me;
    GET DIAGNOSTICS removed = ROW_COUNT;
    RETURN removed;
END;
$function$;
REVOKE ALL ON FUNCTION ucc_security.delete_my_account() FROM PUBLIC;
"""


class Migration(migrations.Migration):
    dependencies = [("academics", "0037_pro_waitlist")]
    operations = [
        migrations.RunSQL(
            sql=POLICY + function(ACADEMIC),
            reverse_sql=function(ACADEMIC[1:]) + UNDO_POLICY,
        ),
    ]
