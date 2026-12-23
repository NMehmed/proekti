import uuid
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver


class User(AbstractUser):
    """User profile. Carries the project memberships and assigned tasks."""

    # Given by an administrator; only project leads may create projects.
    is_project_lead = models.BooleanField(default=False)
    # Written by the user: what they are, so that the others in a project see it.
    position = models.CharField(max_length=100, blank=True)


class Project(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        FINISHED = "finished", "Finished"

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    # Required: every project has a deadline, and each project sets its own.
    due_date = models.DateField()
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE
    )
    # What the lead foresees to spend on the project, in euro; None until they say.
    planned_budget = models.DecimalField(
        max_digits=12, decimal_places=2, null=True, blank=True
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL, through="Membership", related_name="projects"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_projects",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # When the project itself was last saved; tasks and members are not counted here.
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Spelled out like Membership's role check; test_models keeps them in sync.
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "paused", "finished"]),
                name="project_status_valid",
            ),
        ]

    @property
    def is_overdue(self) -> bool:
        """The deadline has passed and the project is not finished."""
        return self.status != self.Status.FINISHED and self.due_date < date.today()

    def save(self, *args, **kwargs):
        is_new = self._state.adding
        with transaction.atomic():
            super().save(*args, **kwargs)
            # The creator starts out as the owner, so that a new project has one.
            if is_new and self.created_by_id:
                self.memberships.get_or_create(
                    user_id=self.created_by_id,
                    defaults={"role": Membership.Role.OWNER},
                )

    def __str__(self):
        return self.name


class Membership(models.Model):
    """A user's role in a project; one membership per user and project."""

    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"
        VIEWER = "viewer", "Viewer"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"

    class Permission(models.TextChoices):
        VIEW_PROJECT = "view_project", "View project"
        EDIT_PROJECT = "edit_project", "Edit project"
        DELETE_PROJECT = "delete_project", "Delete project"
        MANAGE_MEMBERS = "manage_members", "Manage members"
        ADD_TASK = "add_task", "Add task"
        EDIT_TASK = "edit_task", "Edit task"
        CHANGE_TASK = "change_task", "Change task"
        DELETE_TASK = "delete_task", "Delete task"
        REVIEW_TASK = "review_task", "Review task"
        MANAGE_CHECKPOINTS = "manage_checkpoints", "Manage checkpoints"
        EDIT_BUDGET = "edit_budget", "Edit budget"
        ADD_DOCUMENT = "add_document", "Add document"

    # One place says what a role may do, and the endpoints ask only this table:
    # the lead alone changes the project, its participants, its tasks and its
    # checkpoints, and whoever does a task says how far it is, edits the budget
    # and adds documents.
    ROLE_PERMISSIONS = {
        Role.OWNER: frozenset(Permission),
        Role.ADMIN: frozenset(
            {
                Permission.VIEW_PROJECT,
                Permission.CHANGE_TASK,
                Permission.EDIT_BUDGET,
                Permission.ADD_DOCUMENT,
            }
        ),
        Role.MEMBER: frozenset(
            {
                Permission.VIEW_PROJECT,
                Permission.CHANGE_TASK,
                Permission.EDIT_BUDGET,
                Permission.ADD_DOCUMENT,
            }
        ),
        Role.VIEWER: frozenset({Permission.VIEW_PROJECT}),
    }

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(
        max_length=20, choices=Role.choices, default=Role.MEMBER
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # What the participant is responsible for in the project; the lead writes it.
    responsibilities = models.TextField(blank=True)
    # Chosen by the participant themself, so that the others can see it.
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ACTIVE
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "project"], name="unique_membership_per_project"
            ),
            # The values are spelled out because Meta cannot see Role;
            # test_models checks that they stay equal to Role.values.
            models.CheckConstraint(
                condition=models.Q(role__in=["owner", "admin", "member", "viewer"]),
                name="membership_role_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["active", "inactive"]),
                name="membership_status_valid",
            ),
        ]

    def has_perm(self, permission: Permission) -> bool:
        """Whether the role grants this permission in the project."""
        return permission in self.ROLE_PERMISSIONS[self.role]

    def __str__(self):
        return f"{self.user} in {self.project} ({self.role})"


