"""Changing your username (accounts.0009): account deletion also removes the student's held old
usernames (accounts_usernamehold), before the account itself."""
from django.db import migrations

ACADEMIC = ("academics_profilephoto", "academics_dailytask", "academics_quizmistake", "academics_studyairesult",
            "academics_studyairequest", "academics_materialtext", "academics_materialfile", "academics_studytopic",
            "academics_studyplan", "academics_classsession", "academics_assignment", "academics_studymaterial",
            "academics_course", "academics_semester", "academics_studentprofile")
ACCOUNT = ("accounts_usernamehold", "accounts_accounttoken", "accounts_trusteddevice", "accounts_devicegeneration",
           "accounts_signupcode")
OLD_ACCOUNT = ACCOUNT[1:]


def function(tables, account=ACCOUNT):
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
        "".join(f"    DELETE FROM public.{table} WHERE student_id = me;\n" for table in account) + """
    DELETE FROM public.accounts_student WHERE id = me;
    GET DIAGNOSTICS removed = ROW_COUNT;
    RETURN removed;
END;
$function$;
REVOKE ALL ON FUNCTION ucc_security.delete_my_account() FROM PUBLIC;
"""



class Migration(migrations.Migration):
    dependencies = [("academics", "0035_profile_photo_security"), ("accounts", "0009_username_change")]
    operations = [
        migrations.RunSQL(
            sql=function(ACADEMIC),
            reverse_sql=function(ACADEMIC, OLD_ACCOUNT),
        ),
    ]
