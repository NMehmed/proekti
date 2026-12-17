from datetime import timedelta

from django.db import migrations, models


def give_existing_projects_a_month(apps, schema_editor):
    """Projects made before deadlines existed get one a month after they were made."""
    Project = apps.get_model("core", "Project")
    for project in Project.objects.all().iterator():
        project.due_date = (project.created_at + timedelta(days=30)).date()
        project.save(update_fields=["due_date"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0003_user_is_project_lead"),
    ]

    operations = [
        # The column starts out optional, so that existing projects can be given a date.
        migrations.AddField(
            model_name="project",
            name="due_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.RunPython(give_existing_projects_a_month, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="project",
            name="due_date",
            field=models.DateField(),
        ),
    ]