class Task(models.Model):
    """A unit of work in a project, optionally assigned to one user."""

    class Status(models.TextChoices):
        TODO = "todo", "To do"
        IN_PROGRESS = "in_progress", "In progress"
        DONE = "done", "Done"

    # What the lead decided about a task that was sent to them.
    class Review(models.TextChoices):
        APPROVED = "approved", "Approved"
        RETURNED = "returned", "Returned"

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="tasks"
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="tasks",
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.TODO
    )
    due_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    # When the assignee asked the lead to look at the finished task; None until then.
    review_requested_at = models.DateTimeField(null=True, blank=True)
    # The lead's decision about a sent task, and when it was given; empty before any.
    review_decision = models.CharField(
        max_length=20, choices=Review.choices, blank=True
    )
    review_decided_at = models.DateTimeField(null=True, blank=True)
    # What the assignee wrote about how the task was done; empty until they do.
    report = models.TextField(blank=True)
    # When the report was written; None while there is no report.
    report_at = models.DateTimeField(null=True, blank=True)
    # Who wrote it, so that a report stays theirs when the task changes hands;
    # None while there is no report, and once that account is gone.
    report_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="written_reports",
    )

    class Meta:
        constraints = [
            # Spelled out like Membership's role check; test_models keeps them in sync.
            models.CheckConstraint(
                condition=models.Q(status__in=["todo", "in_progress", "done"]),
                name="task_status_valid",
            ),
            # Spelled out the same way; an empty decision is no decision.
            models.CheckConstraint(
                condition=models.Q(review_decision__in=["", "approved", "returned"]),
                name="task_review_decision_valid",
            ),
        ]

    def clean(self):
        super().clean()
        self._check_assignee_is_member()

    def save(self, *args, **kwargs):
        # Validation doesn't run on save, so the assignee rule is applied here too.
        self._check_assignee_is_member()
        # The marks of a review last only as long as they hold.
        dropped = self._drop_review_marks_that_no_longer_hold()
        update_fields = kwargs.get("update_fields")
        if dropped and update_fields is not None:
            kwargs["update_fields"] = [
                *update_fields,
                *(field for field in dropped if field not in update_fields),
            ]
        super().save(*args, **kwargs)

    def _drop_review_marks_that_no_longer_hold(self):
        """A task waits for a review and keeps an approval only while it is done,
        and keeps a return only until it is done again. Says what it dropped.

        Only save() comes through here: a queryset's update() does not, so whoever
        changes a status that way drops the marks themself."""
        if self.status != self.Status.DONE:
            dropped = []
            if self.review_requested_at is not None:
                self.review_requested_at = None
                dropped.append("review_requested_at")
            if self.review_decision == self.Review.APPROVED:
                self.review_decision = ""
                self.review_decided_at = None
                dropped += ["review_decision", "review_decided_at"]
            return dropped
        if self.review_decision == self.Review.RETURNED:
            self.review_decision = ""
            self.review_decided_at = None
            return ["review_decision", "review_decided_at"]
        return []

    def _check_assignee_is_member(self):
        """An assignee has to be a member of the task's project."""
        if (
            self.assignee_id is not None
            and self.project_id is not None
            and not Membership.objects.filter(
                project_id=self.project_id, user_id=self.assignee_id
            ).exists()
        ):
            raise ValidationError(
                {"assignee": "The assignee must be a member of the project."}
            )

    def __str__(self):
        return self.title


class TaskComment(models.Model):
    """Something somebody says about a task; the note of a return is one too."""

    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    # Who said it; a deleted account leaves the comment, without an author.
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="task_comments",
    )
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        # What was said about a task reads in the order it was written.
        ordering = ["created_at", "pk"]

    def __str__(self):
        return f"{self.author or 'a deleted account'} on {self.task}"


