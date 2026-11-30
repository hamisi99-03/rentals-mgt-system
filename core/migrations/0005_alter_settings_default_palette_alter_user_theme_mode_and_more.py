# Theme metadata only: adds the Midnight palette and changes the default
# theme mode/palette. Choices and defaults live in the model layer, so this
# migration updates Django state without touching existing database tables.

from django.db import migrations, models


PALETTE_CHOICES = [
    ("midnight", "Midnight"),
    ("ocean", "Ocean"),
    ("forest", "Forest"),
    ("sunset", "Sunset"),
    ("slate", "Slate"),
    ("plum", "Plum"),
]


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_settings_service_charge_amount"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.AlterField(
                    model_name="settings",
                    name="default_palette",
                    field=models.CharField(
                        choices=PALETTE_CHOICES, default="midnight", max_length=20
                    ),
                ),
                migrations.AlterField(
                    model_name="user",
                    name="theme_mode",
                    field=models.CharField(
                        choices=[
                            ("light", "Light"),
                            ("dark", "Dark"),
                            ("system", "Match Windows"),
                        ],
                        default="dark",
                        max_length=10,
                    ),
                ),
                migrations.AlterField(
                    model_name="user",
                    name="theme_palette",
                    field=models.CharField(
                        choices=PALETTE_CHOICES, default="midnight", max_length=20
                    ),
                ),
            ],
            database_operations=[],
        ),
    ]
