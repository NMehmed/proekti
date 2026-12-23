from datetime import date
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Max, Prefetch, Q
from django.http import FileResponse
from django.middleware.csrf import get_token
from django.utils import timezone
from ninja import File, Form, NinjaAPI, Router
from ninja.errors import HttpError
from ninja.files import UploadedFile
from ninja.security import django_auth
from ninja.utils import check_csrf

from . import login_attempts, schemas
from .models import (
    Action,
    BudgetItem,
    Checkpoint,
    DOCUMENT_NOTE_MAX,
    Document,
    Membership,
    Project,
    Task,
    TaskComment,
)

User = get_user_model()

api = NinjaAPI(title="Projects API", auth=django_auth)

auth_router = Router(tags=["auth"])
users_router = Router(tags=["users"])
projects_router = Router(tags=["projects"])
tasks_router = Router(tags=["tasks"])


@api.exception_handler(DjangoValidationError)
def on_model_validation_error(request, exc: DjangoValidationError):
    """Model errors get the same shape as Ninja's request validation errors."""
    errors_by_field = (
        exc.message_dict if hasattr(exc, "error_dict") else {"__all__": exc.messages}
    )
    errors = [
        {"type": "value_error", "loc": ["body", "payload", field], "msg": message}
        for field, messages in errors_by_field.items()
        for message in messages
    ]
    return api.create_response(request, {"detail": errors}, status=422)


def require_csrf_token(request):
    """Cookie auth checks CSRF itself; anonymous endpoints have to ask for it."""
    if check_csrf(request):
        raise HttpError(403, "CSRF check Failed.")


def acting_membership(request, project_id: int) -> Membership:
    """The requesting user's membership, for a write. A project they cannot even see
    stays invisible (404); a lead who may only look into it is told so (403)."""
    membership = (
        Membership.objects.select_related("project")
        .filter(project_id=project_id, user=request.auth)
        .first()
    )
    if membership is not None:
        return membership
    if request.auth.is_project_lead and Project.objects.filter(pk=project_id).exists():
        raise HttpError(403, "Only participants can change a project.")
    raise HttpError(404, "Project not found.")


def project_with_role(
    project: Project, role, lead=None, progress=0, last_activity=None
) -> dict:
    """A project as one user sees it: their role in it, the lead, how far it is."""
    return {
        **schemas.ProjectOut.model_validate(project).model_dump(),
        "role": role,
        # Who leads it, as everybody who sees the project may know them; no email.
        "lead": {
            "id": lead.pk,
            "username": lead.username,
            "first_name": lead.first_name,
            "last_name": lead.last_name,
        }
        if lead
        else None,
        "progress": progress,
        "last_activity_at": last_activity,
    }


def share_in_percent(done: int, total: int) -> int:
    """The share of finished work, in whole percent, counted down:
    a hundred says that everything is done."""
    return 100 * done // total if total else 0


def project_progress(project_ids) -> dict:
    """How far along each project is, by id: its finished tasks as a share of all."""
    progress = {}
    for counts in (
        Task.objects.filter(project_id__in=project_ids)
        .values("project_id")
        .annotate(
            total=Count("pk"), done=Count("pk", filter=Q(status=Task.Status.DONE))
        )
    ):
        progress[counts["project_id"]] = share_in_percent(
            counts["done"], counts["total"]
        )
    return progress


def member_task_counts(project_id: int) -> dict:
    """What each participant has on their plate in a project, by user id:
    the tasks, the finished ones and when one of them last changed."""
    counts = {}
    for row in (
        Task.objects.filter(project_id=project_id, assignee__isnull=False)
        .values("assignee_id")
        .annotate(
            total=Count("pk"),
            done=Count("pk", filter=Q(status=Task.Status.DONE)),
            last_change=Max("updated_at"),
        )
    ):
        counts[row["assignee_id"]] = (row["total"], row["done"], row["last_change"])
    return counts


def member_details(membership: Membership, plate=None) -> dict:
    """A participant as the members list shows them, with their tasks and activity."""
    total, done, last_change = plate or (0, 0, None)
    if last_change:
        activity = max(last_change, membership.created_at)
    else:
        # Somebody without tasks was last active when they were added.
        activity = membership.created_at
    return {
        **schemas.MembershipOut.model_validate(membership).model_dump(),
        "task_count": total,
        "done_tasks": done,
        "progress": share_in_percent(done, total),
        "last_activity_at": activity,
    }


def tasks_of_project(project_id: int, task_ids) -> list[Task]:
    """The tasks named, which all have to belong to the project; they come in
    the order of the task list."""
    wanted = list(dict.fromkeys(task_ids))
    tasks = list(
        Task.objects.filter(pk__in=wanted, project_id=project_id).order_by(
            "created_at", "pk"
        )
    )
    if len(tasks) != len(wanted):
        raise DjangoValidationError(
            {"task_ids": ["The tasks must belong to this project."]}
        )
    return tasks


def checkpoint_details(checkpoint: Checkpoint, tasks=None) -> dict:
    """A checkpoint as the project page shows it: its tasks and how far they are."""
    tasks = list(checkpoint.tasks.all() if tasks is None else tasks)
    done = sum(task.status == Task.Status.DONE for task in tasks)
    return {
        "id": checkpoint.pk,
        "project_id": checkpoint.project_id,
        "title": checkpoint.title,
        "expected_result": checkpoint.expected_result,
        "responsible": (
            schemas.UserOut.model_validate(checkpoint.responsible).model_dump()
            if checkpoint.responsible_id
            else None
        ),
        "due_date": checkpoint.due_date,
        "status": checkpoint.status,
        "tasks": [
            {"id": task.pk, "title": task.title, "status": task.status} for task in tasks
        ],
        "done_tasks": done,
        "progress": share_in_percent(done, len(tasks)),
        # A fact about the date, not about the status, which is the lead's word alone.
        "is_past_due": checkpoint.due_date is not None
        and checkpoint.due_date < date.today(),
    }


def budget_details(project: Project, hide_emails=False) -> dict:
    """The budget of a project as it is shown: its lines in the order they were
    made, what they come to, and what is left of what was planned."""
    items = [
        schemas.BudgetItemOut.model_validate(item).model_dump()
        for item in project.budget_items.select_related("updated_by")
    ]
    if hide_emails:
        # A lead who is not in the project does not get the emails.
        items = without_emails(items, "updated_by")
    # Counted line by line, so that no cent is lost on the way.
    total = sum((item["amount"] for item in items), Decimal("0.00"))
    planned = project.planned_budget
    return {
        "items": items,
        "total": total,
        "planned_budget": planned,
        "remaining": planned - total if planned is not None else None,
    }