class Checkpoint(models.Model):
    """A stage of a project: what it is to produce, who answers for it, by when,
    and the tasks that belong to it."""

    class Status(models.TextChoices):
        UNFINISHED = "unfinished", "Unfinished"
        FINISHED = "finished", "Finished"
        OVERDUE = "overdue", "Overdue"

    title = models.CharField(max_length=200)
    # What the stage is meant to produce.
    expected_result = models.TextField(blank=True)
    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="checkpoints"
    )
    # A participant of the project, answerable for the stage; may be left empty.
    responsible = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="checkpoints",
    )
    due_date = models.DateField(null=True, blank=True)
    # Said by the lead alone; a deadline that passes does not change it.
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.UNFINISHED
    )
    tasks = models.ManyToManyField(Task, blank=True, related_name="checkpoints")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            # Spelled out like Membership's role check; test_models keeps them in sync.
            models.CheckConstraint(
                condition=models.Q(status__in=["unfinished", "finished", "overdue"]),
                name="checkpoint_status_valid",
            ),
        ]

    def clean(self):
        super().clean()
        self._check_responsible_is_member()

    def save(self, *args, **kwargs):
        # Validation doesn't run on save, so the rule is applied here too.
        self._check_responsible_is_member()
        super().save(*args, **kwargs)

    def _check_responsible_is_member(self):
        """A responsible person has to be a member of the checkpoint's project."""
        if (
            self.responsible_id is not None
            and self.project_id is not None
            and not Membership.objects.filter(
                project_id=self.project_id, user_id=self.responsible_id
            ).exists()
        ):
            raise ValidationError(
                {"responsible": "The responsible person must be a member of the project."}
            )

    def __str__(self):
        return self.title


class BudgetItem(models.Model):
    """One line of a project's budget: what went, or goes, into one thing."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="budget_items"
    )
    name = models.CharField(max_length=200)
    # A sum in euro; a line that costs nothing is no line.
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    # Whoever changed it last, the making included; None once that account is gone.
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="budget_items",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount__gt=0), name="budget_item_amount_positive"
            ),
        ]
        # The lines of a budget read in the order they were made.
        ordering = ["created_at", "pk"]

    def __str__(self):
        return self.name


def document_path(instance, filename) -> str:
    """Where an uploaded file is kept: under its project, under a name of its
    own, so that no two files overwrite each other and no path comes along."""
    return f"documents/{instance.project_id}/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


# The most letters a version's note may have.
DOCUMENT_NOTE_MAX = 500


class Document(models.Model):
    """One version of a document of a project: a file on the server's disk."""

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="documents"
    )
    # The name it is listed and downloaded under; the file itself lies under a
    # name of its own.
    name = models.CharField(max_length=200)
    file = models.FileField(upload_to=document_path, max_length=255)
    # Its size in bytes.
    size = models.PositiveBigIntegerField()
    # Whoever uploaded it; None once that account is gone.
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # The line of versions this file belongs to; a document's versions share one.
    line = models.UUIDField(default=uuid.uuid4, editable=False)
    # Which version of the document this file is, from 1.
    version = models.PositiveIntegerField(default=1)
    # What whoever uploaded this version says changed; nothing for the first.
    note = models.CharField(max_length=DOCUMENT_NOTE_MAX, blank=True)
    # Whether this is the document's newest version, the one the list shows.
    is_newest = models.BooleanField(default=True)

    class Meta:
        # The documents of a project read newest first.
        ordering = ["-created_at", "-pk"]
        constraints = [
            # A document has one newest version, whoever adds one at the same
            # moment, and one version of each number.
            models.UniqueConstraint(
                fields=["line"],
                condition=models.Q(is_newest=True),
                name="document_one_newest_version",
            ),
            models.UniqueConstraint(fields=["line", "version"], name="document_version_unique"),
        ]

    def __str__(self):
        return self.name


