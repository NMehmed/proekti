import shutil
import tempfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings

from .models import (
    Action,
    BudgetItem,
    Checkpoint,
    Document,
    Membership,
    Project,
    Task,
    TaskComment,
)

User = get_user_model()

PASSWORD = "correct-horse-battery"
# Every project has a deadline; each one sets its own.
DUE = date.today() + timedelta(days=30)


class UserAuthenticationTests(TestCase):
    def test_auth_user_model_is_the_core_user(self):
        self.assertEqual(settings.AUTH_USER_MODEL, User._meta.label)

    def test_user_relations_target_the_custom_user_model(self):
        for model, field_name in (
            (Project, "created_by"),
            (Membership, "user"),
            (Task, "assignee"),
        ):
            with self.subTest(field=f"{model.__name__}.{field_name}"):
                self.assertIs(model._meta.get_field(field_name).related_model, User)

    def test_password_is_hashed_and_authentication_works(self):
        user = User.objects.create_user("alice", password=PASSWORD)
        self.assertNotEqual(user.password, PASSWORD)
        self.assertEqual(authenticate(username="alice", password=PASSWORD), user)
        self.assertIsNone(authenticate(username="alice", password="wrong-password"))

    def test_inactive_user_cannot_authenticate(self):
        User.objects.create_user("alice", password=PASSWORD, is_active=False)
        self.assertIsNone(authenticate(username="alice", password=PASSWORD))

    def test_superuser_can_use_the_admin_site(self):
        dave = User.objects.create_superuser("dave", "dave@example.com", PASSWORD)
        self.assertTrue(dave.is_staff)
        self.assertTrue(dave.is_superuser)


class ProjectOwnershipTests(TestCase):
    def setUp(self):
        self.creator = User.objects.create_user("alice")

    def test_creator_becomes_the_owner_of_a_new_project(self):
        project = Project.objects.create(name="Apollo", created_by=self.creator, due_date=DUE)
        membership = project.memberships.get(user=self.creator)
        self.assertEqual(membership.role, Membership.Role.OWNER)

    def test_project_without_a_creator_starts_without_members(self):
        project = Project.objects.create(name="Apollo", due_date=DUE)
        self.assertFalse(project.memberships.exists())

    def test_later_saves_do_not_add_memberships(self):
        project = Project.objects.create(name="Apollo", created_by=self.creator, due_date=DUE)
        project.name = "Artemis"
        project.save()
        self.assertEqual(project.memberships.count(), 1)

    def test_deleting_the_creator_keeps_the_project(self):
        project = Project.objects.create(name="Apollo", created_by=self.creator, due_date=DUE)
        self.creator.delete()
        project.refresh_from_db()
        self.assertIsNone(project.created_by)

    def test_deleting_a_project_removes_its_memberships_and_tasks(self):
        project = Project.objects.create(name="Apollo", created_by=self.creator, due_date=DUE)
        Task.objects.create(project=project, title="Spec", assignee=self.creator)
        project.delete()
        self.assertFalse(Membership.objects.exists())
        self.assertFalse(Task.objects.exists())

    def test_saving_a_project_moves_the_moment_it_was_last_changed(self):
        project = Project.objects.create(name="Apollo", due_date=DUE)
        old = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        Project.objects.filter(pk=project.pk).update(updated_at=old)
        project.name = "Artemis"
        project.save()
        project.refresh_from_db()
        self.assertGreater(project.updated_at, old)


class TaskAssignmentTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("alice")
        self.outsider = User.objects.create_user("bob")
        self.project = Project.objects.create(name="Apollo", due_date=DUE)
        self.project.memberships.create(user=self.member)

    def test_task_can_be_assigned_to_a_member_or_left_unassigned(self):
        for assignee in (self.member, None):
            with self.subTest(assignee=assignee):
                task = Task.objects.create(
                    project=self.project, title="Spec", assignee=assignee
                )
                self.assertEqual(task.assignee, assignee)

    def test_task_cannot_be_assigned_to_a_non_member(self):
        with self.assertRaises(ValidationError) as caught:
            Task.objects.create(
                project=self.project, title="Spec", assignee=self.outsider
            )
        self.assertIn("assignee", caught.exception.message_dict)
        self.assertFalse(Task.objects.exists())

    def test_reassigning_to_a_non_member_is_rejected(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        task.assignee = self.outsider
        with self.assertRaises(ValidationError):
            task.save()
        task.refresh_from_db()
        self.assertEqual(task.assignee, self.member)

    def test_model_validation_reports_the_assignee_field(self):
        task = Task(project=self.project, title="Spec", assignee=self.outsider)
        with self.assertRaises(ValidationError) as caught:
            task.full_clean()
        self.assertEqual(list(caught.exception.message_dict), ["assignee"])

    def test_removing_a_member_unassigns_their_tasks_in_that_project_only(self):
        other = Project.objects.create(name="Zephyr", due_date=DUE)
        other.memberships.create(user=self.member)
        here = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        there = Task.objects.create(project=other, title="Build", assignee=self.member)
        self.project.memberships.get(user=self.member).delete()
        here.refresh_from_db()
        there.refresh_from_db()
        self.assertIsNone(here.assignee)
        self.assertEqual(there.assignee, self.member)

    def test_removing_members_in_bulk_also_unassigns_tasks(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.project.memberships.filter(user=self.member).delete()
        task.refresh_from_db()
        self.assertIsNone(task.assignee)

    def test_a_task_that_is_not_done_never_waits_for_a_review(self):
        task = Task.objects.create(project=self.project, title="Spec", status="done")
        task.review_requested_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        task.save()
        task.refresh_from_db()
        self.assertIsNotNone(task.review_requested_at)
        task.status = Task.Status.IN_PROGRESS
        task.save(update_fields=["status"])
        task.refresh_from_db()
        self.assertIsNone(task.review_requested_at)

    def test_an_approval_is_kept_only_while_the_task_is_done(self):
        task = Task.objects.create(project=self.project, title="Spec", status="done")
        task.review_decision = "approved"
        task.review_decided_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        task.save()
        task.status = Task.Status.IN_PROGRESS
        task.save(update_fields=["status"])
        task.refresh_from_db()
        self.assertEqual((task.review_decision, task.review_decided_at), ("", None))

    def test_a_return_is_kept_until_the_task_is_done_again(self):
        task = Task.objects.create(project=self.project, title="Spec", status="done")
        # Returning it puts it back in progress in the same save.
        task.status = Task.Status.IN_PROGRESS
        task.review_decision = "returned"
        task.review_decided_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
        task.save()
        # A correction of the text leaves the return in place.
        task.title = "Spec, second draft"
        task.save(update_fields=["title"])
        task.refresh_from_db()
        self.assertEqual(task.review_decision, "returned")
        task.status = Task.Status.DONE
        task.save(update_fields=["status"])
        task.refresh_from_db()
        self.assertEqual((task.review_decision, task.review_decided_at), ("", None))

    def test_deleting_a_task_removes_its_comments(self):
        task = Task.objects.create(project=self.project, title="Spec")
        TaskComment.objects.create(task=task, author=self.member, text="A note")
        task.delete()
        self.assertEqual(TaskComment.objects.count(), 0)

    def test_deleting_the_author_keeps_their_comment(self):
        task = Task.objects.create(project=self.project, title="Spec")
        TaskComment.objects.create(task=task, author=self.member, text="A note")
        self.member.delete()
        comment = TaskComment.objects.get()
        self.assertIsNone(comment.author)
        self.assertEqual(comment.text, "A note")

    def test_a_new_task_starts_without_a_report(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.assertEqual(task.report, "")


class CheckpointTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("alice")
        self.outsider = User.objects.create_user("bob")
        self.project = Project.objects.create(name="Apollo", due_date=DUE)
        self.project.memberships.create(user=self.member)

    def test_a_new_checkpoint_starts_unfinished_and_empty(self):
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        self.assertEqual(checkpoint.status, Checkpoint.Status.UNFINISHED)
        self.assertEqual(checkpoint.expected_result, "")
        self.assertIsNone(checkpoint.responsible)
        self.assertIsNone(checkpoint.due_date)
        self.assertEqual(list(checkpoint.tasks.all()), [])

    def test_a_passed_deadline_does_not_change_the_status(self):
        checkpoint = Checkpoint.objects.create(
            project=self.project, title="Planning", due_date=DUE - timedelta(days=60)
        )
        checkpoint.refresh_from_db()
        # Overdue is said by the lead, never by the calendar.
        self.assertEqual(checkpoint.status, Checkpoint.Status.UNFINISHED)

    def test_the_responsible_person_can_be_a_member_or_left_empty(self):
        for responsible in (self.member, None):
            with self.subTest(responsible=responsible):
                checkpoint = Checkpoint.objects.create(
                    project=self.project, title="Planning", responsible=responsible
                )
                self.assertEqual(checkpoint.responsible, responsible)

    def test_the_responsible_person_cannot_be_a_non_member(self):
        with self.assertRaises(ValidationError) as caught:
            Checkpoint.objects.create(
                project=self.project, title="Planning", responsible=self.outsider
            )
        self.assertIn("responsible", caught.exception.message_dict)
        self.assertFalse(Checkpoint.objects.exists())

    def test_making_a_non_member_responsible_is_rejected(self):
        checkpoint = Checkpoint.objects.create(
            project=self.project, title="Planning", responsible=self.member
        )
        checkpoint.responsible = self.outsider
        with self.assertRaises(ValidationError):
            checkpoint.save()
        checkpoint.refresh_from_db()
        self.assertEqual(checkpoint.responsible, self.member)

    def test_model_validation_reports_the_responsible_field(self):
        checkpoint = Checkpoint(
            project=self.project, title="Planning", responsible=self.outsider
        )
        with self.assertRaises(ValidationError) as caught:
            checkpoint.full_clean()
        self.assertEqual(list(caught.exception.message_dict), ["responsible"])

    def test_removing_a_member_clears_them_from_checkpoints_of_that_project_only(self):
        other = Project.objects.create(name="Zephyr", due_date=DUE)
        other.memberships.create(user=self.member)
        here = Checkpoint.objects.create(
            project=self.project, title="Planning", responsible=self.member
        )
        there = Checkpoint.objects.create(
            project=other, title="Build", responsible=self.member
        )
        self.project.memberships.get(user=self.member).delete()
        here.refresh_from_db()
        there.refresh_from_db()
        self.assertIsNone(here.responsible)
        self.assertEqual(there.responsible, self.member)

    def test_deleting_a_task_takes_it_off_the_checkpoint(self):
        task = Task.objects.create(project=self.project, title="Spec")
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        checkpoint.tasks.add(task)
        task.delete()
        self.assertEqual(list(checkpoint.tasks.all()), [])

    def test_deleting_a_checkpoint_keeps_its_tasks(self):
        task = Task.objects.create(project=self.project, title="Spec")
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        checkpoint.tasks.add(task)
        checkpoint.delete()
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())

    def test_deleting_a_project_removes_its_checkpoints(self):
        Checkpoint.objects.create(project=self.project, title="Planning")
        self.project.delete()
        self.assertFalse(Checkpoint.objects.exists())


class BudgetItemTests(TestCase):
    def setUp(self):
        self.member = User.objects.create_user("alice")
        self.outsider = User.objects.create_user("bob")
        self.project = Project.objects.create(name="Apollo", due_date=DUE)
        self.project.memberships.create(user=self.member)

    def test_an_item_keeps_its_name_its_sum_and_who_changed_it_last(self):
        item = BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("125.50"), updated_by=self.member
        )
        self.project.memberships.create(user=self.outsider)
        item.name, item.amount, item.updated_by = "Licences and hardware", Decimal("150.00"), self.outsider
        item.save()
        item.refresh_from_db()
        self.assertEqual(
            (item.name, item.amount, item.updated_by),
            ("Licences and hardware", Decimal("150.00"), self.outsider),
        )

    def test_an_item_needs_a_sum_above_zero(self):
        for amount in (Decimal("0.00"), Decimal("-1.00")):
            with self.subTest(amount=amount), self.assertRaises(IntegrityError):
                with transaction.atomic():
                    BudgetItem.objects.create(project=self.project, name="Nothing", amount=amount)

    def test_an_item_goes_with_its_project(self):
        BudgetItem.objects.create(project=self.project, name="Licences", amount=Decimal("125.50"))
        self.project.delete()
        self.assertFalse(BudgetItem.objects.exists())

    def test_deleting_the_one_who_changed_it_leaves_the_item_without_them(self):
        item = BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("125.50"), updated_by=self.member
        )
        self.member.delete()
        item.refresh_from_db()
        self.assertIsNone(item.updated_by)
        self.assertEqual((item.name, item.amount), ("Licences", Decimal("125.50")))