# How much of a text the history keeps; the whole of it stays where it was written.
KEPT_TEXT = 200


def person(user) -> str:
    """A user as the history names them: the name they filled in with the
    username, or else the username alone."""
    name = f"{user.first_name} {user.last_name}".strip()
    if name and name != user.username:
        return f"{name} (@{user.username})"
    return user.username


def kept(value) -> str | None:
    """What the history keeps of a value: a date as its day, text cut short,
    and nothing as nothing."""
    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:KEPT_TEXT] or None


def changes_between(before: dict, after: dict) -> list[dict]:
    """What differs between how a thing was and how it is, field by field, in
    the form the history keeps; a field that was sent as it already was is no change."""
    return [
        {"field": field, "old": kept(before[field]), "new": kept(after[field])}
        for field in before
        if kept(before[field]) != kept(after[field])
    ]


def log_action(project_id: int, actor, verb, target_title="", changes=None) -> None:
    """Write down what somebody just did in a project; the history keeps it."""
    Action.objects.create(
        project_id=project_id,
        actor=actor,
        verb=verb,
        target_title=target_title[:KEPT_TEXT],
        changes=changes or [],
    )


def project_last_activity(project_ids) -> dict:
    """When something last happened in each project, by id.

    That is the project's own last save, or else a task, a checkpoint, a line
    of the budget or a document being made or changed, or else a participant
    being added.

    Deleting is not seen here, because the row is gone; so every endpoint that
    deletes something in a project touches the project's own updated_at.
    """
    latest = dict(
        Project.objects.filter(pk__in=project_ids).values_list("pk", "updated_at")
    )
    for model, moment in (
        (Task, "updated_at"),
        (Checkpoint, "updated_at"),
        (BudgetItem, "updated_at"),
        (Document, "created_at"),
        (Membership, "created_at"),
    ):
        for project_id, happened in (
            model.objects.filter(project_id__in=project_ids)
            .values_list("project_id")
            .annotate(happened=Max(moment))
        ):
            latest[project_id] = max(latest[project_id], happened)
    return latest


def project_leads(project_ids) -> dict:
    """The lead of each project by id: its owner, or else whoever made it."""
    leads = {}
    for membership in (
        Membership.objects.filter(project_id__in=project_ids, role=Membership.Role.OWNER)
        .select_related("user")
        .order_by("pk")
    ):
        leads.setdefault(membership.project_id, membership.user)
    in_the_project = Membership.objects.filter(
        project_id__in=project_ids
    ).values_list("project_id", "user_id")
    for project in Project.objects.filter(pk__in=project_ids).select_related("created_by"):
        # Whoever made a project leads it while they are still in it.
        if project.created_by and (project.pk, project.created_by_id) in in_the_project:
            leads.setdefault(project.pk, project.created_by)
    return leads


def visible_project(request, project_id: int):
    """The project and the user's membership in it; a lead may look into any project."""
    membership = (
        Membership.objects.select_related("project")
        .filter(project_id=project_id, user=request.auth)
        .first()
    )
    if membership is not None:
        return membership.project, membership
    if request.auth.is_project_lead:
        try:
            return Project.objects.get(pk=project_id), None
        except Project.DoesNotExist:
            pass
    raise HttpError(404, "Project not found.")


def without_emails(rows, key):
    """The same members or tasks with the emails blanked, for a lead who is
    only looking into a project: they see who people are, not how to reach them."""
    return [
        {**row, key: {**row[key], "email": ""} if row.get(key) else None}
        for row in rows
    ]


def renamed_validation_error(
    exc: DjangoValidationError, renames: dict
) -> DjangoValidationError:
    """Move model errors onto the request fields, e.g. assignee -> assignee_id."""
    errors_by_field = {
        renames.get(field, field): messages
        for field, messages in exc.message_dict.items()
    }
    return DjangoValidationError(errors_by_field)


@auth_router.get("/csrf", response=schemas.CsrfOut, auth=None)
def csrf_token(request):
    # get_token() also asks Django to set the CSRF cookie on this response.
    return {"csrf_token": get_token(request)}


@auth_router.post("/register", response={201: schemas.UserOut}, auth=None)
def register(request, payload: schemas.UserCreateIn):
    require_csrf_token(request)
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                payload.username, payload.email, payload.password
            )
            login(request, user)
    except IntegrityError:
        raise HttpError(409, "This username is already taken.") from None
    return 201, user


@auth_router.post("/login", response=schemas.UserOut, auth=None)
def user_login(request, payload: schemas.LoginIn):
    require_csrf_token(request)
    if login_attempts.is_blocked(payload.username):
        raise HttpError(429, login_attempts.blocked_message())
    user = authenticate(
        request, username=payload.username, password=payload.password
    )
    if user is None:
        login_attempts.count_failure(payload.username)
        raise HttpError(401, "Incorrect username or password.")
    login_attempts.forget(payload.username)
    login(request, user)
    return user


@auth_router.post("/logout", response={204: None})
def user_logout(request):
    logout(request)
    return 204, None


@auth_router.get("/me", response=schemas.UserOut)
def current_user(request):
    return request.auth


@auth_router.patch("/me", response=schemas.UserOut)
def update_current_user(request, payload: schemas.UserUpdateIn):
    """Fills in the profile so that the others in a project see who this is."""
    user = request.auth
    # Only what was sent is changed; nothing here may be emptied with null.
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HttpError(400, "Nothing to change.")
    for field, value in changes.items():
        if value is None:
            raise DjangoValidationError({field: ["This field cannot be null."]})
        setattr(user, field, value)
    user.save(update_fields=list(changes))
    return user


@users_router.get("", response=list[schemas.UserOptionOut])
def list_users(request):
    # Names and emails stay private: anyone can register and reach this list.
    return User.objects.filter(is_active=True).order_by("username")


@projects_router.get("", response=list[schemas.ProjectWithRoleOut])
def list_projects(request):
    if request.auth.is_project_lead:
        # A lead follows the whole platform, also the projects they are not in.
        projects = list(Project.objects.order_by("name"))
    else:
        projects = list(
            Project.objects.filter(memberships__user=request.auth).order_by("name")
        )
    my_roles = {m.project_id: m.role for m in request.auth.memberships.all()}
    leads = project_leads([project.pk for project in projects])
    progress = project_progress([project.pk for project in projects])
    activity = project_last_activity([project.pk for project in projects])
    return [
        project_with_role(
            project,
            my_roles.get(project.pk),
            leads.get(project.pk),
            progress.get(project.pk, 0),
            activity.get(project.pk),
        )
        for project in projects
    ]