class Action(models.Model):
    """Something somebody did in a project, written down as it happened: who,
    when, what, and what it changed from and to."""

    class Verb(models.TextChoices):
        PROJECT_CREATED = "project_created", "Project created"
        PROJECT_EDITED = "project_edited", "Project edited"
        MEMBER_ADDED = "member_added", "Member added"
        MEMBER_EDITED = "member_edited", "Member edited"
        MEMBER_REMOVED = "member_removed", "Member removed"
        TASK_CREATED = "task_created", "Task created"
        TASK_EDITED = "task_edited", "Task edited"
        TASK_REPORTED = "task_reported", "Task reported"
        TASK_REPORT_CLEARED = "task_report_cleared", "Task report cleared"
        TASK_SENT_FOR_REVIEW = "task_sent_for_review", "Task sent for review"
        TASK_APPROVED = "task_approved", "Task approved"
        TASK_RETURNED = "task_returned", "Task returned"
        TASK_COMMENTED = "task_commented", "Task commented"
        TASK_DELETED = "task_deleted", "Task deleted"
        CHECKPOINT_CREATED = "checkpoint_created", "Checkpoint created"
        CHECKPOINT_EDITED = "checkpoint_edited", "Checkpoint edited"
        CHECKPOINT_DELETED = "checkpoint_deleted", "Checkpoint deleted"
        BUDGET_ITEM_ADDED = "budget_item_added", "Budget item added"
        BUDGET_ITEM_EDITED = "budget_item_edited", "Budget item edited"
        BUDGET_ITEM_DELETED = "budget_item_deleted", "Budget item deleted"
        DOCUMENT_UPLOADED = "document_uploaded", "Document uploaded"
        DOCUMENT_NEW_VERSION = "document_new_version", "Document new version"
        DOCUMENT_DELETED = "document_deleted", "Document deleted"

    project = models.ForeignKey(
        Project, on_delete=models.CASCADE, related_name="actions"
    )
    # Who did it; a deleted account leaves the entry, without an author.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actions",
    )
    verb = models.CharField(max_length=40, choices=Verb.choices)
    # The name of what it was done to, as it was then; it stays after the thing is gone.
    target_title = models.CharField(max_length=200, blank=True)
    # For each field that changed, its value before and after, as text or nothing.
    changes = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            # Spelled out like Membership's role check; test_models keeps them in sync.
            models.CheckConstraint(
                condition=models.Q(
                    verb__in=[
                        "project_created",
                        "project_edited",
                        "member_added",
                        "member_edited",
                        "member_removed",
                        "task_created",
                        "task_edited",
                        "task_reported",
                        "task_report_cleared",
                        "task_sent_for_review",
                        "task_approved",
                        "task_returned",
                        "task_commented",
                        "task_deleted",
                        "checkpoint_created",
                        "checkpoint_edited",
                        "checkpoint_deleted",
                        "budget_item_added",
                        "budget_item_edited",
                        "budget_item_deleted",
                        "document_uploaded",
                        "document_new_version",
                        "document_deleted",
                    ]
                ),
                name="action_verb_valid",
            ),
        ]

    def __str__(self):
        return f"{self.verb} by {self.actor}"


@receiver(post_delete, sender=Membership)
def unassign_leaving_member(instance, using, **kwargs):
    """Keep the assignee rule true when a member leaves a project, and the same
    rule for the stages they were answerable for: those stay without a person."""
    Task.objects.using(using).filter(
        project_id=instance.project_id, assignee_id=instance.user_id
    ).update(assignee=None)
    Checkpoint.objects.using(using).filter(
        project_id=instance.project_id, responsible_id=instance.user_id
    ).update(responsible=None)


@receiver(post_delete, sender=Document)
def remove_the_file(instance, **kwargs):
    """A document's file goes with its row, whether that row or the whole
    project is deleted."""
    instance.file.delete(save=False)
