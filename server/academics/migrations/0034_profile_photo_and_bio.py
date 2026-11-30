"""Profile page (owner's choice): an optional one-line bio on the profile, and the owner-only profile photo table."""

import django.db.models.deletion
import django.db.models.functions.text
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("academics", "0033_class_study_block"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ProfilePhoto",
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
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "content_type",
                    models.CharField(
                        choices=[
                            ("image/jpeg", "JPEG"),
                            ("image/png", "PNG"),
                            ("image/webp", "WebP"),
                        ],
                        max_length=10,
                    ),
                ),
                ("size", models.PositiveIntegerField()),
                ("content", models.BinaryField()),
            ],
        ),
        migrations.AddField(
            model_name="studentprofile",
            name="bio",
            field=models.CharField(blank=True, db_default="", max_length=160),
        ),
        migrations.AddConstraint(
            model_name="studentprofile",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("bio", ""),
                    (
                        "bio__regex",
                        "^[^\\s\\x00-\\x1f\\x7f]([^\\x00-\\x1f\\x7f]*[^\\s\\x00-\\x1f\\x7f])?$",
                    ),
                    _connector="OR",
                ),
                name="profile_bio_clean",
            ),
        ),
        migrations.AddField(
            model_name="profilephoto",
            name="owner",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="profile_photo",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddConstraint(
            model_name="profilephoto",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("content_type__in", ["image/jpeg", "image/png", "image/webp"])
                ),
                name="profilephoto_type_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="profilephoto",
            constraint=models.CheckConstraint(
                condition=models.Q(("size__gte", 1), ("size__lte", 1048576)),
                name="profilephoto_size_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="profilephoto",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("size", django.db.models.functions.text.Length("content"))
                ),
                name="profilephoto_size_matches",
            ),
        ),
    ]