@projects_router.post("", response={201: schemas.ProjectWithRoleOut})
def create_project(request, payload: schemas.ProjectIn):
    if not request.auth.is_project_lead:
        raise HttpError(403, "Only project leads can create projects.")
    # Project.save() makes the creator the owner.
    with transaction.atomic():
        project = Project.objects.create(
            **payload.model_dump(), created_by=request.auth
        )
        # The history of a project starts with its making.
        log_action(project.pk, request.auth, Action.Verb.PROJECT_CREATED, project.name)
    return 201, project_with_role(
        project, Membership.Role.OWNER, request.auth, last_activity=project.updated_at
    )


@projects_router.get("/{project_id}", response=schemas.ProjectWithRoleOut)
def get_project(request, project_id: int):
    project, membership = visible_project(request, project_id)
    lead = project_leads([project.pk]).get(project.pk)
    role = membership.role if membership else None
    progress = project_progress([project.pk]).get(project.pk, 0)
    activity = project_last_activity([project.pk]).get(project.pk)
    return project_with_role(project, role, lead, progress, activity)


@projects_router.patch("/{project_id}", response=schemas.ProjectWithRoleOut)
def update_project(request, project_id: int, payload: schemas.ProjectUpdateIn):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.EDIT_PROJECT):
        raise HttpError(403, "Only the project lead can change the project.")
    project = membership.project
    changes = payload.model_dump(exclude_none=True)
    # A budget sent as null is not "nothing sent": it takes the budget away.
    if "planned_budget" in payload.model_fields_set and payload.planned_budget is None:
        changes["planned_budget"] = None
    if not changes:
        raise HttpError(400, "Nothing to change.")
    # A deadline that has already passed may stay, but cannot be chosen anew.
    if (
        "due_date" in changes
        and changes["due_date"] != project.due_date
        and changes["due_date"] < date.today()
    ):
        raise DjangoValidationError(
            {"due_date": ["The due date cannot be in the past."]}
        )
    # How the project was, for the history.
    before = {field: getattr(project, field) for field in changes}
    for field, value in changes.items():
        setattr(project, field, value)
    made = changes_between(
        before, {field: getattr(project, field) for field in changes}
    )
    # Saving counts as activity, so the moment goes into the same update.
    with transaction.atomic():
        project.save(update_fields=[*changes, "updated_at"])
        if made:
            log_action(
                project.pk, request.auth, Action.Verb.PROJECT_EDITED, project.name, made
            )
    return project_with_role(
        project,
        membership.role,
        project_leads([project.pk]).get(project.pk),
        project_progress([project.pk]).get(project.pk, 0),
        project_last_activity([project.pk]).get(project.pk),
    )


@projects_router.delete("/{project_id}", response={204: None})
def delete_project(request, project_id: int):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.DELETE_PROJECT):
        raise HttpError(403, "Only the project lead can delete the project.")
    # Tasks and memberships go with the project; the people stay.
    membership.project.delete()
    return 204, None


@projects_router.get("/{project_id}/members", response=list[schemas.MemberDetailsOut])
def list_members(request, project_id: int):
    _, requester = visible_project(request, project_id)
    counts = member_task_counts(project_id)
    members = [
        member_details(member, counts.get(member.user_id))
        for member in (
            Membership.objects.filter(project_id=project_id)
            .select_related("user")
            .order_by("user__username")
        )
    ]
    # A lead who is not in the project does not get the participants' emails.
    return members if requester is not None else without_emails(members, "user")


@projects_router.post("/{project_id}/members", response={201: schemas.MembershipOut})
def add_member(request, project_id: int, payload: schemas.MembershipIn):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.MANAGE_MEMBERS):
        raise HttpError(403, "Only the project lead can add members.")
    # Every project has one lead, so the lead's own role is not handed out.
    if payload.role == Membership.Role.OWNER:
        raise HttpError(403, "A project has one lead.")
    if not User.objects.filter(pk=payload.user_id, is_active=True).exists():
        raise HttpError(422, "Unknown user.")
    try:
        with transaction.atomic():
            new_member = Membership.objects.create(
                project_id=project_id, user_id=payload.user_id, role=payload.role
            )
            log_action(
                project_id, request.auth, Action.Verb.MEMBER_ADDED, person(new_member.user)
            )
    except IntegrityError:
        raise HttpError(409, "This user is already a member of the project.") from None
    return 201, new_member


@projects_router.delete("/{project_id}/members/{member_id}", response={204: None})
def remove_member(request, project_id: int, member_id: int):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.MANAGE_MEMBERS):
        raise HttpError(403, "Only the project lead can remove members.")
    try:
        leaving = Membership.objects.get(pk=member_id, project_id=project_id)
    except Membership.DoesNotExist:
        raise HttpError(404, "Member not found.") from None
    # Every project has to keep its lead.
    if leaving.role == Membership.Role.OWNER:
        raise HttpError(403, "The project lead cannot be removed.")
    # The name is taken first: the membership is about to go.
    name = person(leaving.user)
    # Deleting the membership unassigns the tasks this person had in the project,
    # and a participant leaving is something that happened in the project.
    with transaction.atomic():
        leaving.delete()
        Project.objects.filter(pk=project_id).update(updated_at=timezone.now())
        log_action(project_id, request.auth, Action.Verb.MEMBER_REMOVED, name)
    return 204, None


