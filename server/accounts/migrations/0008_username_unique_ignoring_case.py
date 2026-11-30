"""Owner's choice: usernames are unique ignoring capitals ("David" blocks "david"); existing usernames keep their spelling."""

import django.db.models.functions.text
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0007_student_full_name_student_student_full_name_safe"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="student",
            constraint=models.UniqueConstraint(
                django.db.models.functions.text.Lower("username"),
                name="student_username_unique_ignoring_case",
            ),
        ),
    ]
