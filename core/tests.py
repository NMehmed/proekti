from datetime import date, timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from ninja import Router
from ninja.testing import TestClient

from . import schemas
from .models import Membership, Project, Task

User = get_user_model()

# Every project has a deadline; each one sets its own.
DUE = date.today() + timedelta(days=30)

# Throwaway endpoints that push every schema through Ninja's request parsing
# and response rendering. This is not the real API.
router = Router()


@router.post("/users", response={201: schemas.UserOut})
def create_user(request, payload: schemas.UserCreateIn):
    return 201, User.objects.create_user(
        payload.username, payload.email, payload.password
    )


@router.post("/projects", response={201: schemas.ProjectOut})
def create_project(request, payload: schemas.ProjectIn):
    return 201, Project.objects.create(
        name=payload.name, description=payload.description, due_date=payload.due_date
    )


@router.post("/projects/{project_id}/members", response={201: schemas.MembershipOut})
def add_member(request, project_id: int, payload: schemas.MembershipIn):
    return 201, Membership.objects.create(
        project_id=project_id, user_id=payload.user_id, role=payload.role
    )


@router.get("/projects/{project_id}/members", response=list[schemas.MembershipOut])
def list_members(request, project_id: int):
    return Membership.objects.filter(project_id=project_id).select_related("user")


@router.post("/projects/{project_id}/tasks", response={201: schemas.TaskOut})
def create_task(request, project_id: int, payload: schemas.TaskIn):
    return 201, Task.objects.create(project_id=project_id, **payload.model_dump())


@router.get("/projects/{project_id}/tasks", response=list[schemas.TaskOut])
def list_tasks(request, project_id: int):
    return Task.objects.filter(project_id=project_id).select_related("assignee")


client = TestClient(router)


def api_timestamp(value):
    """The JSON form a datetime takes in a Ninja response."""
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


class SchemaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = User.objects.create_user("alice", "alice@example.com")
        cls.bob = User.objects.create_user("bob")
        cls.project = Project.objects.create(name="Apollo", due_date=DUE)
        cls.project.memberships.create(user=cls.alice, role=Membership.Role.ADMIN)

    def post_task(self, payload):
        return client.post(f"/projects/{self.project.pk}/tasks", json=payload)

    def test_new_user_is_returned_without_password(self):
        response = client.post(
            "/users",
            json={
                "username": "carol",
                "email": "carol@example.com",
                "password": "correct-horse-battery",
            },
        )
        carol = User.objects.get(username="carol")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": carol.pk,
                "username": "carol",
                "email": "carol@example.com",
                "first_name": "",
                "last_name": "",
                "position": "",
                "is_project_lead": False,
            },
        )
        self.assertTrue(carol.check_password("correct-horse-battery"))
        self.assertFalse(carol.is_project_lead)

    def test_weak_password_is_rejected(self):
        response = client.post(
            "/users", json={"username": "carol", "password": "pass"}
        )
        self.assertEqual(response.status_code, 422)
        self.assertFalse(User.objects.filter(username="carol").exists())

    def test_project_round_trip(self):
        response = client.post(
            "/projects",
            json={"name": "Zephyr", "description": "Skunkworks", "due_date": DUE.isoformat()},
        )
        zephyr = Project.objects.get(name="Zephyr")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        created_at = data.pop("created_at")
        self.assertEqual(
            data,
            {
                "id": zephyr.pk,
                "name": "Zephyr",
                "description": "Skunkworks",
                "due_date": DUE.isoformat(),
                "status": "active",
                "is_overdue": False,
                "planned_budget": None,
            },
        )
        self.assertEqual(created_at, api_timestamp(zephyr.created_at))

    def test_member_with_explicit_role_is_serialized(self):
        response = client.post(
            f"/projects/{self.project.pk}/members",
            json={"user_id": self.bob.pk, "role": "admin"},
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": Membership.objects.get(user=self.bob).pk,
                "user": {
                    "id": self.bob.pk,
                    "username": "bob",
                    "email": "",
                    "first_name": "",
                    "last_name": "",
                    "position": "",
                    "is_project_lead": False,
                },
                "project_id": self.project.pk,
                "role": "admin",
                "responsibilities": "",
                "status": "active",
            },
        )

    def test_member_defaults_to_member_role(self):
        response = client.post(
            f"/projects/{self.project.pk}/members", json={"user_id": self.bob.pk}
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["role"], "member")

    def test_unknown_role_is_rejected(self):
        response = client.post(
            f"/projects/{self.project.pk}/members",
            json={"user_id": self.bob.pk, "role": "boss"},
        )
        self.assertEqual(response.status_code, 422)
        self.assertFalse(self.project.memberships.filter(user=self.bob).exists())

    def test_members_are_listed_with_nested_user(self):
        response = client.get(f"/projects/{self.project.pk}/members")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [
                {
                    "id": Membership.objects.get(user=self.alice).pk,
                    "user": {
                        "id": self.alice.pk,
                        "username": "alice",
                        "email": "alice@example.com",
                        "first_name": "",
                        "last_name": "",
                        "position": "",
                        "is_project_lead": False,
                    },
                    "project_id": self.project.pk,
                    "role": "admin",
                    "responsibilities": "",
                    "status": "active",
                }
            ],
        )

    def test_task_round_trip(self):
        # The answer says whether the deadline is near, so the day is pinned.
        with mock.patch("core.schemas.date") as clock:
            clock.today.return_value = date(2026, 12, 20)
            response = self.post_task(
                {
                    "title": "Write spec",
                    "description": "First draft",
                    "assignee_id": self.alice.pk,
                    "status": "in_progress",
                    "due_date": "2026-12-31",
                }
            )
        task = Task.objects.get(title="Write spec")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": task.pk,
                "project_id": self.project.pk,
                "title": "Write spec",
                "description": "First draft",
                "status": "in_progress",
                "due_date": "2026-12-31",
                "assignee": {
                    "id": self.alice.pk,
                    "username": "alice",
                    "email": "alice@example.com",
                    "first_name": "",
                    "last_name": "",
                    "position": "",
                    "is_project_lead": False,
                },
                "created_at": api_timestamp(task.created_at),
                "updated_at": api_timestamp(task.updated_at),
                "review_requested_at": None,
                "review_decision": "",
                "review_decided_at": None,
                "report": "",
                "report_at": None,
                "report_by": None,
                # Eleven days off: neither near nor passed.
                "is_due_soon": False,
                "is_overdue": False,
            },
        )

    def test_task_defaults_to_unassigned_todo(self):
        response = self.post_task({"title": "Backlog item"})
        data = response.json()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(data["description"], "")
        self.assertEqual(data["status"], "todo")
        self.assertIsNone(data["assignee"])
        self.assertIsNone(data["due_date"])

    def test_task_rejects_invalid_input(self):
        invalid_payloads = (
            {"title": ""},
            {"title": "x" * 201},
            {"title": "Valid", "status": "later"},
            {"title": "Valid", "due_date": "not-a-date"},
        )
        for payload in invalid_payloads:
            with self.subTest(payload=payload):
                response = self.post_task(payload)
                self.assertEqual(response.status_code, 422)
        self.assertFalse(Task.objects.exists())

    def test_tasks_are_listed(self):
        spec = Task.objects.create(
            project=self.project, title="Spec", assignee=self.alice
        )
        build = Task.objects.create(project=self.project, title="Build")
        response = client.get(f"/projects/{self.project.pk}/tasks")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                (
                    task["id"],
                    task["title"],
                    task["assignee"]["username"] if task["assignee"] else None,
                )
                for task in response.json()
            ],
            [(spec.pk, "Spec", "alice"), (build.pk, "Build", None)],
        )

    def test_user_has_a_single_role_per_project(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.project.memberships.create(user=self.alice)

    def test_deleting_assignee_keeps_the_task(self):
        self.project.memberships.create(user=self.bob)
        task = Task.objects.create(
            project=self.project, title="Review", assignee=self.bob
        )
        self.bob.delete()
        task.refresh_from_db()
        self.assertIsNone(task.assignee)


class UserAdminTests(TestCase):
    """The Django admin is where an administrator marks project leads."""

    def test_an_administrator_marks_a_project_lead(self):
        alice = User.objects.create_user("alice")
        User.objects.create_superuser("root", password="correct-password")
        self.client.login(username="root", password="correct-password")
        page = self.client.get(f"/admin/core/user/{alice.pk}/change/")
        self.assertContains(page, 'name="is_project_lead"')

        response = self.client.post(
            f"/admin/core/user/{alice.pk}/change/",
            {
                "username": "alice",
                "first_name": "",
                "last_name": "",
                "email": "",
                "is_project_lead": "on",
                "is_active": "on",
                "date_joined_0": "2026-12-15",
                "date_joined_1": "10:00:00",
            },
        )
        self.assertEqual(response.status_code, 302)
        alice.refresh_from_db()
        self.assertTrue(alice.is_project_lead)