@projects_router.patch(
    "/{project_id}/members/{member_id}", response=schemas.MemberDetailsOut
)
def update_member(
    request, project_id: int, member_id: int, payload: schemas.MemberUpdateIn
):
    mine = acting_membership(request, project_id)
    try:
        member = Membership.objects.select_related("user").get(
            pk=member_id, project_id=project_id
        )
    except Membership.DoesNotExist:
        raise HttpError(404, "Member not found.") from None
    changes = payload.model_dump(exclude_none=True)
    if not changes:
        raise HttpError(400, "Nothing to change.")
    # Each field has one author: the status is the participant's own say,
    # the responsibilities are the lead's.
    if "status" in changes and member.pk != mine.pk:
        raise HttpError(403, "Only participants can change their own status.")
    if "responsibilities" in changes and not mine.has_perm(
        Membership.Permission.MANAGE_MEMBERS
    ):
        raise HttpError(403, "Only the project lead can set responsibilities.")
    # How the participant was, for the history.
    before = {field: getattr(member, field) for field in changes}
    for field, value in changes.items():
        setattr(member, field, value)
    made = changes_between(
        before, {field: getattr(member, field) for field in changes}
    )
    # The lead writing what somebody is responsible for is something that
    # happened in the project, so both go together.
    with transaction.atomic():
        member.save(update_fields=list(changes))
        if "responsibilities" in changes:
            Project.objects.filter(pk=project_id).update(updated_at=timezone.now())
        if made:
            log_action(
                project_id,
                request.auth,
                Action.Verb.MEMBER_EDITED,
                person(member.user),
                made,
            )
    return member_details(member, member_task_counts(project_id).get(member.user_id))


@projects_router.get("/{project_id}/tasks", response=list[schemas.TaskOut])
def list_tasks(request, project_id: int):
    _, requester = visible_project(request, project_id)
    tasks = list(
        Task.objects.filter(project_id=project_id)
        .select_related("assignee", "report_by")
        .order_by("created_at", "pk")
    )
    if requester is None:
        # A lead who is not in the project does not get the assignees' emails,
        # nor those of whoever wrote a report.
        tasks = without_emails(
            without_emails(
                [schemas.TaskOut.model_validate(task).model_dump() for task in tasks],
                "assignee",
            ),
            "report_by",
        )
    return tasks


@projects_router.post("/{project_id}/tasks", response={201: schemas.TaskOut})
def create_task(request, project_id: int, payload: schemas.TaskIn):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.ADD_TASK):
        raise HttpError(403, "You cannot add tasks to this project.")
    # Task.save() enforces the assignee rule; its error becomes a 422.
    try:
        with transaction.atomic():
            task = Task.objects.create(project_id=project_id, **payload.model_dump())
            log_action(project_id, request.auth, Action.Verb.TASK_CREATED, task.title)
    except DjangoValidationError as exc:
        raise renamed_validation_error(exc, {"assignee": "assignee_id"}) from None
    return 201, task


@projects_router.patch(
    "/{project_id}/tasks/{task_id}", response=schemas.TaskOut
)
def update_task(request, project_id: int, task_id: int, payload: schemas.TaskUpdateIn):
    """Changes a task: the lead may change anything, the assignee only its status
    and its report."""
    membership = acting_membership(request, project_id)
    try:
        task = Task.objects.select_related("assignee", "report_by").get(
            pk=task_id, project_id=project_id
        )
    except Task.DoesNotExist:
        raise HttpError(404, "Task not found.") from None
    # Only what was sent is changed, so the assignee or the date may be emptied;
    # the text fields cannot.
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HttpError(400, "Nothing to change.")
    for field in ("title", "description", "status", "report"):
        if field in changes and changes[field] is None:
            raise DjangoValidationError({field: ["This field cannot be null."]})
    may_edit = membership.has_perm(Membership.Permission.EDIT_TASK)
    # The status and the report are the assignee's say, as far as their role
    # lets them work on tasks.
    may_say = task.assignee_id == request.auth.pk and membership.has_perm(
        Membership.Permission.CHANGE_TASK
    )
    # The rest of the task is the lead's alone, and the report the assignee's.
    if set(changes) - {"status", "report"} and not may_edit:
        raise HttpError(403, "Only the project lead can edit a task.")
    if "report" in changes and not may_say:
        raise HttpError(403, "Only the assignee writes the report.")
    if "status" in changes and not (may_edit or may_say):
        raise HttpError(403, "Only the assignee or the project lead can set a status.")
    # While the task stands before the lead, waiting or approved, its report is
    # what they are looking at, and stays as it was; the task coming back into
    # work ends that, in this same request or an earlier one.
    if (
        "report" in changes
        and changes["report"] != task.report
        and changes.get("status", task.status) == Task.Status.DONE
        and (
            task.review_requested_at is not None
            or task.review_decision == Task.Review.APPROVED
        )
    ):
        raise HttpError(
            409,
            "The report cannot be changed while the task waits for review or is approved.",
        )
    # A task the assignee finishes carries its report.
    finished = changes.get("status", task.status) == Task.Status.DONE
    if may_say and not may_edit and finished and not changes.get("report", task.report):
        raise DjangoValidationError({"report": ["A finished task needs its report."]})
    # How the task was, for the history; the report is a line of its own.
    def state():
        assignee = User.objects.filter(pk=task.assignee_id).first()
        return {
            "title": task.title,
            "description": task.description,
            "assignee": person(assignee) if assignee else None,
            "status": task.status,
            "due_date": task.due_date,
        }

    before, had_report = state(), task.report
    for field, value in changes.items():
        setattr(task, field, value)
    made = changes_between(before, state())
    saved = list(changes)
    # A report carries the moment it was written; emptied, it takes it along.
    if "report" in changes:
        task.report_at = timezone.now() if task.report else None
        saved.append("report_at")
        if task.report != had_report:
            # Whoever writes a report is the one it is credited to.
            task.report_by = request.auth if task.report else None
            saved.append("report_by")
    try:
        with transaction.atomic():
            # updated_at moves only when it is named here; it makes the change an activity.
            task.save(update_fields=[*saved, "updated_at"])
            if made:
                log_action(
                    project_id, request.auth, Action.Verb.TASK_EDITED, task.title, made
                )
            if "report" in changes and task.report != had_report:
                log_action(
                    project_id,
                    request.auth,
                    Action.Verb.TASK_REPORTED if task.report else Action.Verb.TASK_REPORT_CLEARED,
                    task.title,
                )
    except DjangoValidationError as exc:
        raise renamed_validation_error(exc, {"assignee": "assignee_id"}) from None
    return task


