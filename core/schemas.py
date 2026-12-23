from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Literal

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from ninja import Field, Schema
from pydantic import field_validator, model_validator

from .models import Action, Checkpoint, Membership, Project, Task


class UserCreateIn(Schema):
    username: str = Field(min_length=1, max_length=150)
    email: str = Field(default="", max_length=254)
    password: str

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        # Applies the validators from AUTH_PASSWORD_VALIDATORS.
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise ValueError("; ".join(exc.messages)) from exc
        return value


class UserOut(Schema):
    id: int
    username: str
    email: str
    first_name: str
    last_name: str
    position: str
    is_project_lead: bool


class UserUpdateIn(Schema):
    """The personal information a user may edit; the username is not part of it.
    Each field is optional: what is left out stays as it is."""

    first_name: str | None = Field(default=None, max_length=150)
    last_name: str | None = Field(default=None, max_length=150)
    email: str | None = Field(default=None, max_length=254)
    position: str | None = Field(default=None, max_length=100)

    @field_validator("first_name", "last_name", "email", "position", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A name of spaces is no name, and an address does not start with one.
        return value.strip() if isinstance(value, str) else value

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        # Empty is fine: the email is optional.
        if value:
            try:
                validate_email(value)
            except DjangoValidationError as exc:
                raise ValueError("; ".join(exc.messages)) from exc
        return value


class UserOptionOut(Schema):
    """A user as offered for adding to a project: names and emails stay private."""

    id: int
    username: str


class ProjectLeadOut(Schema):
    """Who leads a project, as everybody who sees the project may know them;
    the email is not part of it."""

    id: int
    username: str
    first_name: str
    last_name: str


class CsrfOut(Schema):
    csrf_token: str


class LoginIn(Schema):
    username: str
    password: str


class ProjectIn(Schema):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    due_date: date

    @field_validator("name", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A name of spaces is no name.
        return value.strip() if isinstance(value, str) else value

    @field_validator("due_date")
    @classmethod
    def check_due_date(cls, value: date) -> date:
        # A new project cannot already be overdue.
        if value < date.today():
            raise ValueError("The due date cannot be in the past.")
        return value


class ProjectOut(Schema):
    id: int
    name: str
    description: str
    due_date: date
    status: Project.Status
    is_overdue: bool
    # A sum in euro with both places of the cents; None until the lead sets it.
    planned_budget: Decimal | None
    created_at: datetime


class ProjectUpdateIn(Schema):
    """What the project lead may change of a project; each field is optional."""

    status: Project.Status | None = None
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    due_date: date | None = None
    # The sum the lead foresees to spend; sending null takes the budget away.
    planned_budget: Decimal | None = Field(
        default=None, ge=0, max_digits=12, decimal_places=2
    )

    @field_validator("name", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A name of spaces is no name.
        return value.strip() if isinstance(value, str) else value

    @field_validator("planned_budget")
    @classmethod
    def both_places(cls, value: Decimal | None) -> Decimal | None:
        # Said with both places of the cents, whether it came as "0.5" or 0.5.
        return None if value is None else value.quantize(Decimal("0.01"))


class ProjectWithRoleOut(ProjectOut):
    """A project as one user sees it: their role in it and the project's lead.

    The role is None for a lead who is allowed to look into the project but is not in it.
    """

    role: Membership.Role | None
    lead: ProjectLeadOut | None
    # The share of the project's tasks that are finished, in whole percent.
    progress: int
    # When something last happened in the project.
    last_activity_at: datetime


class MembershipIn(Schema):
    user_id: int
    role: Membership.Role = Membership.Role.MEMBER


class MembershipOut(Schema):
    id: int
    user: UserOut
    project_id: int
    role: Membership.Role
    responsibilities: str
    status: Membership.Status


class MemberUpdateIn(Schema):
    """What may change on a participant: their status by themselves, their
    responsibilities by the lead. Each field is optional."""

    status: Membership.Status | None = None
    responsibilities: str | None = Field(default=None, max_length=2000)


class MemberDetailsOut(MembershipOut):
    """A participant with what they do in the project: a row of the members list."""

    task_count: int
    done_tasks: int
    # The share of their tasks that are finished, in whole percent.
    progress: int
    # When a task of theirs last changed, or else when they were added.
    last_activity_at: datetime


class TaskIn(Schema):
    """Body for creating a task; the project comes from the URL path."""

    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    assignee_id: int | None = None
    status: Task.Status = Task.Status.TODO
    due_date: date | None = None


class TaskUpdateIn(Schema):
    """Body for changing a task; every field that is left out stays as it is."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    assignee_id: int | None = None
    status: Task.Status | None = None
    due_date: date | None = None
    # The assignee's account of how the task was done; null is refused, as with
    # the other texts, and an empty one empties the field.
    report: str | None = Field(default=None, max_length=5000)

    @field_validator("report", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A report of spaces is no report.
        return value.strip() if isinstance(value, str) else value


class TaskOut(Schema):
    id: int
    project_id: int
    title: str
    description: str
    status: Task.Status
    due_date: date | None
    assignee: UserOut | None
    created_at: datetime
    updated_at: datetime
    review_requested_at: datetime | None
    # An empty decision is no decision yet.
    review_decision: Literal["", Task.Review.APPROVED, Task.Review.RETURNED]
    review_decided_at: datetime | None
    report: str
    report_at: datetime | None
    # Who wrote it, so that a report stays theirs when the task changes hands;
    # None while there is no report.
    report_by: UserOut | None
    # Said of a task that is not done: whether its deadline is near, and whether
    # it has passed. A finished task is not reminded of.
    is_due_soon: bool = False
    is_overdue: bool = False

    @model_validator(mode="after")
    def say_whether_the_deadline_is_near(self) -> "TaskOut":
        if self.status != Task.Status.DONE and self.due_date is not None:
            today = date.today()
            self.is_overdue = self.due_date < today
            self.is_due_soon = (
                today
                <= self.due_date
                <= today + timedelta(days=settings.TASK_DUE_SOON_DAYS)
            )
        return self


class WaitingTaskOut(TaskOut):
    """A task of the signed-in user that waits: it is not done and its deadline
    is near or has passed. It comes with the project it belongs to."""

    project_name: str
    # Whole days since the deadline passed; 0 while it has not.
    days_overdue: int = Field(default=0, ge=0)


class LatestReportOut(Schema):
    """The report a participant wrote most recently, on the task it belongs to."""

    task_id: int
    title: str
    status: Task.Status
    # Whether that task waits for the lead, and what the lead decided about it.
    review_requested_at: datetime | None
    review_decision: Literal["", Task.Review.APPROVED, Task.Review.RETURNED]
    report: str
    report_at: datetime


class WaitingReportOut(Schema):
    """A finished task that waits for the lead to look at it."""

    task_id: int
    title: str
    assignee: UserOut | None
    report: str
    review_requested_at: datetime


class ParticipantReportsOut(Schema):
    """A participant of the project on the lead's overview of reports."""

    id: int
    user: UserOut
    role: Membership.Role
    # How many tasks they have in the project, and how many of them carry a report.
    task_count: int
    reported_tasks: int
    # None when nothing they were assigned carries a report.
    latest_report: LatestReportOut | None


class ReportsOut(Schema):
    """The lead's overview of the reports in a project."""

    waiting: list[WaitingReportOut]
    participants: list[ParticipantReportsOut]


class TaskDecisionIn(Schema):
    """The lead's answer to a task that waits for review; a return says what to correct."""

    decision: Task.Review
    comment: str = Field(default="", max_length=2000)

    @field_validator("comment", mode="before")
    @classmethod
    def cut_space(cls, value):
        return value.strip() if isinstance(value, str) else value


class TaskCommentIn(Schema):
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A comment of spaces is no comment.
        return value.strip() if isinstance(value, str) else value


class TaskCommentOut(Schema):
    id: int
    task_id: int
    # Null for an account that has since been deleted.
    author: UserOut | None
    text: str
    created_at: datetime


class CheckpointIn(Schema):
    """Body for creating a checkpoint; the project comes from the URL path."""

    title: str = Field(min_length=1, max_length=200)
    expected_result: str = ""
    responsible_id: int | None = None
    due_date: date | None = None
    status: Checkpoint.Status = Checkpoint.Status.UNFINISHED
    task_ids: list[int] = []

    @field_validator("title", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A name of spaces is no name.
        return value.strip() if isinstance(value, str) else value

    @field_validator("due_date")
    @classmethod
    def check_due_date(cls, value: date | None) -> date | None:
        # A new checkpoint cannot already be past its deadline, like a new project.
        if value is not None and value < date.today():
            raise ValueError("The due date cannot be in the past.")
        return value


class CheckpointUpdateIn(Schema):
    """What the project lead may change of a checkpoint; each field is optional.
    The responsible person, the date and the tasks may be emptied; the name,
    the expected result and the status cannot."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    expected_result: str | None = None
    responsible_id: int | None = None
    due_date: date | None = None
    status: Checkpoint.Status | None = None
    task_ids: list[int] | None = None

    @field_validator("title", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A name of spaces is no name.
        return value.strip() if isinstance(value, str) else value


class CheckpointTaskOut(Schema):
    """A task on a checkpoint, as far as the checkpoint shows it."""

    id: int
    title: str
    status: Task.Status


class CheckpointOut(Schema):
    """A checkpoint of a project, with its tasks and how far they are."""

    id: int
    project_id: int
    title: str
    expected_result: str
    responsible: UserOut | None
    due_date: date | None
    status: Checkpoint.Status
    tasks: list[CheckpointTaskOut]
    done_tasks: int
    # The share of its tasks that are finished, in whole percent.
    progress: int
    # Whether the deadline has passed; it says nothing about the status, which
    # is the lead's word alone.
    is_past_due: bool


class BudgetItemIn(Schema):
    """Body for adding a line to the budget of a project."""

    name: str = Field(min_length=1, max_length=200)
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)

    @field_validator("name", mode="before")
    @classmethod
    def cut_space(cls, value):
        # A name of spaces is no name.
        return value.strip() if isinstance(value, str) else value

    @field_validator("amount")
    @classmethod
    def both_places(cls, value: Decimal | None) -> Decimal | None:
        # Said with both places of the cents, whether it came as "0.5" or 0.5.
        return None if value is None else value.quantize(Decimal("0.01"))


class BudgetItemUpdateIn(BudgetItemIn):
    """What may change on a line of the budget; each field is optional, and
    neither can be emptied."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)


class BudgetItemOut(Schema):
    """One line of a project's budget."""

    id: int
    project_id: int
    name: str
    # A sum in euro, said with both places of the cents.
    amount: Decimal
    # Whoever changed it last, the making included; null for an account that has
    # since been deleted.
    updated_by: UserOut | None
    created_at: datetime
    updated_at: datetime

    @field_validator("amount")
    @classmethod
    def both_places(cls, value: Decimal) -> Decimal:
        return value.quantize(Decimal("0.01"))


class BudgetOut(Schema):
    """The budget of a project: its lines, what they come to, and what is left
    of what was planned."""

    items: list[BudgetItemOut]
    # The sum of the lines, "0.00" without any.
    total: Decimal
    planned_budget: Decimal | None
    # What was planned minus the total: below zero once more was spent, and
    # None while nothing is planned.
    remaining: Decimal | None

    @field_validator("total", "remaining")
    @classmethod
    def both_places(cls, value: Decimal | None) -> Decimal | None:
        return None if value is None else value.quantize(Decimal("0.01"))


class DocumentOut(Schema):
    """One document of a project, as its newest version; its older versions are asked for by themselves."""

    id: int
    project_id: int
    # The name it is listed and downloaded under.
    name: str
    # Its size in bytes.
    size: int
    # Whoever uploaded it; None once that account is gone.
    uploaded_by: UserOut | None
    created_at: datetime
    # Which version of the document this is, from 1.
    version: int


class DocumentVersionOut(Schema):
    """One version of a document, as the list of its versions names it."""

    id: int
    # Which version of the document this is, from 1.
    version: int
    # Its size in bytes.
    size: int
    # Whoever uploaded it; None once that account is gone.
    uploaded_by: UserOut | None
    created_at: datetime
    # What whoever uploaded it says changed; nothing for the first version.
    note: str


class ActionChangeOut(Schema):
    """What one field of a thing was before and after; nothing when it was empty."""

    field: str
    old: str | None
    new: str | None


class ActionOut(Schema):
    """One line of a project's history."""

    id: int
    project_id: int
    # Null for an account that has since been deleted.
    actor: UserOut | None
    verb: Action.Verb
    # The name of what it was done to, as it was then.
    target_title: str
    changes: list[ActionChangeOut]
    created_at: datetime
