from django.db import migrations, models


def start_from_the_creation(apps, schema_editor):
    """Projects made before this column existed count as last saved when they were made."""
    Project = apps.get_model("core", "Project")
    for project in Project.objects.all().iterator():
        project.updated_at = project.created_at
        project.save(update_fields=["updated_at"])


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_project_status"),
    ]

    operations = [
        # The column starts out optional, so that existing projects can be given a moment.
        migrations.AddField(
            model_name="project",
            name="updated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.RunPython(start_from_the_creation, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="project",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
    ]