@projects_router.post(
    "/{project_id}/tasks/{task_id}/review", response=schemas.TaskOut
)
def send_task_for_review(request, project_id: int, task_id: int):
    """The assignee hands a finished task to the lead, who then finds it waiting."""
    membership = acting_membership(request, project_id)
    try:
        task = Task.objects.select_related("assignee", "report_by").get(
            pk=task_id, project_id=project_id
        )
    except Task.DoesNotExist:
        raise HttpError(404, "Task not found.") from None
    # Sending is working on the task, which a viewer may not, and only the
    # assignee speaks for the work.
    if task.assignee_id != request.auth.pk or not membership.has_perm(
        Membership.Permission.CHANGE_TASK
    ):
        raise HttpError(403, "Only the assignee can send a task for review.")
    if task.status != Task.Status.DONE:
        raise HttpError(409, "Finish the task before sending it for review.")
    if task.review_decision == Task.Review.APPROVED:
        # The lead has said yes; it comes back to them only after new work on it.
        raise HttpError(409, "An approved task is not sent for review again.")
    if task.review_requested_at is not None:
        # It is already waiting; the first moment stays.
        return task
    if not task.report:
        raise HttpError(409, "The task has no report yet.")
    task.review_requested_at = timezone.now()
    # updated_at moves only when it is named here; it makes the sending an activity.
    with transaction.atomic():
        task.save(update_fields=["review_requested_at", "updated_at"])
        log_action(
            project_id, request.auth, Action.Verb.TASK_SENT_FOR_REVIEW, task.title
        )
    return task


@projects_router.post(
    "/{project_id}/tasks/{task_id}/review/decision", response=schemas.TaskOut
)
def decide_about_task(
    request, project_id: int, task_id: int, payload: schemas.TaskDecisionIn
):
    """The lead's answer to a task that waits: approved, or returned for correction."""
    membership = acting_membership(request, project_id)
    try:
        task = Task.objects.select_related("assignee", "report_by").get(
            pk=task_id, project_id=project_id
        )
    except Task.DoesNotExist:
        raise HttpError(404, "Task not found.") from None
    if not membership.has_perm(Membership.Permission.REVIEW_TASK):
        raise HttpError(403, "Only the project lead can decide about a sent task.")
    if task.review_requested_at is None:
        raise HttpError(409, "The task was not sent for review.")
    returned = payload.decision == Task.Review.RETURNED
    if returned and not payload.comment:
        raise DjangoValidationError({"comment": ["Say what has to be corrected."]})
    task.review_requested_at = None
    task.review_decision = payload.decision
    task.review_decided_at = timezone.now()
    fields = [
        "review_requested_at",
        "review_decision",
        "review_decided_at",
        # updated_at moves only when it is named here; the decision is an activity.
        "updated_at",
    ]
    if returned:
        # A task that comes back is worked on again.
        task.status = Task.Status.IN_PROGRESS
        fields.append("status")
    # The decision and the note that belongs to it go together.
    with transaction.atomic():
        task.save(update_fields=fields)
        if payload.comment:
            TaskComment.objects.create(
                task=task, author=request.auth, text=payload.comment
            )
        log_action(
            project_id,
            request.auth,
            Action.Verb.TASK_RETURNED if returned else Action.Verb.TASK_APPROVED,
            task.title,
        )
    return task


@projects_router.get(
    "/{project_id}/tasks/{task_id}/comments", response=list[schemas.TaskCommentOut]
)
def list_task_comments(request, project_id: int, task_id: int):
    _, requester = visible_project(request, project_id)
    try:
        task = Task.objects.get(pk=task_id, project_id=project_id)
    except Task.DoesNotExist:
        raise HttpError(404, "Task not found.") from None
    comments = TaskComment.objects.filter(task=task).select_related("author")
    rows = [
        schemas.TaskCommentOut.model_validate(comment).model_dump()
        for comment in comments
    ]
    if requester is None:
        # A lead who is not in the project does not get the authors' emails.
        return without_emails(rows, "author")
    return rows


@projects_router.post(
    "/{project_id}/tasks/{task_id}/comments", response={201: schemas.TaskCommentOut}
)
def add_task_comment(
    request, project_id: int, task_id: int, payload: schemas.TaskCommentIn
):
    """Says something about a task; whoever may work on tasks in the project may."""
    membership = acting_membership(request, project_id)
    try:
        task = Task.objects.get(pk=task_id, project_id=project_id)
    except Task.DoesNotExist:
        raise HttpError(404, "Task not found.") from None
    if not membership.has_perm(Membership.Permission.CHANGE_TASK):
        raise HttpError(403, "Only participants can comment on a task.")
    # A comment is something that happened in the task, and so in the project.
    with transaction.atomic():
        comment = TaskComment.objects.create(
            task=task, author=request.auth, text=payload.text
        )
        Task.objects.filter(pk=task.pk).update(updated_at=timezone.now())
        log_action(project_id, request.auth, Action.Verb.TASK_COMMENTED, task.title)
    # Set by hand, so that the answer does not ask for the author again.
    comment.author = request.auth
    return 201, comment


@projects_router.delete("/{project_id}/tasks/{task_id}", response={204: None})
def delete_task(request, project_id: int, task_id: int):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.DELETE_TASK):
        raise HttpError(403, "Only the project lead can delete a task.")
    try:
        task = Task.objects.get(pk=task_id, project_id=project_id)
    except Task.DoesNotExist:
        raise HttpError(404, "Task not found.") from None
    # Deleting a task is something that happened in the project; its name stays in the history.
    with transaction.atomic():
        task.delete()
        Project.objects.filter(pk=project_id).update(updated_at=timezone.now())
        log_action(project_id, request.auth, Action.Verb.TASK_DELETED, task.title)
    return 204, None


@projects_router.get("/{project_id}/reports", response=schemas.ReportsOut)
def list_reports(request, project_id: int):
    """The lead's overview of the reports in a project: the tasks that wait for
    their decision, oldest first, and the latest report of every participant."""
    _, requester = visible_project(request, project_id)
    if not request.auth.is_project_lead:
        raise HttpError(403, "Only project leads read the reports.")
    waiting = [
        {
            "task_id": task.pk,
            "title": task.title,
            "assignee": (
                schemas.UserOut.model_validate(task.assignee).model_dump()
                if task.assignee
                else None
            ),
            "report": task.report,
            "review_requested_at": task.review_requested_at,
        }
        for task in (
            Task.objects.filter(
                project_id=project_id, review_requested_at__isnull=False
            )
            .select_related("assignee")
            .order_by("review_requested_at", "pk")
        )
    ]
    # Who has reported how many tasks, and which report is their latest. A report
    # is credited to whoever wrote it, not to the one who holds the task now.
    latest = {}
    reported = {}
    for task in Task.objects.filter(
        project_id=project_id, report_at__isnull=False, report_by__isnull=False
    ).order_by("report_by_id", "-report_at", "-pk"):
        reported[task.report_by_id] = reported.get(task.report_by_id, 0) + 1
        latest.setdefault(task.report_by_id, task)
    plates = member_task_counts(project_id)
    participants = []
    # In the order of the members list.
    for member in (
        Membership.objects.filter(project_id=project_id)
        .select_related("user")
        .order_by("user__username")
    ):
        newest = latest.get(member.user_id)
        participants.append(
            {
                **schemas.MembershipOut.model_validate(member).model_dump(),
                "task_count": plates[member.user_id][0]
                if member.user_id in plates
                else 0,
                "reported_tasks": reported.get(member.user_id, 0),
                "latest_report": (
                    schemas.LatestReportOut(
                        task_id=newest.pk,
                        title=newest.title,
                        status=newest.status,
                        review_requested_at=newest.review_requested_at,
                        review_decision=newest.review_decision,
                        report=newest.report,
                        report_at=newest.report_at,
                    ).model_dump()
                    if newest is not None
                    else None
                ),
            }
        )
    if requester is None:
        # A lead who is not in the project does not get the assignees' emails.
        waiting = without_emails(waiting, "assignee")
        participants = without_emails(participants, "user")
    return {"waiting": waiting, "participants": participants}


