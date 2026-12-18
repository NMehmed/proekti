from datetime import date

from django.apps import apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

# The migration that gives a project the moment it was last changed.
MIGRATE_FROM = "0005_project_status"
MIGRATE_TO = "0006_project_updated_at"


# Not TestCase: its class-level transaction does not allow the schema editor on SQLite.
class ProjectUpdatedAtMigrationTests(TransactionTestCase):
    """A project from before the column existed must not look freshly changed."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        app = apps.get_app_config("core")
        executor = MigrationExecutor(connection)
        old_apps = executor.loader.project_state([(app.label, MIGRATE_FROM)]).apps
        # Go back to before the column existed and make a project there.
        executor.migrate([(app.label, MIGRATE_FROM)])
        Project = old_apps.get_model("core", "Project")
        cls.project_id = Project.objects.create(
            name="Apollo", due_date=date(2027, 1, 1)
        ).pk

        # Bring the column in.
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([(app.label, MIGRATE_TO)])

    @classmethod
    def tearDownClass(cls):
        # Leave the database in its final state for the rest of the test run.
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDownClass()

    def test_an_older_project_is_last_changed_when_it_was_made(self):
        Project = apps.get_model("core", "Project")
        project = Project.objects.get(pk=self.project_id)
        self.assertEqual(project.updated_at, project.created_at)