class DocumentTests(TestCase):
    PDF = b"%PDF-1.4 a test"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Kept files go to a folder of this test's own, not to the project's.
        cls.media = tempfile.mkdtemp()
        cls.media_override = override_settings(MEDIA_ROOT=cls.media)
        cls.media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.media_override.disable()
        shutil.rmtree(cls.media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        self.uploader = User.objects.create_user("alice")
        self.project = Project.objects.create(name="Apollo", due_date=DUE)
        self.project.memberships.create(user=self.uploader)

    def upload(self, name="Spec"):
        return Document.objects.create(
            project=self.project,
            name=name,
            file=SimpleUploadedFile("spec.pdf", self.PDF),
            size=len(self.PDF),
            uploaded_by=self.uploader,
        )

    def test_a_document_keeps_its_name_its_size_and_who_uploaded_it(self):
        document = self.upload()
        self.assertEqual(
            (document.name, document.size, document.uploaded_by, str(document)),
            ("Spec", len(self.PDF), self.uploader, "Spec"),
        )
        # The file lies under the project, under a name of its own.
        folder = Path(settings.MEDIA_ROOT) / "documents" / str(self.project.pk)
        self.assertEqual(Path(document.file.path).parent, folder)
        with open(document.file.path, "rb") as kept:
            self.assertEqual(kept.read(), self.PDF)
        # A document begins as its first and newest version, without a note.
        self.assertEqual(
            (document.version, document.note, document.is_newest), (1, "", True)
        )

    def test_two_files_of_one_name_do_not_overwrite_each_other(self):
        first, second = self.upload("First"), self.upload("Second")
        self.assertNotEqual(first.file.path, second.file.path)
        self.assertTrue(Path(first.file.path).exists())
        self.assertTrue(Path(second.file.path).exists())

    def test_documents_go_with_their_project_and_their_files_go_with_them(self):
        first, second = self.upload("First"), self.upload("Second")
        paths = [first.file.path, second.file.path]
        self.project.delete()
        self.assertFalse(Document.objects.exists())
        self.assertEqual([Path(path).exists() for path in paths], [False, False])

    def test_deleting_a_document_removes_its_file(self):
        other = self.upload("Other")
        document = self.upload()
        path = document.file.path
        document.delete()
        self.assertFalse(Path(path).exists())
        self.assertTrue(Path(other.file.path).exists())

    def test_deleting_the_uploader_leaves_the_document_without_them(self):
        document = self.upload()
        self.uploader.delete()
        document.refresh_from_db()
        self.assertIsNone(document.uploaded_by)
        self.assertEqual(document.name, "Spec")
        self.assertTrue(Path(document.file.path).exists())

    def new_version(self, document, content=b"%PDF-1.4 second"):
        """A version that takes the place of the one given."""
        # The newest version gives way first, as the server does it.
        Document.objects.filter(pk=document.pk, is_newest=True).update(is_newest=False)
        return Document.objects.create(
            project=self.project,
            name=document.name,
            file=SimpleUploadedFile("spec.pdf", content),
            size=len(content),
            uploaded_by=self.uploader,
            line=document.line,
            version=document.version + 1,
            note="Second",
        )

    def test_the_versions_of_a_document_share_a_line_and_one_is_the_newest(self):
        first = self.upload("Spec")
        second = self.new_version(first)
        third = self.new_version(second)
        other = self.upload("Other")
        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(
            [(row.version, row.is_newest) for row in (first, second, third)],
            [(1, False), (2, False), (3, True)],
        )
        # The versions share one line; another document is a line of its own.
        self.assertEqual(len({row.line for row in (first, second, third)}), 1)
        self.assertNotEqual(other.line, first.line)
        # The three files lie apart under the project folder, and they go together.
        self.assertEqual(len({row.file.path for row in (first, second, third)}), 3)
        paths = [row.file.path for row in (first, second, third)]
        Document.objects.filter(line=first.line).delete()
        self.assertEqual(list(Document.objects.values_list("name", flat=True)), ["Other"])
        self.assertEqual([Path(path).exists() for path in paths], [False, False, False])
        self.assertTrue(Path(other.file.path).exists())

    def test_a_line_has_one_version_of_each_number(self):
        first = self.upload("Spec")
        second = self.new_version(first)
        # A second version 2 of the same document is not taken.
        again = Document(
            project=self.project,
            name=first.name,
            file=SimpleUploadedFile("again.pdf", self.PDF),
            size=len(self.PDF),
            uploaded_by=self.uploader,
            line=first.line,
            version=second.version,
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            again.save()

    def test_a_document_has_one_newest_version(self):
        first = self.upload("Spec")
        self.new_version(first)
        # A second newest version of the same document, as of two requests at
        # once, is not taken; another document is a line of its own and is.
        rival = Document(
            project=self.project,
            name=first.name,
            file=SimpleUploadedFile("rival.pdf", self.PDF),
            size=len(self.PDF),
            uploaded_by=self.uploader,
            line=first.line,
            version=3,
            note="Rival",
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            rival.save()
        other = self.upload("Other")
        self.assertNotEqual(other.line, first.line)


class ActionTests(TestCase):
    def setUp(self):
        self.actor = User.objects.create_user("alice")
        self.project = Project.objects.create(name="Apollo", due_date=DUE)

    def test_an_entry_keeps_who_did_what_and_when(self):
        action = Action.objects.create(
            project=self.project,
            actor=self.actor,
            verb=Action.Verb.TASK_CREATED,
            target_title="Spec",
        )
        self.assertEqual(
            (action.project, action.actor, action.verb, action.target_title, action.changes),
            (self.project, self.actor, "task_created", "Spec", []),
        )
        self.assertIsNotNone(action.created_at)

    def test_an_entry_needs_a_known_verb(self):
        with self.assertRaises(ValidationError) as caught:
            Action(project=self.project, verb="nonsense").full_clean()
        self.assertIn("verb", caught.exception.message_dict)

    def test_an_entry_may_come_without_an_actor_and_without_a_target(self):
        action = Action.objects.create(project=self.project, verb=Action.Verb.PROJECT_CREATED)
        self.assertIsNone(action.actor)
        self.assertEqual(action.target_title, "")

    def test_deleting_a_user_leaves_their_actions_without_an_actor(self):
        Action.objects.create(
            project=self.project, actor=self.actor, verb=Action.Verb.TASK_CREATED
        )
        self.actor.delete()
        action = Action.objects.get()
        self.assertIsNone(action.actor)
        self.assertEqual(action.verb, "task_created")

    def test_deleting_a_project_removes_its_history(self):
        Action.objects.create(
            project=self.project, actor=self.actor, verb=Action.Verb.PROJECT_CREATED
        )
        self.project.delete()
        self.assertFalse(Action.objects.exists())


class RolePermissionTests(TestCase):
    def membership(self, role):
        return Membership(role=role)

    def test_every_role_has_a_known_set_of_permissions(self):
        self.assertEqual(set(Membership.ROLE_PERMISSIONS), set(Membership.Role))
        for role, permissions in Membership.ROLE_PERMISSIONS.items():
            with self.subTest(role=role):
                self.assertLessEqual(set(permissions), set(Membership.Permission))

    def test_viewers_are_read_only_and_owners_can_do_everything(self):
        viewer = self.membership(Membership.Role.VIEWER)
        owner = self.membership(Membership.Role.OWNER)
        self.assertEqual(
            {p for p in Membership.Permission if viewer.has_perm(p)},
            {Membership.Permission.VIEW_PROJECT},
        )
        self.assertTrue(all(owner.has_perm(p) for p in Membership.Permission))

    def test_admins_change_tasks_like_members_and_little_else(self):
        admin = self.membership(Membership.Role.ADMIN)
        self.assertEqual(
            {p for p in Membership.Permission if admin.has_perm(p)},
            {
                Membership.Permission.VIEW_PROJECT,
                Membership.Permission.CHANGE_TASK,
                Membership.Permission.EDIT_BUDGET,
                Membership.Permission.ADD_DOCUMENT,
            },
        )

    def test_only_the_lead_edits_and_deletes(self):
        for permission in (
            Membership.Permission.EDIT_PROJECT,
            Membership.Permission.MANAGE_MEMBERS,
            Membership.Permission.EDIT_TASK,
            Membership.Permission.DELETE_TASK,
        ):
            for role, allowed in (
                (Membership.Role.OWNER, True),
                (Membership.Role.ADMIN, False),
                (Membership.Role.MEMBER, False),
                (Membership.Role.VIEWER, False),
            ):
                with self.subTest(permission=permission, role=role):
                    self.assertEqual(
                        self.membership(role).has_perm(permission), allowed
                    )

    def test_only_the_lead_adds_tasks(self):
        for role, allowed in (
            (Membership.Role.OWNER, True),
            (Membership.Role.ADMIN, False),
            (Membership.Role.MEMBER, False),
            (Membership.Role.VIEWER, False),
        ):
            with self.subTest(role=role):
                self.assertEqual(
                    self.membership(role).has_perm(Membership.Permission.ADD_TASK),
                    allowed,
                )

    def test_only_the_lead_decides_about_a_sent_task(self):
        for role, allowed in (
            (Membership.Role.OWNER, True),
            (Membership.Role.ADMIN, False),
            (Membership.Role.MEMBER, False),
            (Membership.Role.VIEWER, False),
        ):
            with self.subTest(role=role):
                self.assertEqual(
                    self.membership(role).has_perm(Membership.Permission.REVIEW_TASK),
                    allowed,
                )

    def test_only_the_lead_manages_checkpoints(self):
        for role, allowed in (
            (Membership.Role.OWNER, True),
            (Membership.Role.ADMIN, False),
            (Membership.Role.MEMBER, False),
            (Membership.Role.VIEWER, False),
        ):
            with self.subTest(role=role):
                self.assertEqual(
                    self.membership(role).has_perm(
                        Membership.Permission.MANAGE_CHECKPOINTS
                    ),
                    allowed,
                )

    def test_members_change_tasks_but_neither_add_nor_delete_them(self):
        member = self.membership(Membership.Role.MEMBER)
        self.assertEqual(
            {p for p in Membership.Permission if member.has_perm(p)},
            {
                Membership.Permission.VIEW_PROJECT,
                Membership.Permission.CHANGE_TASK,
                Membership.Permission.EDIT_BUDGET,
                Membership.Permission.ADD_DOCUMENT,
            },
        )

    def test_whoever_works_in_the_project_edits_its_budget(self):
        for role, allowed in (
            (Membership.Role.OWNER, True),
            (Membership.Role.ADMIN, True),
            (Membership.Role.MEMBER, True),
            (Membership.Role.VIEWER, False),
        ):
            with self.subTest(role=role):
                self.assertIs(
                    self.membership(role).has_perm(Membership.Permission.EDIT_BUDGET),
                    allowed,
                )

    def test_whoever_works_in_the_project_adds_documents(self):
        for role, allowed in (
            (Membership.Role.OWNER, True),
            (Membership.Role.ADMIN, True),
            (Membership.Role.MEMBER, True),
            (Membership.Role.VIEWER, False),
        ):
            with self.subTest(role=role):
                self.assertIs(
                    self.membership(role).has_perm(Membership.Permission.ADD_DOCUMENT),
                    allowed,
                )


class ProjectStatusTests(TestCase):
    def make_project(self, **fields):
        fields.setdefault("due_date", DUE)
        return Project.objects.create(name="Apollo", **fields)

    def test_a_new_project_is_active(self):
        self.assertEqual(self.make_project().status, Project.Status.ACTIVE)

    def test_is_overdue_once_the_deadline_has_passed_unless_it_is_finished(self):
        today = date.today()
        cases = (
            (today - timedelta(days=1), Project.Status.ACTIVE, True),
            (today - timedelta(days=1), Project.Status.PAUSED, True),
            (today - timedelta(days=1), Project.Status.FINISHED, False),
            (today, Project.Status.ACTIVE, False),
        )
        for due_date, status, expected in cases:
            with self.subTest(due_date=due_date, status=status):
                project = self.make_project(due_date=due_date, status=status)
                self.assertIs(project.is_overdue, expected)

    def test_a_new_project_starts_without_a_planned_budget(self):
        project = self.make_project()
        self.assertIsNone(project.planned_budget)
        project.planned_budget = Decimal("12500.50")
        project.save()
        project.refresh_from_db()
        # A sum of money is kept to the stotinka.
        self.assertEqual(project.planned_budget, Decimal("12500.50"))


class MemberStatusTests(TestCase):
    def test_a_new_participant_starts_active_and_without_responsibilities(self):
        user = User.objects.create_user("alice")
        project = Project.objects.create(name="Apollo", due_date=DUE)
        membership = project.memberships.create(user=user)
        self.assertEqual(membership.status, Membership.Status.ACTIVE)
        self.assertEqual(membership.responsibilities, "")


class DbConstraintTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice")
        self.project = Project.objects.create(name="Apollo", due_date=DUE)
        self.membership = self.project.memberships.create(user=self.user)
        self.task = Task.objects.create(project=self.project, title="Spec")

    def test_check_constraints_match_the_model_choices(self):
        for model, constraint_name, choices in (
            (Membership, "membership_role_valid", Membership.Role.values),
            (Membership, "membership_status_valid", Membership.Status.values),
            (Task, "task_status_valid", Task.Status.values),
            # No decision yet is an empty one.
            (Task, "task_review_decision_valid", ["", *Task.Review.values]),
            (Project, "project_status_valid", Project.Status.values),
            (Checkpoint, "checkpoint_status_valid", Checkpoint.Status.values),
            (Action, "action_verb_valid", Action.Verb.values),
        ):
            with self.subTest(model=model.__name__):
                constraint = next(
                    c for c in model._meta.constraints if c.name == constraint_name
                )
                self.assertEqual(constraint.condition.children[0][1], choices)

    def test_database_rejects_a_project_without_a_due_date(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Project.objects.filter(pk=self.project.pk).update(due_date=None)

    def test_database_rejects_unknown_project_statuses(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Project.objects.filter(pk=self.project.pk).update(status="archived")

    def test_database_rejects_unknown_roles(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.filter(pk=self.membership.pk).update(role="boss")

    def test_database_rejects_unknown_member_statuses(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Membership.objects.filter(pk=self.membership.pk).update(status="away")

    def test_database_rejects_unknown_task_statuses(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Task.objects.filter(pk=self.task.pk).update(status="later")

    def test_database_rejects_an_unknown_review_decision(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Task.objects.filter(pk=self.task.pk).update(review_decision="maybe")

    def test_database_rejects_an_unknown_checkpoint_status(self):
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Checkpoint.objects.filter(pk=checkpoint.pk).update(status="late")

    def test_database_rejects_an_unknown_verb(self):
        action = Action.objects.create(project=self.project, verb=Action.Verb.TASK_CREATED)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Action.objects.filter(pk=action.pk).update(verb="nonsense")