@projects_router.get(
    "/{project_id}/checkpoints", response=list[schemas.CheckpointOut]
)
def list_checkpoints(request, project_id: int):
    """The checkpoints of a project by their deadlines, the ones without last."""
    _, requester = visible_project(request, project_id)
    checkpoints = [
        checkpoint_details(checkpoint, checkpoint.tasks.all())
        for checkpoint in (
            Checkpoint.objects.filter(project_id=project_id)
            .select_related("responsible")
            .prefetch_related(
                Prefetch("tasks", queryset=Task.objects.order_by("created_at", "pk"))
            )
            .order_by(F("due_date").asc(nulls_last=True), "title", "pk")
        )
    ]
    # A lead who is not in the project does not get the emails.
    return (
        checkpoints if requester is not None else without_emails(checkpoints, "responsible")
    )


@projects_router.post(
    "/{project_id}/checkpoints", response={201: schemas.CheckpointOut}
)
def create_checkpoint(request, project_id: int, payload: schemas.CheckpointIn):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.MANAGE_CHECKPOINTS):
        raise HttpError(403, "Only the project lead can add a checkpoint.")
    fields = payload.model_dump()
    tasks = tasks_of_project(project_id, fields.pop("task_ids"))
    # Checkpoint.save() enforces the responsible rule; its error becomes a 422.
    try:
        with transaction.atomic():
            checkpoint = Checkpoint.objects.create(project_id=project_id, **fields)
            checkpoint.tasks.set(tasks)
            log_action(
                project_id, request.auth, Action.Verb.CHECKPOINT_CREATED, checkpoint.title
            )
    except DjangoValidationError as exc:
        raise renamed_validation_error(exc, {"responsible": "responsible_id"}) from None
    return 201, checkpoint_details(checkpoint, tasks)


@projects_router.patch(
    "/{project_id}/checkpoints/{checkpoint_id}", response=schemas.CheckpointOut
)
def update_checkpoint(
    request, project_id: int, checkpoint_id: int, payload: schemas.CheckpointUpdateIn
):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.MANAGE_CHECKPOINTS):
        raise HttpError(403, "Only the project lead can edit a checkpoint.")
    try:
        checkpoint = Checkpoint.objects.select_related("responsible").get(
            pk=checkpoint_id, project_id=project_id
        )
    except Checkpoint.DoesNotExist:
        raise HttpError(404, "Checkpoint not found.") from None
    # Only what was sent is changed, so the responsible person, the date and
    # the tasks may be emptied; the name, the expected result and the status cannot.
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HttpError(400, "Nothing to change.")
    for field in ("title", "expected_result", "status"):
        if field in changes and changes[field] is None:
            raise DjangoValidationError({field: ["This field cannot be null."]})
    # A deadline that has passed may stay, but cannot be chosen anew.
    if (
        "due_date" in changes
        and changes["due_date"] is not None
        and changes["due_date"] != checkpoint.due_date
        and changes["due_date"] < date.today()
    ):
        raise DjangoValidationError(
            {"due_date": ["The due date cannot be in the past."]}
        )
    tasks = None
    # How the checkpoint was, for the history: its fields and its linked tasks.
    def state():
        responsible = User.objects.filter(pk=checkpoint.responsible_id).first()
        return {
            "title": checkpoint.title,
            "expected_result": checkpoint.expected_result,
            "responsible": person(responsible) if responsible else None,
            "due_date": checkpoint.due_date,
            "status": checkpoint.status,
        }

    before = state()
    # Taken before the task ids leave the changes, and only when they were sent.
    linked = (
        [task.title for task in checkpoint.tasks.order_by("created_at", "pk")]
        if "task_ids" in changes
        else None
    )
    if "task_ids" in changes:
        tasks = tasks_of_project(project_id, changes.pop("task_ids") or [])
    for field, value in changes.items():
        setattr(checkpoint, field, value)
    made = changes_between(before, state())
    if tasks is not None and [task.title for task in tasks] != linked:
        made.append(
            {
                "field": "tasks",
                "old": ", ".join(linked) or None,
                "new": ", ".join(task.title for task in tasks) or None,
            }
        )
    try:
        with transaction.atomic():
            # updated_at moves only when it is named here; it makes the change an activity.
            checkpoint.save(update_fields=[*changes, "updated_at"])
            if tasks is not None:
                checkpoint.tasks.set(tasks)
            if made:
                log_action(
                    project_id,
                    request.auth,
                    Action.Verb.CHECKPOINT_EDITED,
                    checkpoint.title,
                    made,
                )
    except DjangoValidationError as exc:
        raise renamed_validation_error(exc, {"responsible": "responsible_id"}) from None
    return checkpoint_details(
        checkpoint, tasks if tasks is not None else checkpoint.tasks.all()
    )


@projects_router.delete(
    "/{project_id}/checkpoints/{checkpoint_id}", response={204: None}
)
def delete_checkpoint(request, project_id: int, checkpoint_id: int):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.MANAGE_CHECKPOINTS):
        raise HttpError(403, "Only the project lead can delete a checkpoint.")
    try:
        checkpoint = Checkpoint.objects.get(pk=checkpoint_id, project_id=project_id)
    except Checkpoint.DoesNotExist:
        raise HttpError(404, "Checkpoint not found.") from None
    # The tasks stay; deleting a checkpoint is something that happened in the project.
    with transaction.atomic():
        checkpoint.delete()
        Project.objects.filter(pk=project_id).update(updated_at=timezone.now())
        log_action(
            project_id, request.auth, Action.Verb.CHECKPOINT_DELETED, checkpoint.title
        )
    return 204, None


