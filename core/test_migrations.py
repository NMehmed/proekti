from datetime import date, datetime, timezone

from django.apps import apps
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.test import TransactionTestCase

# The migration that gives a project the moment it was last changed; the
# database is brought up to date right after it.
MIGRATE_FROM = "0005_project_status"

# The migration that gives a report the one who wrote it, and keeps a comment
# once its author is gone.
REPORTS_MIGRATE_FROM = "0014_action"
REPORTS_MIGRATE_TO = "0015_report_writer_and_comment_author"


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

        # Bring the column in, and everything after it, so that the models of
        # today can read the row.
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate(executor.loader.graph.leaf_nodes())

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


# Not TestCase: its class-level transaction does not allow the schema editor on SQLite.
class AtTheReportWriterMigration(TransactionTestCase):
    """The database as it stands right after the migration that gives a report
    its writer, with a reported task and a comment made before it. The tables
    are emptied after every test, so each test class goes there again."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        app = apps.get_app_config("core")
        executor = MigrationExecutor(connection)
        old_apps = executor.loader.project_state(
            [(app.label, REPORTS_MIGRATE_FROM)]
        ).apps
        # Go back to before the columns changed and make a reported task and a comment there.
        executor.migrate([(app.label, REPORTS_MIGRATE_FROM)])
        User = old_apps.get_model("core", "User")
        Project = old_apps.get_model("core", "Project")
        Task = old_apps.get_model("core", "Task")
        TaskComment = old_apps.get_model("core", "TaskComment")
        user = User.objects.create_user("alice")
        project = Project.objects.create(name="Apollo", due_date=date(2027, 1, 1))
        task = Task.objects.create(
            project=project,
            title="Spec",
            assignee=user,
            report="Alice did this.",
            report_at=datetime(2026, 12, 1, tzinfo=timezone.utc),
        )
        unassigned = Task.objects.create(
            project=project,
            title="Build",
            report="Nobody in particular did this.",
            report_at=datetime(2026, 12, 2, tzinfo=timezone.utc),
        )
        comment = TaskComment.objects.create(task=task, author=user, text="A note")
        cls.user_id = user.pk
        cls.task_id, cls.unassigned_id, cls.comment_id = task.pk, unassigned.pk, comment.pk

        # Bring the change in.
        executor = MigrationExecutor(connection)
        executor.loader.build_graph()
        executor.migrate([(app.label, REPORTS_MIGRATE_TO)])

    @classmethod
    def tearDownClass(cls):
        # Leave the database in its final state for the rest of the test run.
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())
        super().tearDownClass()


class ReportWriterMigrationTests(AtTheReportWriterMigration):
    """A report from before the column existed must be credited to whoever held
    the task, the only one who could have written it."""

    def test_an_older_report_is_credited_to_the_assignee(self):
        Task = apps.get_model("core", "Task")
        self.assertEqual(Task.objects.get(pk=self.task_id).report_by_id, self.user_id)
        # A report on a task nobody held is credited to nobody.
        self.assertIsNone(Task.objects.get(pk=self.unassigned_id).report_by_id)


class CommentAuthorMigrationTests(AtTheReportWriterMigration):
    """A comment from before the change must stay once its author is gone."""

    def test_an_older_comment_stays_when_its_author_goes(self):
        User = apps.get_model("core", "User")
        TaskComment = apps.get_model("core", "TaskComment")
        User.objects.filter(pk=self.user_id).delete()
        comment = TaskComment.objects.get(pk=self.comment_id)
        self.assertIsNone(comment.author_id)
        self.assertEqual(comment.text, "A note")


# Not TestCase: its class-level transaction does not allow the schema editor on SQLite.
class CommentAuthorRollbackTests(AtTheReportWriterMigration):
    """Going back must work once an author is gone, although the old rule wants
    an author for every comment."""

    def test_going_back_drops_the_comments_whose_author_is_gone(self):
        app = apps.get_app_config("core")
        apps.get_model("core", "User").objects.filter(pk=self.user_id).delete()
        executor = MigrationExecutor(connection)
        executor.migrate([(app.label, REPORTS_MIGRATE_FROM)])
        old = executor.loader.project_state([(app.label, REPORTS_MIGRATE_FROM)]).apps
        self.assertFalse(old.get_model("core", "TaskComment").objects.exists())