@projects_router.get("/{project_id}/budget", response=schemas.BudgetOut)
def list_budget(request, project_id: int):
    """The budget of a project, for everybody who sees the project to read."""
    project, requester = visible_project(request, project_id)
    return budget_details(project, hide_emails=requester is None)


@projects_router.post(
    "/{project_id}/budget/items", response={201: schemas.BudgetItemOut}
)
def create_budget_item(request, project_id: int, payload: schemas.BudgetItemIn):
    """Adds a line to the budget; whoever works in the project may."""
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.EDIT_BUDGET):
        raise HttpError(403, "Only participants can change the budget.")
    # A line of the budget is something that happened in the project.
    with transaction.atomic():
        item = BudgetItem.objects.create(
            project_id=project_id, updated_by=request.auth, **payload.model_dump()
        )
        log_action(project_id, request.auth, Action.Verb.BUDGET_ITEM_ADDED, item.name)
    return 201, item


@projects_router.patch(
    "/{project_id}/budget/items/{item_id}", response=schemas.BudgetItemOut
)
def update_budget_item(
    request, project_id: int, item_id: int, payload: schemas.BudgetItemUpdateIn
):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.EDIT_BUDGET):
        raise HttpError(403, "Only participants can change the budget.")
    try:
        item = BudgetItem.objects.select_related("updated_by").get(
            pk=item_id, project_id=project_id
        )
    except BudgetItem.DoesNotExist:
        raise HttpError(404, "Budget item not found.") from None
    # Only what was sent is changed; neither the name nor the sum can be emptied.
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HttpError(400, "Nothing to change.")
    for field in ("name", "amount"):
        if field in changes and changes[field] is None:
            raise DjangoValidationError({field: ["This field cannot be null."]})
    # How the line was, for the history.
    def state():
        return {field: getattr(item, field) for field in changes}

    before = state()
    for field, value in changes.items():
        setattr(item, field, value)
    made = changes_between(before, state())
    # Whoever changed it last is said, even when they only sent it as it was.
    item.updated_by = request.auth
    with transaction.atomic():
        # updated_at moves only when it is named here; it makes the change an activity.
        item.save(update_fields=[*changes, "updated_by", "updated_at"])
        if made:
            log_action(
                project_id, request.auth, Action.Verb.BUDGET_ITEM_EDITED, item.name, made
            )
    return item


@projects_router.delete(
    "/{project_id}/budget/items/{item_id}", response={204: None}
)
def delete_budget_item(request, project_id: int, item_id: int):
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.EDIT_BUDGET):
        raise HttpError(403, "Only participants can change the budget.")
    try:
        item = BudgetItem.objects.get(pk=item_id, project_id=project_id)
    except BudgetItem.DoesNotExist:
        raise HttpError(404, "Budget item not found.") from None
    # Deleting a line is something that happened in the project; its name stays in the history.
    with transaction.atomic():
        item.delete()
        Project.objects.filter(pk=project_id).update(updated_at=timezone.now())
        log_action(project_id, request.auth, Action.Verb.BUDGET_ITEM_DELETED, item.name)
    return 204, None


@projects_router.get("/{project_id}/history", response=list[schemas.ActionOut])
def list_history(request, project_id: int):
    """What was done in a project, newest first; nobody can change it."""
    _, requester = visible_project(request, project_id)
    history = [
        schemas.ActionOut.model_validate(action).model_dump()
        for action in (
            Action.objects.filter(project_id=project_id)
            .select_related("actor")
            .order_by("-created_at", "-pk")
        )
    ]
    # A lead who is not in the project does not get the emails.
    return history if requester is not None else without_emails(history, "actor")


def document_name(file: UploadedFile, given: str | None) -> str:
    """The name a document is listed and downloaded under: the one sent with
    it, or else the file's own. A name without the file's ending gets it, so
    that the download keeps its kind, and no path can come along."""
    own = Path(file.name).name
    ending = Path(own).suffix
    wanted = Path((given or "").strip().replace("\\", "/")).name.strip()
    if not wanted:
        wanted = own[: -len(ending)] if ending else own
    if ending and not wanted.lower().endswith(ending.lower()):
        wanted = wanted[: 200 - len(ending)] + ending
    return wanted[:200]


def refused_kind(name: str) -> bool:
    """Whether a file is of a kind that can run or carry scripts."""
    return Path(name).suffix.lower() in settings.DOCUMENT_REFUSED_SUFFIXES


def versions_of(project_id: int, document_id: int) -> list[Document] | None:
    """The versions of one document from the first to the newest, whichever of
    them is named; None when the document is not in the project."""
    named = (
        Document.objects.filter(pk=document_id, project_id=project_id)
        .values_list("line", flat=True)
        .first()
    )
    if named is None:
        return None
    return list(
        Document.objects.filter(project_id=project_id, line=named)
        .select_related("uploaded_by")
        .order_by("version")
    )


@projects_router.get("/{project_id}/documents", response=list[schemas.DocumentOut])
def list_documents(request, project_id: int):
    """The documents of a project, newest first and each as its newest version,
    for everybody who sees the project."""
    _, requester = visible_project(request, project_id)
    rows = [
        schemas.DocumentOut.model_validate(document).model_dump()
        for document in Document.objects.filter(
            project_id=project_id, is_newest=True
        ).select_related("uploaded_by")
    ]
    # A lead who is not in the project does not get the uploader's emails.
    return rows if requester is not None else without_emails(rows, "uploaded_by")


@projects_router.post(
    "/{project_id}/documents", response={201: schemas.DocumentOut}
)
def upload_document(
    request, project_id: int, file: File[UploadedFile], name: str | None = Form(None)
):
    """Adds a file to the project; whoever works in the project may."""
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.ADD_DOCUMENT):
        raise HttpError(403, "Only participants can add documents.")
    if file.size > settings.DOCUMENT_MAX_BYTES:
        raise DjangoValidationError({"file": ["The file is too big."]})
    listed = document_name(file, name)
    if not listed:
        raise DjangoValidationError({"name": ["Give the document a name."]})
    # What the file is called on its own, what it is named here and what it
    # ends up as all count: a file that can run is not taken under any name.
    sent = Path((name or "").replace("\\", "/")).name
    if refused_kind(file.name) or refused_kind(sent) or refused_kind(listed):
        raise DjangoValidationError({"file": ["This kind of file is not taken."]})
    with transaction.atomic():
        # The file goes to the disk under a name of its own; the row keeps the listed one.
        document = Document.objects.create(
            project_id=project_id,
            name=listed,
            file=file,
            size=file.size,
            uploaded_by=request.auth,
        )
        log_action(project_id, request.auth, Action.Verb.DOCUMENT_UPLOADED, listed)
    return 201, document


@projects_router.get("/{project_id}/documents/{document_id}/download")
def download_document(request, project_id: int, document_id: int):
    """A document's file itself, to be saved under its own name."""
    visible_project(request, project_id)
    try:
        document = Document.objects.get(pk=document_id, project_id=project_id)
    except Document.DoesNotExist:
        raise HttpError(404, "Document not found.") from None
    # Sent as a file to be saved, never shown as a page of its own.
    return FileResponse(
        document.file.open("rb"),
        as_attachment=True,
        filename=document.name,
        content_type="application/octet-stream",
    )


@projects_router.get(
    "/{project_id}/documents/{document_id}/versions",
    response=list[schemas.DocumentVersionOut],
)
def list_document_versions(request, project_id: int, document_id: int):
    """Every version of a document, newest first, for everybody who sees the project."""
    _, requester = visible_project(request, project_id)
    versions = versions_of(project_id, document_id)
    if versions is None:
        raise HttpError(404, "Document not found.")
    rows = [
        schemas.DocumentVersionOut.model_validate(version).model_dump()
        for version in reversed(versions)
    ]
    # A lead who is not in the project does not get the uploader's emails.
    return rows if requester is not None else without_emails(rows, "uploaded_by")


@projects_router.post(
    "/{project_id}/documents/{document_id}/versions",
    response={201: schemas.DocumentOut},
)
def add_document_version(
    request, project_id: int, document_id: int, file: File[UploadedFile], note: str = Form("")
):
    """Adds a newer version of a document; whoever works in the project may."""
    membership = acting_membership(request, project_id)
    if not membership.has_perm(Membership.Permission.ADD_DOCUMENT):
        raise HttpError(403, "Only participants can add documents.")
    # The note is what tells the others what changed, so it cannot be left out.
    said = note.strip()
    if not said:
        raise DjangoValidationError({"note": ["Say what changed."]})
    if len(said) > DOCUMENT_NOTE_MAX:
        raise DjangoValidationError(
            {"note": [f"Keep the note within {DOCUMENT_NOTE_MAX} characters."]}
        )
    if file.size > settings.DOCUMENT_MAX_BYTES:
        raise DjangoValidationError({"file": ["The file is too big."]})
    try:
        current = Document.objects.get(pk=document_id, project_id=project_id)
    except Document.DoesNotExist:
        raise HttpError(404, "Document not found.") from None
    # Only the newest version gets a newer one, and the document keeps its
    # name, so the new file must be of its kind.
    if not current.is_newest:
        raise HttpError(
            409, "This version has been replaced. Add the new version to the newest one."
        )
    if Path(file.name).suffix.lower() != Path(current.name).suffix.lower():
        raise DjangoValidationError(
            {"file": ["The new version must be of the same kind as the document."]}
        )
    if refused_kind(file.name) or refused_kind(current.name):
        raise DjangoValidationError({"file": ["This kind of file is not taken."]})
    with transaction.atomic():
        # The newest version gives way first. Should somebody else have added a
        # newer version in the meantime, nothing is added and no file is kept.
        if not Document.objects.filter(pk=current.pk, is_newest=True).update(
            is_newest=False
        ):
            raise HttpError(
                409, "Somebody else already added a newer version. Load the page anew."
            )
        newer = Document(
            project_id=project_id,
            name=current.name,
            file=file,
            size=file.size,
            uploaded_by=request.auth,
            line=current.line,
            version=current.version + 1,
            note=said,
        )
        newer.save()
        log_action(
            project_id, request.auth, Action.Verb.DOCUMENT_NEW_VERSION, current.name
        )
    return 201, newer


@projects_router.delete(
    "/{project_id}/documents/{document_id}", response={204: None}
)
def delete_document(request, project_id: int, document_id: int):
    """Takes a document away: whoever uploaded it, or the project's lead."""
    membership = acting_membership(request, project_id)
    try:
        document = Document.objects.get(pk=document_id, project_id=project_id)
    except Document.DoesNotExist:
        raise HttpError(404, "Document not found.") from None
    if (
        document.uploaded_by_id != request.auth.pk
        and membership.role != Membership.Role.OWNER
    ):
        raise HttpError(
            403, "Only whoever uploaded a document or the lead may delete it."
        )
    # Only the newest version is deleted, and it takes the older ones with it;
    # an older one on its own would cut the document in two.
    if not document.is_newest:
        raise HttpError(
            409, "Only the newest version is deleted; it takes the older ones with it."
        )
    # Deleting is something that happened in the project; every file goes with its row.
    with transaction.atomic():
        Document.objects.filter(project_id=project_id, line=document.line).delete()
        Project.objects.filter(pk=project_id).update(updated_at=timezone.now())
        log_action(
            project_id, request.auth, Action.Verb.DOCUMENT_DELETED, document.name
        )
    return 204, None


@tasks_router.get("", response=list[schemas.WaitingTaskOut])
def list_waiting_tasks(request):
    """The signed-in user's tasks that wait, in every project: not done, and
    the deadline near or passed. A passed deadline lies before one ahead, so
    the earliest comes first."""
    today = date.today()
    tasks = (
        Task.objects.filter(assignee=request.auth, due_date__isnull=False)
        .exclude(status=Task.Status.DONE)
        .select_related("assignee", "report_by", "project")
        .order_by("due_date", "pk")
    )
    rows = []
    for task in tasks:
        task_out = schemas.TaskOut.model_validate(task)
        # The same saying as in the list of tasks decides what waits.
        if task_out.is_overdue or task_out.is_due_soon:
            rows.append(
                {
                    **task_out.model_dump(),
                    "project_name": task.project.name,
                    "days_overdue": (today - task.due_date).days
                    if task_out.is_overdue
                    else 0,
                }
            )
    return rows


api.add_router("/auth", auth_router)
api.add_router("/users", users_router)
api.add_router("/projects", projects_router)
api.add_router("/tasks", tasks_router)
