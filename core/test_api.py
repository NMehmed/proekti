import shutil
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings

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


def api_timestamp(value):
    """The JSON form a datetime takes in a Ninja response."""
    return value.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def user_json(user):
    return {
        "id": user.pk,
        "username": user.username,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "position": user.position,
        "is_project_lead": user.is_project_lead,
    }


class AuthApiTests(TestCase):
    def setUp(self):
        # The failed-login counters live in the cache, which outlives a test.
        cache.clear()

    def create_user(self, username="alice", **extra):
        return User.objects.create_user(username, password=PASSWORD, **extra)

    def post_register(self, username="alice", password=PASSWORD):
        return self.client.post(
            "/api/auth/register",
            {"username": username, "email": "alice@example.com", "password": password},
            content_type="application/json",
        )

    def post_login(self, username="alice", password=PASSWORD):
        return self.client.post(
            "/api/auth/login",
            {"username": username, "password": password},
            content_type="application/json",
        )

    def test_csrf_endpoint_returns_a_token_and_sets_the_cookie(self):
        client = Client(enforce_csrf_checks=True)
        response = client.get("/api/auth/csrf")
        self.assertEqual(response.status_code, 200)
        token = response.json()["csrf_token"]
        self.assertTrue(token)
        # The cookie holds a masked form of the token, so only its presence is checked.
        self.assertIn(settings.CSRF_COOKIE_NAME, client.cookies)

    def test_register_creates_a_user_and_logs_them_in(self):
        response = self.post_register()
        alice = User.objects.get(username="alice")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json(), user_json(alice))
        self.assertEqual(self.client.get("/api/auth/me").json(), user_json(alice))
        # A profile and nothing more: rights are given by an administrator or a lead.
        self.assertFalse(alice.is_project_lead)

    def test_register_cannot_make_me_a_project_lead(self):
        response = self.client.post(
            "/api/auth/register",
            {
                "username": "alice",
                "email": "alice@example.com",
                "password": PASSWORD,
                "is_project_lead": True,
                "is_staff": True,
                "is_superuser": True,
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        alice = User.objects.get(username="alice")
        self.assertFalse(alice.is_project_lead)
        self.assertFalse(alice.is_staff)
        self.assertFalse(alice.is_superuser)

    def test_register_rejects_a_weak_password(self):
        response = self.post_register(password="pass")
        self.assertEqual(response.status_code, 422)
        self.assertFalse(User.objects.exists())

    def test_register_rejects_a_taken_username(self):
        self.create_user("alice")
        response = self.post_register("alice")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(User.objects.count(), 1)

    def test_login_returns_the_user(self):
        alice = self.create_user()
        response = self.post_login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), user_json(alice))

    def test_login_rejects_a_wrong_password(self):
        self.create_user()
        self.assertEqual(self.post_login(password="wrong-password").status_code, 401)

    def test_login_rejects_an_inactive_user(self):
        self.create_user(is_active=False)
        self.assertEqual(self.post_login().status_code, 401)

    def test_locks_a_username_after_too_many_wrong_passwords(self):
        self.create_user()
        for _ in range(settings.LOGIN_FAILURE_LIMIT):
            self.assertEqual(self.post_login(password="wrong-password").status_code, 401)
        # The right password does not help while the username is locked.
        response = self.post_login()
        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            response.json(),
            {"detail": "Too many attempts. Try again in 15 minutes."},
        )

    def test_the_lock_ends_after_the_window(self):
        self.create_user()
        for _ in range(settings.LOGIN_FAILURE_LIMIT):
            self.post_login(password="wrong-password")
        self.assertEqual(self.post_login().status_code, 429)
        # Past the window the lock is over: the clock of the cache is moved on,
        # so the test does not depend on how fast the machine is.
        later = time.time() + settings.LOGIN_FAILURE_WINDOW + 1
        with mock.patch("time.time", return_value=later):
            self.assertEqual(self.post_login().status_code, 200)

    def test_a_successful_login_forgets_the_wrong_passwords(self):
        self.create_user()
        for _ in range(settings.LOGIN_FAILURE_LIMIT - 1):
            self.post_login(password="wrong-password")
        self.assertEqual(self.post_login().status_code, 200)
        # The count starts over, so one more wrong password is still allowed.
        self.assertEqual(self.post_login(password="wrong-password").status_code, 401)

    def test_logout_ends_the_session(self):
        self.create_user()
        self.post_login()
        response = self.client.post("/api/auth/logout")
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)

    def test_anonymous_requests_are_rejected(self):
        for url in ("/api/auth/me", "/api/users", "/api/projects"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 401)
        json = {"content_type": "application/json"}
        self.assertEqual(self.client.patch("/api/auth/me", {}, **json).status_code, 401)

    def test_unsafe_requests_need_a_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        # A project lead, because only leads may create projects.
        User.objects.create_user("alice", password=PASSWORD, is_project_lead=True)
        credentials = {"username": "alice", "password": PASSWORD}

        def post(url, payload, token=None):
            headers = {"HTTP_X_CSRFTOKEN": token} if token else {}
            return client.post(url, payload, content_type="application/json", **headers)

        def fresh_token():
            return client.get("/api/auth/csrf").json()["csrf_token"]

        json = {"content_type": "application/json"}

        self.assertEqual(post("/api/auth/login", credentials).status_code, 403)
        self.assertEqual(
            post("/api/auth/login", credentials, fresh_token()).status_code, 200
        )
        # login() rotates the CSRF token, so a new one is needed afterwards.
        self.assertEqual(post("/api/projects", {"name": "Apollo", "due_date": DUE.isoformat()}).status_code, 403)
        response = post(
            "/api/projects", {"name": "Apollo", "due_date": DUE.isoformat()}, fresh_token()
        )
        self.assertEqual(response.status_code, 201)

        profile = {"first_name": "Alice", "last_name": "", "email": "", "position": ""}
        self.assertEqual(client.patch("/api/auth/me", profile, **json).status_code, 403)
        self.assertEqual(
            client.patch(
                "/api/auth/me", profile, **json, **{"HTTP_X_CSRFTOKEN": fresh_token()}
            ).status_code,
            200,
        )


class ProfileApiTests(TestCase):
    """The personal information a user fills in so that the others see who they are."""

    def setUp(self):
        self.alice = User.objects.create_user(
            "alice", "alice@example.com", password=PASSWORD
        )
        self.client.login(username="alice", password=PASSWORD)

    def patch_me(self, **payload):
        return self.client.patch("/api/auth/me", payload, content_type="application/json")

    def test_updates_my_personal_information(self):
        response = self.patch_me(
            first_name="Alice",
            last_name="Smith",
            email="alice.smith@example.com",
            position="Developer",
            username="mallory",
        )
        self.alice.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), user_json(self.alice))
        # The username is not one of the fields a user may edit.
        self.assertEqual(self.alice.username, "alice")
        self.assertEqual(self.alice.first_name, "Alice")
        self.assertEqual(self.alice.last_name, "Smith")
        self.assertEqual(self.alice.email, "alice.smith@example.com")
        self.assertEqual(self.alice.position, "Developer")

    def test_everything_may_be_left_empty(self):
        response = self.patch_me(first_name="", last_name="", email="", position="")
        self.alice.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (self.alice.email, self.alice.first_name, self.alice.position), ("", "", "")
        )

    def test_rejects_an_invalid_email(self):
        response = self.patch_me(
            first_name="", last_name="", email="not-an-email", position=""
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "payload", "email"])
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.email, "alice@example.com")

    def test_rejects_a_too_long_position(self):
        response = self.patch_me(
            first_name="", last_name="", email="", position="x" * 101
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "payload", "position"])

    def test_each_field_may_be_changed_on_its_own(self):
        response = self.patch_me(first_name="Alice")
        self.alice.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), user_json(self.alice))
        self.assertEqual((self.alice.first_name, self.alice.email), ("Alice", "alice@example.com"))

    def test_the_space_around_a_value_is_cut_off(self):
        response = self.patch_me(
            first_name="  Alice  ", last_name="   ", email="  alice@example.com  "
        )
        self.alice.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (self.alice.first_name, self.alice.last_name, self.alice.email),
            ("Alice", "", "alice@example.com"),
        )

    def test_a_field_cannot_be_emptied_with_null(self):
        response = self.patch_me(first_name=None)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "payload", "first_name"])
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.first_name, "")

    def test_an_update_with_nothing_in_it_is_refused(self):
        response = self.patch_me()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "Nothing to change."})

    def test_the_user_list_still_gives_usernames_only(self):
        self.patch_me(first_name="Alice", last_name="Smith", position="Developer")
        # Anyone can register and reach that list, so it does not carry the profile;
        # the others in a project see it through the members list instead.
        self.assertEqual(
            self.client.get("/api/users").json(),
            [{"id": self.alice.pk, "username": "alice"}],
        )


class UserApiTests(TestCase):
    def test_lists_active_users(self):
        alice = User.objects.create_user(
            "alice", "alice@example.com", password=PASSWORD
        )
        bob = User.objects.create_user("bob", "bob@example.com")
        User.objects.create_user("frank", is_active=False)
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.get("/api/users")
        self.assertEqual(response.status_code, 200)
        # Anyone can register, so names and emails are not given out here;
        # a lead finds the person by username.
        self.assertEqual(
            response.json(),
            [{"id": alice.pk, "username": "alice"}, {"id": bob.pk, "username": "bob"}],
        )


class ProjectApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user("alice", password=PASSWORD)
        cls.admin = User.objects.create_user("bob", password=PASSWORD)
        cls.member = User.objects.create_user("carol", password=PASSWORD)
        cls.viewer = User.objects.create_user("dave", password=PASSWORD)
        # A project lead, which is how Zephyr came to be; not in Apollo.
        cls.outsider = User.objects.create_user(
            "erin", password=PASSWORD, is_project_lead=True
        )
        # Neither a lead nor a member of anything.
        cls.stranger = User.objects.create_user("grace", password=PASSWORD)
        cls.inactive = User.objects.create_user(
            "frank", password=PASSWORD, is_active=False
        )
        cls.project = Project.objects.create(
            name="Apollo", created_by=cls.owner, due_date=DUE
        )
        cls.project.memberships.create(user=cls.admin, role=Membership.Role.ADMIN)
        cls.project.memberships.create(user=cls.member)
        cls.project.memberships.create(user=cls.viewer, role=Membership.Role.VIEWER)
        cls.other = Project.objects.create(
            name="Zephyr", created_by=cls.outsider, due_date=DUE
        )

    def login_as(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def login_as_the_lead(self):
        """The owner, as a project lead: whoever made a project always is one."""
        User.objects.filter(pk=self.owner.pk).update(is_project_lead=True)
        self.owner.refresh_from_db()
        self.login_as(self.owner)

    def post(self, url, payload):
        return self.client.post(url, payload, content_type="application/json")

    def members_url(self):
        return f"/api/projects/{self.project.pk}/members"

    def tasks_url(self):
        return f"/api/projects/{self.project.pk}/tasks"

    def test_lists_only_my_projects_with_my_role(self):
        for user, expected in (
            (self.admin, [("Apollo", "admin")]),
            (self.stranger, []),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.get("/api/projects")
                self.assertEqual(
                    [(project["name"], project["role"]) for project in response.json()],
                    expected,
                )

    def test_a_lead_sees_every_project_in_the_platform(self):
        self.login_as(self.outsider)
        response = self.client.get("/api/projects")
        self.assertEqual(
            [(project["name"], project["role"]) for project in response.json()],
            # Apollo is there too, without a role: the lead is not in it.
            [("Apollo", None), ("Zephyr", "owner")],
        )

    def test_shows_who_leads_each_project(self):
        self.login_as(self.viewer)
        response = self.client.get("/api/projects")
        self.assertEqual(
            [project["lead"] for project in response.json()],
            [{"id": self.owner.pk, "username": "alice", "first_name": "", "last_name": ""}],
        )

    def test_the_lead_of_a_project_comes_with_their_name(self):
        User.objects.filter(pk=self.owner.pk).update(
            first_name="Alice", last_name="Smith"
        )
        self.login_as(self.viewer)
        response = self.client.get(f"/api/projects/{self.project.pk}")
        # For everybody who sees the project; the email is not part of it.
        self.assertEqual(
            response.json()["lead"],
            {
                "id": self.owner.pk,
                "username": "alice",
                "first_name": "Alice",
                "last_name": "Smith",
            },
        )

    def test_a_project_without_a_lead_says_so(self):
        # Made without a creator, so nobody owns it.
        leadless = Project.objects.create(name="Orphan", due_date=DUE)
        self.login_as(self.outsider)
        response = self.client.get(f"/api/projects/{leadless.pk}")
        self.assertIsNone(response.json()["lead"])

    def test_only_project_leads_can_create_a_project(self):
        self.login_as(self.member)
        response = self.post(
            "/api/projects", {"name": "Artemis", "due_date": DUE.isoformat()}
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Project.objects.filter(name="Artemis").exists())

    def test_rejects_a_project_without_a_due_date(self):
        self.login_as(self.outsider)
        response = self.post("/api/projects", {"name": "Artemis"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "due_date"]
        )
        self.assertFalse(Project.objects.filter(name="Artemis").exists())

    def test_rejects_a_due_date_in_the_past(self):
        self.login_as(self.outsider)
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        response = self.post(
            "/api/projects", {"name": "Artemis", "due_date": yesterday}
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "due_date"]
        )
        self.assertFalse(Project.objects.filter(name="Artemis").exists())

    def test_creating_a_project_makes_me_its_owner(self):
        self.login_as(self.outsider)
        response = self.post(
            "/api/projects",
            {"name": "Artemis", "description": "Moon base", "due_date": DUE.isoformat()},
        )
        artemis = Project.objects.get(name="Artemis")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data.pop("created_at"), api_timestamp(artemis.created_at))
        self.assertEqual(
            data,
            {
                "id": artemis.pk,
                "name": "Artemis",
                "description": "Moon base",
                "due_date": DUE.isoformat(),
                "status": "active",
                "is_overdue": False,
                "planned_budget": None,
                "progress": 0,
                "role": "owner",
                "lead": {
                    "id": self.outsider.pk,
                    "username": "erin",
                    "first_name": "",
                    "last_name": "",
                },
                "last_activity_at": api_timestamp(artemis.updated_at),
            },
        )
        self.assertEqual(artemis.created_by, self.outsider)
        self.assertEqual(
            artemis.memberships.get(user=self.outsider).role, Membership.Role.OWNER
        )

    def test_shows_the_progress_as_the_share_of_finished_tasks(self):
        for number, status in enumerate(("todo", "done", "todo", "done")):
            Task.objects.create(
                project=self.project, title=f"Task {number}", status=status
            )
        self.login_as(self.outsider)
        response = self.client.get("/api/projects")
        # Zephyr has no tasks, so it is at zero.
        self.assertEqual(
            [(project["name"], project["progress"]) for project in response.json()],
            [("Apollo", 50), ("Zephyr", 0)],
        )
        self.assertEqual(
            self.client.get(f"/api/projects/{self.project.pk}").json()["progress"], 50
        )

    def test_progress_is_counted_down_so_a_hundred_means_everything_is_done(self):
        for number in range(3):
            Task.objects.create(
                project=self.project,
                title=f"Task {number}",
                status="done" if number < 2 else "todo",
            )
        self.login_as(self.outsider)
        # Two of three are done; rounding would already say 67.
        self.assertEqual(
            self.client.get(f"/api/projects/{self.project.pk}").json()["progress"], 66
        )
        Task.objects.update(status="done")
        self.assertEqual(
            self.client.get(f"/api/projects/{self.project.pk}").json()["progress"], 100
        )

    def test_a_creator_who_left_the_project_is_not_shown_as_its_lead(self):
        abandoned = Project.objects.create(
            name="Abandoned", created_by=self.member, due_date=DUE
        )
        abandoned.memberships.all().delete()
        self.login_as(self.outsider)
        response = self.client.get(f"/api/projects/{abandoned.pk}")
        self.assertIsNone(response.json()["lead"])

    def test_rejects_a_name_of_only_spaces(self):
        self.login_as(self.owner)
        response = self.post(
            "/api/projects", {"name": "   ", "due_date": DUE.isoformat()}
        )
        self.assertEqual(response.status_code, 422)
        response = self.patch_project(self.project, {"name": "   "})
        self.assertEqual(response.status_code, 422)
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "Apollo")

    def test_shows_whether_a_project_is_overdue(self):
        Project.objects.filter(pk=self.other.pk).update(
            due_date=date.today() - timedelta(days=1)
        )
        self.login_as(self.outsider)
        response = self.client.get("/api/projects")
        self.assertEqual(
            [(project["name"], project["is_overdue"]) for project in response.json()],
            [("Apollo", False), ("Zephyr", True)],
        )

    def patch_status(self, project, status):
        return self.client.patch(
            f"/api/projects/{project.pk}", {"status": status}, content_type="application/json"
        )

    def test_the_project_lead_changes_the_status(self):
        self.login_as(self.owner)
        response = self.patch_status(self.project, "paused")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "paused")
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.Status.PAUSED)

    def test_a_finished_project_is_not_overdue_any_more(self):
        Project.objects.filter(pk=self.other.pk).update(
            due_date=date.today() - timedelta(days=1)
        )
        self.login_as(self.outsider)
        response = self.patch_status(self.other, "finished")
        self.assertEqual(response.status_code, 200)
        self.assertIs(response.json()["is_overdue"], False)

    def test_only_the_project_lead_changes_the_status(self):
        # Participants get a refusal; a lead who is not in the project cannot even see it.
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                self.assertEqual(
                    self.patch_status(self.project, "finished").status_code, expected
                )
        self.project.refresh_from_db()
        self.assertEqual(self.project.status, Project.Status.ACTIVE)

    def test_rejects_an_unknown_status(self):
        self.login_as(self.owner)
        response = self.patch_status(self.project, "archived")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "status"]
        )

    def patch_project(self, project, payload):
        return self.client.patch(
            f"/api/projects/{project.pk}", payload, content_type="application/json"
        )

    def test_the_project_lead_edits_the_project(self):
        later = DUE + timedelta(days=10)
        self.login_as(self.owner)
        response = self.patch_project(
            self.project,
            {
                "name": "Artemis",
                "description": "Moon base",
                "due_date": later.isoformat(),
            },
        )
        self.project.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["name"], "Artemis")
        self.assertEqual(self.project.name, "Artemis")
        self.assertEqual(self.project.description, "Moon base")
        self.assertEqual(self.project.due_date, later)

    def test_each_detail_can_be_changed_on_its_own(self):
        self.login_as(self.owner)
        response = self.patch_project(self.project, {"description": "New text"})
        self.project.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.project.description, "New text")
        self.assertEqual(self.project.name, "Apollo")
        self.assertEqual(self.project.due_date, DUE)
        self.assertEqual(self.project.status, Project.Status.ACTIVE)

    def test_only_the_project_lead_edits_the_project(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.patch_project(self.project, {"name": "Artemis"})
                self.assertEqual(response.status_code, expected)
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "Apollo")

    def test_editing_rejects_an_empty_name(self):
        self.login_as(self.owner)
        response = self.patch_project(self.project, {"name": ""})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "name"]
        )
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "Apollo")

    def test_the_deadline_cannot_be_moved_into_the_past(self):
        self.login_as(self.owner)
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        response = self.patch_project(self.project, {"due_date": yesterday})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "due_date"]
        )
        self.project.refresh_from_db()
        self.assertEqual(self.project.due_date, DUE)

    def test_an_overdue_project_keeps_its_deadline_when_edited(self):
        yesterday = date.today() - timedelta(days=1)
        Project.objects.filter(pk=self.project.pk).update(due_date=yesterday)
        self.login_as(self.owner)
        response = self.patch_project(
            self.project, {"name": "Artemis", "due_date": yesterday.isoformat()}
        )
        self.project.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.project.name, "Artemis")
        self.assertEqual(self.project.due_date, yesterday)

    def test_a_change_with_nothing_in_it_is_refused_and_leaves_the_project_as_it_is(
        self,
    ):
        self.login_as(self.owner)
        response = self.patch_project(self.project, {})
        # An empty change says nothing, so it is refused instead of counting as a save.
        self.assertEqual(response.status_code, 400)
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "Apollo")

    def test_the_lead_sets_the_planned_budget(self):
        self.login_as(self.owner)
        response = self.patch_project(self.project, {"planned_budget": "12500.50"})
        self.assertEqual(response.status_code, 200)
        # A sum of money comes back as it was set, with both places of the cents.
        self.assertEqual(response.json()["planned_budget"], "12500.50")
        self.project.refresh_from_db()
        self.assertEqual(self.project.planned_budget, Decimal("12500.50"))

    def test_everybody_who_sees_the_project_reads_the_planned_budget(self):
        Project.objects.filter(pk=self.project.pk).update(
            planned_budget=Decimal("12500.50")
        )
        for user in (self.admin, self.member, self.viewer, self.outsider):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.get(self.project_url())
                self.assertEqual(response.json()["planned_budget"], "12500.50")
        self.login_as(self.outsider)
        # The list of projects carries it too.
        listed = {
            project["name"]: project["planned_budget"]
            for project in self.client.get("/api/projects").json()
        }
        self.assertEqual(listed, {"Apollo": "12500.50", "Zephyr": None})

    def test_only_the_lead_sets_the_planned_budget(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.patch_project(self.project, {"planned_budget": "12500.50"})
                self.assertEqual(response.status_code, expected)
        self.project.refresh_from_db()
        self.assertIsNone(self.project.planned_budget)

    def test_the_planned_budget_may_be_taken_away(self):
        Project.objects.filter(pk=self.project.pk).update(
            planned_budget=Decimal("12500.50")
        )
        self.login_as(self.owner)
        # A change that does not speak of the budget leaves it alone.
        response = self.patch_project(self.project, {"description": "Skunkworks"})
        self.assertEqual(response.json()["planned_budget"], "12500.50")
        response = self.patch_project(self.project, {"planned_budget": None})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["planned_budget"])
        self.project.refresh_from_db()
        self.assertIsNone(self.project.planned_budget)

    def test_a_planned_budget_is_a_sum_in_euro(self):
        self.login_as(self.owner)
        for value in ("-1", "10.999", "ten", "", "10000000000.00"):
            with self.subTest(value=value):
                response = self.patch_project(self.project, {"planned_budget": value})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"],
                    ["body", "payload", "planned_budget"],
                )
        self.project.refresh_from_db()
        self.assertIsNone(self.project.planned_budget)
        # Zero is a budget, and a half is said with both places.
        for value, expected in (
            ("0", "0.00"),
            (0.1, "0.10"),
            ("9999999999.99", "9999999999.99"),
        ):
            with self.subTest(value=value):
                response = self.patch_project(self.project, {"planned_budget": value})
                self.assertEqual(response.json()["planned_budget"], expected)

    def test_a_change_of_the_planned_budget_is_written_down(self):
        self.login_as(self.owner)
        self.patch_project(self.project, {"planned_budget": "12500.50"})
        # Said again as it is, in one place or two, it is no change.
        self.patch_project(self.project, {"planned_budget": "12500.5"})
        self.patch_project(self.project, {"planned_budget": None})
        # The history is newest first.
        self.assertEqual(
            [row["changes"] for row in self.client.get(self.history_url()).json()],
            [
                [{"field": "planned_budget", "old": "12500.50", "new": None}],
                [{"field": "planned_budget", "old": None, "new": "12500.50"}],
            ],
        )

    def budget_url(self, project=None):
        return f"/api/projects/{(project or self.project).pk}/budget"

    def item_url(self, item):
        return f"{self.budget_url()}/items/{item.pk}"

    def post_item(self, payload):
        return self.post(f"{self.budget_url()}/items", payload)

    def patch_item(self, item, payload):
        return self.client.patch(
            self.item_url(item), payload, content_type="application/json"
        )

    def test_whoever_works_in_the_project_adds_a_budget_item(self):
        for user, expected in (
            (self.owner, 201),
            (self.admin, 201),
            (self.member, 201),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.post_item({"name": "Licences", "amount": "125.50"})
                self.assertEqual(response.status_code, expected)
        self.assertEqual(BudgetItem.objects.count(), 3)
        anonymous = Client().post(
            f"{self.budget_url()}/items",
            {"name": "Licences", "amount": "125.50"},
            content_type="application/json",
        )
        self.assertEqual(anonymous.status_code, 401)

    def test_a_new_budget_item_says_who_added_it(self):
        self.login_as(self.member)
        response = self.post_item({"name": "Licences", "amount": "125.5"})
        item = BudgetItem.objects.get()
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data.pop("created_at"), api_timestamp(item.created_at))
        self.assertEqual(data.pop("updated_at"), api_timestamp(item.updated_at))
        self.assertEqual(
            data,
            {
                "id": item.pk,
                "project_id": self.project.pk,
                "name": "Licences",
                "amount": "125.50",
                "updated_by": user_json(self.member),
            },
        )

    def test_a_budget_item_needs_a_name_and_a_sum_above_zero(self):
        self.login_as(self.member)
        for payload, field in (
            ({"name": "", "amount": "125.50"}, "name"),
            ({"name": "   ", "amount": "125.50"}, "name"),
            ({"name": "x" * 201, "amount": "125.50"}, "name"),
            ({"name": "Licences"}, "amount"),
            ({"name": "Licences", "amount": "0"}, "amount"),
            ({"name": "Licences", "amount": "-1"}, "amount"),
            ({"name": "Licences", "amount": "10.999"}, "amount"),
            ({"name": "Licences", "amount": "ten"}, "amount"),
            ({"name": "Licences", "amount": None}, "amount"),
        ):
            with self.subTest(payload=payload):
                response = self.post_item(payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", field]
                )
        self.assertFalse(BudgetItem.objects.exists())

    def test_a_budget_item_is_changed_by_whoever_works_in_the_project(self):
        item = BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("125.50")
        )
        for user in (self.viewer, self.outsider):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.patch_item(item, {"name": "Hardware"})
                self.assertEqual(response.status_code, 403)
        self.login_as(self.admin)
        response = self.patch_item(item, {"name": "Licences and hardware", "amount": "150.5"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (response.json()["name"], response.json()["amount"]),
            ("Licences and hardware", "150.50"),
        )
        # The one who changed it last is said.
        self.assertEqual(response.json()["updated_by"], user_json(self.admin))
        item.refresh_from_db()
        self.assertEqual(
            (item.name, item.amount, item.updated_by),
            ("Licences and hardware", Decimal("150.50"), self.admin),
        )

    def test_an_edited_budget_item_keeps_the_rules_of_a_new_one(self):
        item = BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("125.50")
        )
        self.login_as(self.member)
        for payload, field in (
            ({"name": ""}, "name"),
            ({"name": None}, "name"),
            ({"amount": "0"}, "amount"),
            ({"amount": None}, "amount"),
        ):
            with self.subTest(payload=payload):
                response = self.patch_item(item, payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", field]
                )
        response = self.patch_item(item, {})
        self.assertEqual(response.status_code, 400)
        item.refresh_from_db()
        self.assertEqual((item.name, item.amount), ("Licences", Decimal("125.50")))

    def test_a_budget_item_of_another_project_is_not_found_here(self):
        item = BudgetItem.objects.create(
            project=self.other, name="Elsewhere", amount=Decimal("1.00")
        )
        self.login_as(self.owner)
        self.assertEqual(self.patch_item(item, {"name": "Here"}).status_code, 404)
        self.assertEqual(self.client.delete(self.item_url(item)).status_code, 404)
        self.assertTrue(BudgetItem.objects.filter(pk=item.pk).exists())

    def test_a_budget_item_is_deleted_by_whoever_works_in_the_project(self):
        item = BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("125.50")
        )
        self.login_as(self.viewer)
        self.assertEqual(self.client.delete(self.item_url(item)).status_code, 403)
        self.login_as(self.member)
        self.assertEqual(self.client.delete(self.item_url(item)).status_code, 204)
        self.assertFalse(BudgetItem.objects.filter(pk=item.pk).exists())
        # Its name stays in the history.
        rows = self.client.get(self.history_url()).json()
        self.assertEqual(
            [(row["verb"], row["target_title"], row["actor"]) for row in rows],
            [("budget_item_deleted", "Licences", user_json(self.member))],
        )

    def test_the_budget_shows_the_items_the_total_and_what_is_left(self):
        Project.objects.filter(pk=self.project.pk).update(
            planned_budget=Decimal("12500.50")
        )
        licences = BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("1000"), updated_by=self.member
        )
        hardware = BudgetItem.objects.create(
            project=self.project, name="Hardware", amount=Decimal("250.50")
        )
        self.login_as(self.viewer)
        response = self.client.get(self.budget_url())
        self.assertEqual(response.status_code, 200)
        data = response.json()
        items = data.pop("items")
        for row in items:
            row.pop("created_at")
            row.pop("updated_at")
        # In the order they were made, each saying who changed it last.
        self.assertEqual(
            items,
            [
                {
                    "id": licences.pk,
                    "project_id": self.project.pk,
                    "name": "Licences",
                    "amount": "1000.00",
                    "updated_by": user_json(self.member),
                },
                {
                    "id": hardware.pk,
                    "project_id": self.project.pk,
                    "name": "Hardware",
                    "amount": "250.50",
                    "updated_by": None,
                },
            ],
        )
        self.assertEqual(
            data,
            {"planned_budget": "12500.50", "total": "1250.50", "remaining": "11250.00"},
        )

    def test_a_budget_that_spent_more_than_planned_says_by_how_much(self):
        Project.objects.filter(pk=self.project.pk).update(
            planned_budget=Decimal("1000.00")
        )
        BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("1500.00")
        )
        self.login_as(self.member)
        data = self.client.get(self.budget_url()).json()
        self.assertEqual((data["total"], data["remaining"]), ("1500.00", "-500.00"))

    def test_a_budget_without_items_and_without_a_planned_sum(self):
        self.login_as(self.member)
        self.assertEqual(
            self.client.get(self.budget_url()).json(),
            {"items": [], "total": "0.00", "planned_budget": None, "remaining": None},
        )

    def test_who_sees_the_budget(self):
        self.member.email = "carol@example.com"
        self.member.save()
        BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("1000.00"), updated_by=self.member
        )
        # A lead who is not in the project does not get the emails.
        self.login_as(self.outsider)
        rows = self.client.get(self.budget_url()).json()["items"]
        self.assertEqual(rows[0]["updated_by"]["email"], "")
        self.login_as(self.viewer)
        rows = self.client.get(self.budget_url()).json()["items"]
        self.assertEqual(rows[0]["updated_by"]["email"], "carol@example.com")
        self.login_as(self.stranger)
        self.assertEqual(self.client.get(self.budget_url()).status_code, 404)
        self.assertEqual(Client().get(self.budget_url()).status_code, 401)

    def test_a_removed_participant_keeps_their_budget_items(self):
        BudgetItem.objects.create(
            project=self.project, name="Licences", amount=Decimal("1000.00"), updated_by=self.member
        )
        self.project.memberships.get(user=self.member).delete()
        self.login_as(self.owner)
        rows = self.client.get(self.budget_url()).json()["items"]
        self.assertEqual(
            (rows[0]["name"], rows[0]["updated_by"]), ("Licences", user_json(self.member))
        )

    def test_budget_items_are_written_down(self):
        self.login_as(self.member)
        self.post_item({"name": "Licences", "amount": "1000.00"})
        item = BudgetItem.objects.get()
        self.patch_item(item, {"amount": "1500.00"})
        self.client.delete(self.item_url(item))
        # Newest first; a deleted item keeps its name.
        self.assertEqual(
            [(row["verb"], row["target_title"], row["changes"]) for row in self.client.get(self.history_url()).json()],
            [
                ("budget_item_deleted", "Licences", []),
                (
                    "budget_item_edited",
                    "Licences",
                    [{"field": "amount", "old": "1000.00", "new": "1500.00"}],
                ),
                ("budget_item_added", "Licences", []),
            ],
        )

    def test_making_or_changing_a_budget_item_is_an_activity(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        day = timedelta(days=1)
        Project.objects.update(updated_at=start)
        Membership.objects.update(created_at=start)
        self.login_as(self.member)
        self.post_item({"name": "Licences", "amount": "1000.00"})
        item = BudgetItem.objects.get()
        # An item made two days after the project.
        BudgetItem.objects.filter(pk=item.pk).update(updated_at=start + 2 * day)
        response = self.client.get(self.project_url())
        self.assertEqual(
            response.json()["last_activity_at"], api_timestamp(start + 2 * day)
        )
        # A changed item counts like a made one.
        BudgetItem.objects.filter(pk=item.pk).update(updated_at=start + 5 * day)
        response = self.client.get(self.project_url())
        self.assertEqual(
            response.json()["last_activity_at"], api_timestamp(start + 5 * day)
        )
        # A deleted one is gone, so the project's own moment moves instead.
        Project.objects.filter(pk=self.project.pk).update(updated_at=start)
        self.client.delete(self.item_url(item))
        self.project.refresh_from_db()
        self.assertGreater(self.project.updated_at, start)

    def project_url(self):
        return f"/api/projects/{self.project.pk}"

    def test_the_project_lead_deletes_the_project(self):
        self.login_as(self.owner)
        response = self.client.delete(self.project_url())
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Project.objects.filter(pk=self.project.pk).exists())
        self.assertFalse(
            Membership.objects.filter(project_id=self.project.pk).exists()
        )
        self.assertFalse(Task.objects.filter(project_id=self.project.pk).exists())
        # The people stay, only their membership of this project goes.
        self.assertTrue(User.objects.filter(pk=self.admin.pk).exists())
        self.assertTrue(Project.objects.filter(pk=self.other.pk).exists())

    def test_only_the_project_lead_deletes_the_project(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                self.assertEqual(self.client.delete(self.project_url()).status_code, expected)
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())

    def test_shows_when_something_last_happened_in_a_project(self):
        # A participant was added a day after the project, a task a day after that.
        # The half second keeps the expected JSON form from losing the milliseconds.
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        day = timedelta(days=1)
        Project.objects.update(updated_at=start)
        Membership.objects.update(created_at=start + day)
        task = Task.objects.create(project=self.project, title="Spec")
        Task.objects.filter(pk=task.pk).update(
            created_at=start + 2 * day, updated_at=start + 2 * day
        )
        self.login_as(self.outsider)
        by_name = {
            project["name"]: project
            for project in self.client.get("/api/projects").json()
        }
        self.assertEqual(
            by_name["Apollo"]["last_activity_at"], api_timestamp(start + 2 * day)
        )
        self.assertEqual(
            by_name["Zephyr"]["last_activity_at"], api_timestamp(start + day)
        )
        # A changed task counts like a made one.
        Task.objects.filter(pk=task.pk).update(updated_at=start + 5 * day)
        response = self.client.get(f"/api/projects/{self.project.pk}")
        self.assertEqual(
            response.json()["last_activity_at"], api_timestamp(start + 5 * day)
        )

    def test_editing_a_project_is_an_activity_too(self):
        self.login_as(self.owner)
        self.patch_project(self.project, {"description": "New text"})
        self.project.refresh_from_db()
        response = self.client.get(f"/api/projects/{self.project.pk}")
        self.assertEqual(
            response.json()["last_activity_at"], api_timestamp(self.project.updated_at)
        )

    def test_project_detail_shows_my_role(self):
        for user, role in ((self.owner, "owner"), (self.viewer, "viewer")):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.get(f"/api/projects/{self.project.pk}")
                self.assertEqual(response.json()["role"], role)

    def test_project_is_invisible_to_non_members(self):
        self.login_as(self.stranger)
        for url in (
            f"/api/projects/{self.project.pk}",
            self.members_url(),
            self.tasks_url(),
        ):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_a_lead_can_look_into_a_project_they_are_not_in(self):
        self.login_as(self.outsider)
        response = self.client.get(f"/api/projects/{self.project.pk}")
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["role"])
        self.assertEqual(
            response.json()["lead"],
            {"id": self.owner.pk, "username": "alice", "first_name": "", "last_name": ""},
        )
        self.assertEqual(len(self.client.get(self.members_url()).json()), 4)
        self.assertEqual(self.client.get(self.tasks_url()).status_code, 200)

    def test_looking_into_a_project_does_not_give_rights_in_it(self):
        self.login_as(self.outsider)
        # The project can be seen, so the answer says "not yours to change", not "not found".
        response = self.post(
            self.members_url(), {"user_id": self.stranger.pk, "role": "viewer"}
        )
        self.assertEqual(response.status_code, 403)
        response = self.post(self.tasks_url(), {"title": "Spec"})
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.project.memberships.filter(user=self.stranger).exists())
        self.assertFalse(Task.objects.exists())

    def test_a_project_that_cannot_be_seen_is_still_not_found_on_a_write(self):
        self.login_as(self.stranger)
        self.assertEqual(
            self.post(self.tasks_url(), {"title": "Spec"}).status_code, 404
        )

    def test_lists_members_with_their_roles(self):
        self.login_as(self.viewer)
        response = self.client.get(self.members_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [
                (member["user"]["username"], member["role"])
                for member in response.json()
            ],
            [
                ("alice", "owner"),
                ("bob", "admin"),
                ("carol", "member"),
                ("dave", "viewer"),
            ],
        )
        self.assertEqual(
            response.json()[0],
            {
                "id": Membership.objects.get(user=self.owner).pk,
                "user": user_json(self.owner),
                "project_id": self.project.pk,
                "role": "owner",
                "responsibilities": "",
                "status": "active",
                "task_count": 0,
                "done_tasks": 0,
                "progress": 0,
                "last_activity_at": api_timestamp(
                    Membership.objects.get(user=self.owner).created_at
                ),
            },
        )

    def test_the_project_lead_adds_a_member_with_the_role_they_choose(self):
        for role in ("admin", "member", "viewer"):
            with self.subTest(role=role):
                Membership.objects.filter(user=self.outsider).delete()
                self.login_as(self.owner)
                response = self.post(
                    self.members_url(), {"user_id": self.outsider.pk, "role": role}
                )
                membership = Membership.objects.get(
                    user=self.outsider, project=self.project
                )
                self.assertEqual(response.status_code, 201)
                self.assertEqual(
                    response.json(),
                    {
                        "id": membership.pk,
                        "user": user_json(self.outsider),
                        "project_id": self.project.pk,
                        "role": role,
                        "responsibilities": "",
                        "status": "active",
                    },
                )

    def test_the_lead_cannot_add_a_second_lead(self):
        self.login_as(self.owner)
        response = self.post(
            self.members_url(), {"user_id": self.stranger.pk, "role": "owner"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "A project has one lead."})
        self.assertFalse(self.project.memberships.filter(user=self.stranger).exists())

    def test_only_the_project_lead_adds_a_member(self):
        # Participants get a refusal; a lead who is not in the project cannot even see it.
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.post(
                    self.members_url(),
                    {"user_id": self.stranger.pk, "role": "viewer"},
                )
                self.assertEqual(response.status_code, expected)
        self.assertFalse(self.project.memberships.filter(user=self.stranger).exists())

    def member_url(self, user):
        membership = self.project.memberships.get(user=user)
        return f"/api/projects/{self.project.pk}/members/{membership.pk}"

    def test_the_project_lead_removes_a_member(self):
        self.login_as(self.owner)
        response = self.client.delete(self.member_url(self.member))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(self.project.memberships.filter(user=self.member).exists())
        # From then on the person neither sees nor can open the project.
        self.login_as(self.member)
        names = [project["name"] for project in self.client.get("/api/projects").json()]
        self.assertNotIn("Apollo", names)
        self.assertEqual(self.client.get(f"/api/projects/{self.project.pk}").status_code, 404)

    def test_the_tasks_of_a_removed_member_stay_without_an_assignee(self):
        task = Task.objects.create(project=self.project, title="Spec", assignee=self.member)
        self.login_as(self.owner)
        self.client.delete(self.member_url(self.member))
        task.refresh_from_db()
        self.assertIsNone(task.assignee)

    def test_the_project_lead_cannot_be_removed(self):
        self.login_as(self.owner)
        response = self.client.delete(self.member_url(self.owner))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(self.project.memberships.filter(user=self.owner).exists())

    def test_only_the_project_lead_removes_a_member(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.delete(self.member_url(self.viewer))
                self.assertEqual(response.status_code, expected)
        self.assertTrue(self.project.memberships.filter(user=self.viewer).exists())

    def test_a_member_of_another_project_is_not_found_here(self):
        elsewhere = self.other.memberships.get(user=self.outsider)
        self.login_as(self.owner)
        response = self.client.delete(f"/api/projects/{self.project.pk}/members/{elsewhere.pk}")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Membership.objects.filter(pk=elsewhere.pk).exists())

    def test_removing_a_member_is_an_activity_too(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        Project.objects.filter(pk=self.project.pk).update(updated_at=start)
        Membership.objects.filter(project=self.project).update(created_at=start)
        self.login_as(self.owner)
        self.client.delete(self.member_url(self.member))
        self.project.refresh_from_db()
        self.assertGreater(self.project.updated_at, start)

    def patch_member(self, user, payload):
        url = self.member_url(user)
        return self.client.patch(url, payload, content_type="application/json")

    def test_lists_each_participant_with_their_tasks_and_last_activity(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        day = timedelta(days=1)
        Membership.objects.filter(project=self.project, user=self.member).update(
            created_at=start
        )
        # Three tasks, one of them finished, the last change three days later.
        for number, (status, later) in enumerate((("todo", 1), ("done", 2), ("todo", 3))):
            task = Task.objects.create(
                project=self.project,
                title=f"Task {number}",
                assignee=self.member,
                status=status,
            )
            Task.objects.filter(pk=task.pk).update(updated_at=start + later * day)
        self.login_as(self.owner)
        by_name = {
            member["user"]["username"]: member
            for member in self.client.get(self.members_url()).json()
        }
        carol = by_name["carol"]
        self.assertEqual(
            (carol["task_count"], carol["done_tasks"], carol["progress"]), (3, 1, 33)
        )
        self.assertEqual(carol["last_activity_at"], api_timestamp(start + 3 * day))
        self.assertEqual(carol["status"], "active")
        self.assertEqual(carol["responsibilities"], "")
        # Somebody without tasks was last active when they were added.
        dave = by_name["dave"]
        self.assertEqual(
            (dave["task_count"], dave["done_tasks"], dave["progress"]), (0, 0, 0)
        )
        added = Membership.objects.get(project=self.project, user=self.viewer).created_at
        self.assertEqual(dave["last_activity_at"], api_timestamp(added))

    def test_the_lead_sets_what_a_participant_is_responsible_for(self):
        self.login_as(self.owner)
        response = self.patch_member(self.member, {"responsibilities": "Front end"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["responsibilities"], "Front end")
        membership = self.project.memberships.get(user=self.member)
        self.assertEqual(membership.responsibilities, "Front end")

    def test_a_participant_sets_their_own_status_and_the_others_see_it(self):
        self.login_as(self.member)
        response = self.patch_member(self.member, {"status": "inactive"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "inactive")
        self.login_as(self.owner)
        statuses = {
            member["user"]["username"]: member["status"]
            for member in self.client.get(self.members_url()).json()
        }
        self.assertEqual(statuses["carol"], "inactive")

    def test_nobody_changes_another_participants_status(self):
        for user, target, expected in (
            (self.owner, self.member, 403),
            (self.member, self.viewer, 403),
            (self.outsider, self.member, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.patch_member(target, {"status": "inactive"})
                self.assertEqual(response.status_code, expected)
        self.assertEqual(self.project.memberships.get(user=self.member).status, "active")
        self.assertEqual(self.project.memberships.get(user=self.viewer).status, "active")

    def test_only_the_project_lead_sets_responsibilities(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                # Each tries it on somebody who is in the project.
                target = self.member if user is self.outsider else user
                response = self.patch_member(target, {"responsibilities": "Everything"})
                self.assertEqual(response.status_code, expected)
        self.assertFalse(Membership.objects.exclude(responsibilities="").exists())

    def test_rejects_an_unknown_participant_status(self):
        self.login_as(self.member)
        response = self.patch_member(self.member, {"status": "away"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "status"]
        )

    def test_rejects_adding_someone_who_is_already_a_member(self):
        self.login_as(self.owner)
        response = self.post(self.members_url(), {"user_id": self.admin.pk})
        self.assertEqual(response.status_code, 409)

    def test_rejects_adding_an_unknown_or_inactive_user(self):
        self.login_as(self.owner)
        for user_id in (self.inactive.pk, 999_999):
            with self.subTest(user_id=user_id):
                response = self.post(self.members_url(), {"user_id": user_id})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json(), {"detail": "Unknown user."})

    def test_lists_only_the_tasks_of_the_project(self):
        mine = Task.objects.create(project=self.project, title="Spec")
        Task.objects.create(project=self.other, title="Elsewhere")
        self.login_as(self.viewer)
        response = self.client.get(self.tasks_url())
        self.assertEqual([task["id"] for task in response.json()], [mine.pk])

    def test_the_project_lead_adds_a_task(self):
        self.login_as(self.owner)
        # The answer says whether the deadline is near, so the day is pinned.
        with mock.patch("core.schemas.date") as clock:
            clock.today.return_value = date(2026, 12, 20)
            response = self.post(
                self.tasks_url(),
                {
                    "title": "Write spec",
                    "description": "First draft",
                    "assignee_id": self.viewer.pk,
                    "status": "in_progress",
                    "due_date": "2026-12-31",
                },
            )
        task = Task.objects.get(title="Write spec")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data.pop("created_at"), api_timestamp(task.created_at))
        self.assertEqual(data.pop("updated_at"), api_timestamp(task.updated_at))
        self.assertEqual(
            data,
            {
                "id": task.pk,
                "project_id": self.project.pk,
                "title": "Write spec",
                "description": "First draft",
                "status": "in_progress",
                "due_date": "2026-12-31",
                "assignee": user_json(self.viewer),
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

    def test_only_the_project_lead_adds_tasks(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.post(self.tasks_url(), {"title": "Spec"})
                self.assertEqual(response.status_code, expected)
        self.assertFalse(Task.objects.exists())

    def test_rejects_a_task_assigned_outside_the_project(self):
        self.login_as(self.owner)
        response = self.post(
            self.tasks_url(), {"title": "Spec", "assignee_id": self.outsider.pk}
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json(),
            {
                "detail": [
                    {
                        "type": "value_error",
                        "loc": ["body", "payload", "assignee_id"],
                        "msg": "The assignee must be a member of the project.",
                    }
                ]
            },
        )

    def test_rejects_an_invalid_task(self):
        self.login_as(self.owner)
        response = self.post(self.tasks_url(), {"title": ""})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "title"]
        )
        self.assertFalse(Task.objects.exists())

    def task_url(self, task):
        return f"/api/projects/{self.project.pk}/tasks/{task.pk}"

    def patch_task(self, task, payload):
        url = self.task_url(task)
        return self.client.patch(url, payload, content_type="application/json")

    def test_the_assignee_says_how_far_their_task_is(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"status": "in_progress"})
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "in_progress")
        self.assertEqual(response.json()["updated_at"], api_timestamp(task.updated_at))
        self.assertEqual(task.status, "in_progress")

    def test_the_project_lead_sets_the_status_of_any_task(self):
        for assignee in (None, self.member):
            with self.subTest(assignee=assignee and assignee.username):
                task = Task.objects.create(
                    project=self.project, title="Spec", assignee=assignee
                )
                self.login_as(self.owner)
                response = self.patch_task(task, {"status": "done"})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["status"], "done")

    def test_nobody_else_changes_a_task(self):
        theirs = Task.objects.create(
            project=self.project, title="Theirs", assignee=self.member
        )
        nobodys = Task.objects.create(project=self.project, title="Nobodys")
        for user, task, expected in (
            (self.admin, theirs, 403),
            (self.member, nobodys, 403),
            (self.viewer, theirs, 403),
            (self.outsider, theirs, 403),
            (self.stranger, theirs, 404),
        ):
            with self.subTest(user=user.username, task=task.title):
                self.login_as(user)
                response = self.patch_task(task, {"status": "done"})
                self.assertEqual(response.status_code, expected)
        self.assertEqual(Task.objects.get(pk=theirs.pk).status, "todo")
        self.assertEqual(Task.objects.get(pk=nobodys.pk).status, "todo")

    def test_an_anonymous_request_to_change_a_task_is_refused(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        response = Client().patch(
            self.task_url(task), {"status": "done"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 401)

    def test_a_task_of_another_project_is_not_found_here(self):
        elsewhere = Task.objects.create(project=self.other, title="Elsewhere")
        self.login_as(self.owner)
        response = self.patch_task(elsewhere, {"status": "done"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Task.objects.get(pk=elsewhere.pk).status, "todo")

    def test_rejects_an_unknown_task_status(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"status": "soon"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "status"]
        )
        self.assertEqual(Task.objects.get(pk=task.pk).status, "todo")

    def test_changing_a_status_is_an_activity_and_shows_in_the_progress(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        Task.objects.filter(pk=task.pk).update(updated_at=start)
        self.login_as(self.member)
        response = self.patch_task(task, {"status": "done", "report": "Written."})
        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertGreater(task.updated_at, start)
        # The others in the project see the result at once.
        self.login_as(self.viewer)
        detail = self.client.get(self.project_url()).json()
        self.assertEqual(detail["progress"], 100)
        self.assertEqual(detail["last_activity_at"], api_timestamp(task.updated_at))
        members = self.client.get(self.members_url()).json()
        carol = next(
            member for member in members if member["user"]["username"] == "carol"
        )
        self.assertEqual(
            (carol["task_count"], carol["done_tasks"], carol["progress"]), (1, 1, 100)
        )
        self.assertEqual(carol["last_activity_at"], api_timestamp(task.updated_at))

    def review_url(self, task):
        return self.task_url(task) + "/review"

    def test_the_assignee_sends_a_finished_task_for_review(self):
        task = Task.objects.create(
            project=self.project,
            title="Spec",
            assignee=self.member,
            status="done",
            report="Written.",
        )
        self.login_as(self.member)
        response = self.client.post(self.review_url(task))
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(task.review_requested_at)
        self.assertEqual(
            response.json()["review_requested_at"],
            api_timestamp(task.review_requested_at),
        )
        # Sending is something that happened in the task and in the project.
        self.assertGreaterEqual(task.updated_at, task.review_requested_at)
        self.login_as(self.owner)
        tasks = self.client.get(self.tasks_url()).json()
        self.assertEqual(
            [row["title"] for row in tasks if row["review_requested_at"]], ["Spec"]
        )
        detail = self.client.get(self.project_url()).json()
        self.assertEqual(detail["last_activity_at"], api_timestamp(task.updated_at))

    def test_only_the_assignee_sends_a_task_for_review(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member, status="done"
        )
        nobodys = Task.objects.create(
            project=self.project, title="Nobodys", status="done"
        )
        for user, target, expected in (
            # The lead looks at what waits and sends nothing.
            (self.owner, task, 403),
            (self.admin, task, 403),
            (self.viewer, task, 403),
            (self.member, nobodys, 403),
            (self.outsider, task, 403),
            (self.stranger, task, 404),
        ):
            with self.subTest(user=user.username, task=target.title):
                self.login_as(user)
                response = self.client.post(self.review_url(target))
                self.assertEqual(response.status_code, expected)
        self.assertFalse(Task.objects.exclude(review_requested_at=None).exists())

    def test_a_viewer_who_is_the_assignee_does_not_send_a_task_for_review(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.viewer, status="done"
        )
        self.login_as(self.viewer)
        response = self.client.post(self.review_url(task))
        self.assertEqual(response.status_code, 403)
        task.refresh_from_db()
        self.assertIsNone(task.review_requested_at)

    def test_only_a_finished_task_is_sent_for_review(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        response = self.client.post(self.review_url(task))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json(), {"detail": "Finish the task before sending it for review."}
        )
        task.refresh_from_db()
        self.assertIsNone(task.review_requested_at)

    def test_sending_a_task_twice_keeps_the_first_moment(self):
        task = Task.objects.create(
            project=self.project,
            title="Spec",
            assignee=self.member,
            status="done",
            report="Written.",
        )
        self.login_as(self.member)
        self.client.post(self.review_url(task))
        task.refresh_from_db()
        first = task.review_requested_at
        self.assertIsNotNone(first)
        self.client.post(self.review_url(task))
        task.refresh_from_db()
        self.assertEqual(task.review_requested_at, first)

    def test_a_task_taken_back_no_longer_waits_for_a_review(self):
        task = Task.objects.create(
            project=self.project,
            title="Spec",
            assignee=self.member,
            status="done",
            report="Written.",
        )
        self.login_as(self.member)
        self.client.post(self.review_url(task))
        # The lead correcting the text leaves it waiting.
        self.login_as(self.owner)
        self.patch_task(task, {"title": "Spec, second draft"})
        task.refresh_from_db()
        self.assertIsNotNone(task.review_requested_at)
        # Taking it out of "done" takes it back from the lead, whoever does that.
        for user, status in ((self.owner, "todo"), (self.member, "in_progress")):
            with self.subTest(user=user.username):
                task.status = "done"
                task.review_requested_at = datetime(2026, 1, 1, tzinfo=timezone.utc)
                task.save()
                self.login_as(user)
                response = self.patch_task(task, {"status": status})
                self.assertEqual(response.status_code, 200)
                self.assertIsNone(response.json()["review_requested_at"])
        task.refresh_from_db()
        self.assertIsNone(task.review_requested_at)

    def test_an_anonymous_request_to_send_a_task_for_review_is_refused(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member, status="done"
        )
        response = Client().post(self.review_url(task))
        self.assertEqual(response.status_code, 401)

    def decision_url(self, task):
        return self.review_url(task) + "/decision"

    def comments_url(self, task):
        return self.task_url(task) + "/comments"

    def waiting_task(self, title="Spec", **fields):
        """A finished task that its assignee has sent to the lead."""
        task = Task.objects.create(
            project=self.project, title=title, assignee=self.member, status="done"
        )
        Task.objects.filter(pk=task.pk).update(
            review_requested_at=datetime(2026, 1, 1, 12, tzinfo=timezone.utc), **fields
        )
        return task

    def test_the_lead_approves_a_task_that_waits_for_review(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        response = self.post(self.decision_url(task), {"decision": "approved"})
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (task.status, task.review_requested_at, task.review_decision),
            ("done", None, "approved"),
        )
        self.assertEqual(
            response.json()["review_decided_at"], api_timestamp(task.review_decided_at)
        )
        # It no longer waits, but keeps its mark.
        rows = self.client.get(self.tasks_url()).json()
        self.assertEqual(
            [(row["review_requested_at"], row["review_decision"]) for row in rows],
            [(None, "approved")],
        )

    def test_the_lead_returns_a_task_with_what_has_to_be_corrected(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        response = self.post(
            self.decision_url(task),
            {"decision": "returned", "comment": "  The numbers are last year's.  "},
        )
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (task.status, task.review_requested_at, task.review_decision),
            ("in_progress", None, "returned"),
        )
        # The note is a comment, and the assignee reads it.
        self.login_as(self.member)
        comments = self.client.get(self.comments_url(task)).json()
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0]["author"], user_json(self.owner))
        self.assertEqual(comments[0]["text"], "The numbers are last year's.")
        rows = self.client.get(self.tasks_url()).json()
        self.assertEqual(
            (rows[0]["status"], rows[0]["review_decision"]),
            ("in_progress", "returned"),
        )

    def test_a_task_is_returned_only_with_a_note(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        for note in ("", "   "):
            with self.subTest(note=note):
                response = self.post(
                    self.decision_url(task), {"decision": "returned", "comment": note}
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", "comment"]
                )
        task.refresh_from_db()
        self.assertEqual((task.status, task.review_decision), ("done", ""))
        self.assertIsNotNone(task.review_requested_at)
        self.assertFalse(TaskComment.objects.exists())

    def test_only_the_project_lead_decides_about_a_sent_task(self):
        task = self.waiting_task()
        for user, expected in (
            (self.admin, 403),
            # The assignee sends the task and does not judge it.
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.post(self.decision_url(task), {"decision": "approved"})
                self.assertEqual(response.status_code, expected)
        task.refresh_from_db()
        self.assertEqual(
            (task.review_requested_at is None, task.review_decision), (False, "")
        )

    def test_an_anonymous_request_to_decide_is_refused(self):
        task = self.waiting_task()
        response = Client().post(
            self.decision_url(task), {"decision": "approved"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 401)

    def test_only_a_task_that_waits_gets_a_decision(self):
        unsent = Task.objects.create(
            project=self.project, title="Unsent", assignee=self.member, status="done"
        )
        being_worked_on = Task.objects.create(
            project=self.project, title="Being worked on", assignee=self.member
        )
        decided = self.waiting_task(title="Decided")
        self.login_as(self.owner)
        self.post(self.decision_url(decided), {"decision": "approved"})
        for task in (unsent, being_worked_on, decided):
            with self.subTest(task=task.title):
                response = self.post(self.decision_url(task), {"decision": "approved"})
                self.assertEqual(response.status_code, 409)
                self.assertEqual(
                    response.json(), {"detail": "The task was not sent for review."}
                )

    def test_rejects_an_unknown_decision(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        response = self.post(self.decision_url(task), {"decision": "maybe"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "decision"]
        )

    def test_an_approval_may_carry_a_comment(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        response = self.post(
            self.decision_url(task), {"decision": "approved", "comment": "Well done."}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [comment.text for comment in TaskComment.objects.filter(task=task)],
            ["Well done."],
        )

    def test_a_returned_task_waits_again_once_it_is_finished_and_sent(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        self.post(
            self.decision_url(task), {"decision": "returned", "comment": "Fix it."}
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"status": "done", "report": "Corrected."})
        # Done again, the task has answered the return; it waits only once it is sent.
        self.assertEqual(response.json()["review_decision"], "")
        self.assertIsNone(response.json()["review_requested_at"])
        self.client.post(self.review_url(task))
        task.refresh_from_db()
        self.assertEqual(
            (task.review_requested_at is None, task.review_decision), (False, "")
        )

    def test_an_approval_is_dropped_once_the_task_is_worked_on_again(self):
        task = self.waiting_task()
        self.login_as(self.owner)
        self.post(self.decision_url(task), {"decision": "approved"})
        self.login_as(self.member)
        response = self.patch_task(task, {"status": "in_progress"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (response.json()["review_decision"], response.json()["review_decided_at"]),
            ("", None),
        )

    def test_a_participant_comments_on_a_task(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        start = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        Task.objects.filter(pk=task.pk).update(updated_at=start)
        self.login_as(self.member)
        response = self.post(self.comments_url(task), {"text": "  Half of it is written.  "})
        comment = TaskComment.objects.get(task=task)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": comment.pk,
                "task_id": task.pk,
                "author": user_json(self.member),
                "text": "Half of it is written.",
                "created_at": api_timestamp(comment.created_at),
            },
        )
        # The others in the project read it, and it counts as activity.
        self.login_as(self.viewer)
        rows = self.client.get(self.comments_url(task)).json()
        self.assertEqual([row["text"] for row in rows], ["Half of it is written."])
        task.refresh_from_db()
        self.assertGreater(task.updated_at, start)

    def test_an_admin_comments_too_but_nobody_else(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        for user, expected in (
            (self.admin, 201),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.post(self.comments_url(task), {"text": "A note"})
                self.assertEqual(response.status_code, expected)
        self.assertEqual(TaskComment.objects.count(), 1)

    def test_an_anonymous_request_to_comment_is_refused(self):
        task = Task.objects.create(project=self.project, title="Spec")
        response = Client().post(
            self.comments_url(task), {"text": "A note"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 401)

    def test_a_comment_needs_text(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        for payload in ({"text": ""}, {"text": "   "}, {}):
            with self.subTest(payload=payload):
                response = self.post(self.comments_url(task), payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", "text"]
                )
        self.assertFalse(TaskComment.objects.exists())

    def test_comments_are_listed_oldest_first(self):
        task = Task.objects.create(project=self.project, title="Spec")
        start = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        for seconds, text in enumerate(("First", "Second", "Third")):
            comment = TaskComment.objects.create(task=task, author=self.member, text=text)
            TaskComment.objects.filter(pk=comment.pk).update(
                created_at=start + timedelta(seconds=seconds)
            )
        self.login_as(self.owner)
        rows = self.client.get(self.comments_url(task)).json()
        self.assertEqual([row["text"] for row in rows], ["First", "Second", "Third"])

    def test_a_lead_who_is_only_looking_reads_comments_without_emails(self):
        # An address to hide; the others in the project still see it.
        self.member.email = "carol@example.com"
        self.member.save()
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        TaskComment.objects.create(task=task, author=self.member, text="A note")
        self.login_as(self.member)
        rows = self.client.get(self.comments_url(task)).json()
        self.assertEqual(rows[0]["author"]["email"], "carol@example.com")
        self.login_as(self.outsider)
        response = self.client.get(self.comments_url(task))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()[0]["author"]["email"], "")
        self.assertEqual(response.json()[0]["author"]["username"], "carol")

    def test_comments_of_another_project_are_not_found_here(self):
        elsewhere = Task.objects.create(project=self.other, title="Elsewhere")
        self.login_as(self.owner)
        self.assertEqual(self.client.get(self.comments_url(elsewhere)).status_code, 404)
        response = self.post(self.comments_url(elsewhere), {"text": "A note"})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(TaskComment.objects.count(), 0)

    def test_the_assignee_writes_the_report_of_their_task(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"report": "  I rewrote the intro.  "})
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(task.report, "I rewrote the intro.")
        self.assertEqual(response.json()["report"], "I rewrote the intro.")

    def test_only_the_assignee_writes_the_report(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        for user, expected in (
            (self.owner, 403),
            (self.admin, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.patch_task(task, {"report": "Not mine to write."})
                self.assertEqual(response.status_code, expected)
        task.refresh_from_db()
        self.assertEqual(task.report, "")

    def test_an_anonymous_request_to_write_a_report_is_refused(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        response = Client().patch(
            self.task_url(task), {"report": "A report"}, content_type="application/json"
        )
        self.assertEqual(response.status_code, 401)

    def test_the_assignee_cannot_finish_their_task_without_a_report(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        for changes in ({"status": "done"}, {"status": "done", "report": "   "}):
            with self.subTest(changes=changes):
                response = self.patch_task(task, changes)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", "report"]
                )
        task.refresh_from_db()
        self.assertEqual((task.status, task.report), ("todo", ""))
        # The report may come with the finishing.
        response = self.patch_task(task, {"status": "done", "report": "Written."})
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual((task.status, task.report), ("done", "Written."))

    def test_the_lead_may_finish_a_task_without_a_report(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.owner)
        response = self.patch_task(task, {"status": "done"})
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual((task.status, task.report), ("done", ""))

    def test_a_finished_task_keeps_its_report(self):
        task = Task.objects.create(
            project=self.project,
            title="Spec",
            assignee=self.member,
            status="done",
            report="Written.",
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"report": ""})
        self.assertEqual(response.status_code, 422)
        # Taken back into work, the report may go.
        response = self.patch_task(task, {"status": "in_progress", "report": ""})
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual((task.status, task.report), ("in_progress", ""))

    def test_a_task_is_sent_for_review_only_with_a_report(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member, status="done"
        )
        self.login_as(self.member)
        response = self.client.post(self.review_url(task))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json(), {"detail": "The task has no report yet."})
        task.refresh_from_db()
        self.assertIsNone(task.review_requested_at)
        self.patch_task(task, {"report": "Written."})
        response = self.client.post(self.review_url(task))
        self.assertEqual(response.status_code, 200)

    def reports_url(self):
        return f"/api/projects/{self.project.pk}/reports"

    def membership_id(self, user):
        return self.project.memberships.get(user=user).pk

    def reported_task(self, assignee, title, report, day, **fields):
        """A task whose assignee reported on a known day of January 2026."""
        task = Task.objects.create(
            project=self.project, title=title, assignee=assignee, **fields
        )
        Task.objects.filter(pk=task.pk).update(
            report=report,
            report_by=assignee,
            report_at=datetime(2026, 1, day, tzinfo=timezone.utc),
        )
        return task

    def test_the_reports_show_what_waits_and_everybodys_latest_report(self):
        self.reported_task(self.member, "Earlier", "First report.", 1)
        waiting = self.reported_task(
            self.member, "Waiting", "Please look.", 2, status="done"
        )
        # Sent for review only after the latest report below was written.
        Task.objects.filter(pk=waiting.pk).update(
            review_requested_at=datetime(2026, 1, 4, tzinfo=timezone.utc)
        )
        latest = self.reported_task(
            self.member, "Latest", "Latest report.", 3, status="done"
        )
        Task.objects.create(project=self.project, title="Unreported", assignee=self.admin)
        self.login_as_the_lead()
        response = self.client.get(self.reports_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "waiting": [
                    {
                        "task_id": waiting.pk,
                        "title": "Waiting",
                        "assignee": user_json(self.member),
                        "report": "Please look.",
                        "review_requested_at": "2026-01-04T00:00:00Z",
                    }
                ],
                # In the order of the members list.
                "participants": [
                    {
                        "id": self.membership_id(self.owner),
                        "user": user_json(self.owner),
                        "role": "owner",
                        "task_count": 0,
                        "reported_tasks": 0,
                        "latest_report": None,
                    },
                    {
                        "id": self.membership_id(self.admin),
                        "user": user_json(self.admin),
                        "role": "admin",
                        "task_count": 1,
                        "reported_tasks": 0,
                        "latest_report": None,
                    },
                    {
                        "id": self.membership_id(self.member),
                        "user": user_json(self.member),
                        "role": "member",
                        "task_count": 3,
                        "reported_tasks": 3,
                        "latest_report": {
                            "task_id": latest.pk,
                            "title": "Latest",
                            "status": "done",
                            "review_requested_at": None,
                            "review_decision": "",
                            "report": "Latest report.",
                            "report_at": "2026-01-03T00:00:00Z",
                        },
                    },
                    {
                        "id": self.membership_id(self.viewer),
                        "user": user_json(self.viewer),
                        "role": "viewer",
                        "task_count": 0,
                        "reported_tasks": 0,
                        "latest_report": None,
                    },
                ],
            },
        )

    def test_what_waits_is_listed_oldest_first(self):
        first = self.reported_task(self.member, "First", "A report.", 1, status="done")
        second = self.reported_task(self.admin, "Second", "Another.", 2, status="done")
        # The later report was sent first.
        for task, day in ((second, 3), (first, 5)):
            Task.objects.filter(pk=task.pk).update(
                review_requested_at=datetime(2026, 1, day, tzinfo=timezone.utc)
            )
        self.login_as_the_lead()
        rows = self.client.get(self.reports_url()).json()["waiting"]
        self.assertEqual([row["title"] for row in rows], ["Second", "First"])

    def test_writing_a_report_marks_when(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        self.patch_task(task, {"report": "Written."})
        task.refresh_from_db()
        self.assertIsNotNone(task.report_at)
        # A change of the status alone leaves the moment of the report alone.
        moment = task.report_at
        self.patch_task(task, {"status": "in_progress"})
        task.refresh_from_db()
        self.assertEqual(task.report_at, moment)
        # Emptied, the report takes its moment with it.
        self.patch_task(task, {"report": ""})
        task.refresh_from_db()
        self.assertIsNone(task.report_at)

    def test_a_lead_who_is_only_looking_reads_the_reports_without_emails(self):
        self.member.email = "carol@example.com"
        self.member.save()
        waiting = self.reported_task(
            self.member, "Waiting", "Please look.", 1, status="done"
        )
        Task.objects.filter(pk=waiting.pk).update(
            review_requested_at=datetime(2026, 1, 2, tzinfo=timezone.utc)
        )
        self.login_as(self.outsider)
        reports = self.client.get(self.reports_url()).json()
        carol = next(
            row for row in reports["participants"] if row["user"]["username"] == "carol"
        )
        self.assertEqual(carol["user"]["email"], "")
        self.assertEqual(reports["waiting"][0]["assignee"]["email"], "")
        # The project's own lead sees them.
        self.login_as_the_lead()
        reports = self.client.get(self.reports_url()).json()
        carol = next(
            row for row in reports["participants"] if row["user"]["username"] == "carol"
        )
        self.assertEqual(carol["user"]["email"], "carol@example.com")
        self.assertEqual(reports["waiting"][0]["assignee"]["email"], "carol@example.com")

    def test_only_leads_read_the_reports(self):
        for user in (self.admin, self.member, self.viewer):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.get(self.reports_url())
                self.assertEqual(response.status_code, 403)
                self.assertEqual(
                    response.json(), {"detail": "Only project leads read the reports."}
                )

    def test_a_stranger_gets_no_reports(self):
        self.login_as(self.stranger)
        self.assertEqual(self.client.get(self.reports_url()).status_code, 404)

    def test_an_anonymous_request_for_the_reports_is_refused(self):
        self.assertEqual(Client().get(self.reports_url()).status_code, 401)

    def test_an_anonymous_request_to_delete_a_task_is_refused(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        response = Client().delete(self.task_url(task))
        self.assertEqual(response.status_code, 401)

    def test_the_project_lead_edits_a_task(self):
        task = Task.objects.create(
            project=self.project, title="Old", description="Old text",
            assignee=self.member,
        )
        later = DUE + timedelta(days=5)
        self.login_as(self.owner)
        response = self.patch_task(
            task,
            {
                "title": "New",
                "description": "New text",
                "assignee_id": self.viewer.pk,
                "due_date": later.isoformat(),
                "status": "done",
            },
        )
        task.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data.pop("updated_at"), api_timestamp(task.updated_at))
        self.assertEqual(
            data,
            {
                "id": task.pk,
                "project_id": self.project.pk,
                "title": "New",
                "description": "New text",
                "status": "done",
                "due_date": later.isoformat(),
                "assignee": user_json(self.viewer),
                "created_at": api_timestamp(task.created_at),
                "review_requested_at": None,
                "review_decision": "",
                "review_decided_at": None,
                "report": "",
                "report_at": None,
                "report_by": None,
                # A finished task is not reminded of.
                "is_due_soon": False,
                "is_overdue": False,
            },
        )

    def test_the_fields_left_out_stay_as_they_are(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member, due_date=DUE
        )
        self.login_as(self.owner)
        response = self.patch_task(task, {"title": "Spec v2"})
        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(
            (task.title, task.description, task.assignee_id, task.due_date, task.status),
            ("Spec v2", "", self.member.pk, DUE, "todo"),
        )

    def test_the_lead_may_leave_a_task_without_an_assignee_or_a_date(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member, due_date=DUE
        )
        self.login_as(self.owner)
        response = self.patch_task(task, {"assignee_id": None, "due_date": None})
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["assignee"])
        self.assertIsNone(response.json()["due_date"])
        task.refresh_from_db()
        self.assertIsNone(task.assignee_id)
        self.assertIsNone(task.due_date)

    def test_nobody_but_the_lead_edits_a_task(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        for user, expected in (
            (self.admin, 403),
            # The assignee may set the status and nothing else.
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                # Valid values, so that the answer speaks of rights and not of form.
                for field, value in (
                    ("title", "Changed"),
                    ("description", "Changed"),
                    ("assignee_id", self.viewer.pk),
                    ("due_date", DUE.isoformat()),
                ):
                    with self.subTest(field=field):
                        response = self.patch_task(task, {field: value})
                        self.assertEqual(response.status_code, expected)
        task.refresh_from_db()
        self.assertEqual(
            (task.title, task.description, task.assignee_id, task.due_date),
            ("Spec", "", self.member.pk, None),
        )

    def test_the_assignee_changes_the_status_but_nothing_else(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"status": "done", "title": "Mine now"})
        self.assertEqual(response.status_code, 403)
        task.refresh_from_db()
        self.assertEqual((task.title, task.status), ("Spec", "todo"))
        response = self.patch_task(task, {"status": "in_progress"})
        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.status, "in_progress")

    def test_an_edited_task_keeps_the_rules_of_a_new_one(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.owner)
        response = self.patch_task(task, {"assignee_id": self.outsider.pk})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "assignee_id"]
        )
        response = self.patch_task(task, {"title": ""})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "title"]
        )
        task.refresh_from_db()
        self.assertEqual((task.title, task.assignee_id), ("Spec", self.member.pk))

    def test_the_project_lead_deletes_a_task(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        Project.objects.filter(pk=self.project.pk).update(updated_at=start)
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.owner)
        response = self.client.delete(self.task_url(task))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())
        # Deleting a task is something that happened in the project.
        self.project.refresh_from_db()
        self.assertGreater(self.project.updated_at, start)

    def test_nobody_but_the_lead_deletes_a_task(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.delete(self.task_url(task))
                self.assertEqual(response.status_code, expected)
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())

    def test_a_task_of_another_project_is_not_deleted_here(self):
        elsewhere = Task.objects.create(project=self.other, title="Elsewhere")
        self.login_as(self.owner)
        response = self.client.delete(self.task_url(elsewhere))
        self.assertEqual(response.status_code, 404)
        self.assertTrue(Task.objects.filter(pk=elsewhere.pk).exists())

    def test_a_task_field_cannot_be_emptied_with_null(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.owner)
        for field in ("title", "description", "status", "report"):
            with self.subTest(field=field):
                response = self.patch_task(task, {field: None})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", field]
                )
        # The assignee and the due date are the fields that may be emptied.
        response = self.patch_task(task, {"assignee_id": None})
        self.assertEqual(response.status_code, 200)
        task.refresh_from_db()
        self.assertEqual(
            (task.title, task.description, task.status, task.assignee_id),
            ("Spec", "", "todo", None),
        )

    def test_a_viewer_who_is_given_a_task_cannot_change_its_status(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.viewer
        )
        self.login_as(self.viewer)
        response = self.patch_task(task, {"status": "done"})
        self.assertEqual(response.status_code, 403)
        task.refresh_from_db()
        self.assertEqual(task.status, "todo")
        # The lead still may.
        self.login_as(self.owner)
        response = self.patch_task(task, {"status": "done"})
        self.assertEqual(response.status_code, 200)

    def test_a_lead_who_is_only_looking_does_not_see_emails(self):
        self.member.email, self.member.first_name = "carol@example.com", "Carol"
        self.member.save()
        Task.objects.create(
            project=self.project,
            title="Spec",
            assignee=self.member,
            report="Carol's report.",
            report_by=self.member,
        )
        self.login_as(self.outsider)
        carol = next(
            member
            for member in self.client.get(self.members_url()).json()
            if member["user"]["username"] == "carol"
        )
        # The name and the position are there; the email is not.
        self.assertEqual((carol["user"]["email"], carol["user"]["first_name"]), ("", "Carol"))
        tasks = self.client.get(self.tasks_url()).json()
        self.assertEqual(tasks[0]["assignee"]["email"], "")
        # Neither is the email of a report's writer.
        self.assertEqual(tasks[0]["report_by"]["email"], "")
        # Somebody in the project sees the emails, as the profile promises.
        self.login_as(self.viewer)
        carol = next(
            member
            for member in self.client.get(self.members_url()).json()
            if member["user"]["username"] == "carol"
        )
        self.assertEqual(carol["user"]["email"], "carol@example.com")
        tasks = self.client.get(self.tasks_url()).json()
        self.assertEqual(tasks[0]["assignee"]["email"], "carol@example.com")
        self.assertEqual(tasks[0]["report_by"]["email"], "carol@example.com")

    def test_an_update_with_nothing_in_it_is_refused(self):
        task = Task.objects.create(project=self.project, title="Spec")
        self.login_as(self.owner)
        for change in (
            lambda: self.patch_project(self.project, {}),
            lambda: self.patch_member(self.member, {}),
            lambda: self.patch_task(task, {}),
        ):
            with self.subTest():
                response = change()
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"detail": "Nothing to change."})

    def test_setting_responsibilities_is_an_activity_too(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        Project.objects.filter(pk=self.project.pk).update(updated_at=start)
        self.login_as(self.owner)
        response = self.patch_member(self.member, {"responsibilities": "Front end"})
        self.assertEqual(response.status_code, 200)
        self.project.refresh_from_db()
        self.assertGreater(self.project.updated_at, start)
        self.assertEqual(
            self.project.memberships.get(user=self.member).responsibilities, "Front end"
        )

    def checkpoints_url(self, project=None):
        return f"/api/projects/{(project or self.project).pk}/checkpoints"

    def checkpoint_url(self, checkpoint):
        return f"{self.checkpoints_url()}/{checkpoint.pk}"

    def patch_checkpoint(self, checkpoint, payload):
        return self.client.patch(
            self.checkpoint_url(checkpoint), payload, content_type="application/json"
        )

    def test_the_lead_adds_a_checkpoint(self):
        spec = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        build = Task.objects.create(project=self.project, title="Build", status="done")
        self.login_as(self.owner)
        response = self.post(
            self.checkpoints_url(),
            {
                "title": "Planning",
                "expected_result": "An agreed plan",
                "responsible_id": self.admin.pk,
                "due_date": DUE.isoformat(),
                "task_ids": [spec.pk, build.pk],
            },
        )
        checkpoint = Checkpoint.objects.get(title="Planning")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            response.json(),
            {
                "id": checkpoint.pk,
                "project_id": self.project.pk,
                "title": "Planning",
                "expected_result": "An agreed plan",
                "responsible": user_json(self.admin),
                "due_date": DUE.isoformat(),
                # It starts unfinished, whoever makes it and whatever its deadline.
                "status": "unfinished",
                "tasks": [
                    {"id": spec.pk, "title": "Spec", "status": "todo"},
                    {"id": build.pk, "title": "Build", "status": "done"},
                ],
                "done_tasks": 1,
                "progress": 50,
                # Its deadline lies ahead, so nothing is past due.
                "is_past_due": False,
            },
        )

    def test_a_new_checkpoint_needs_only_a_name(self):
        self.login_as(self.owner)
        response = self.post(self.checkpoints_url(), {"title": "Planning"})
        data = response.json()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            (
                data["expected_result"],
                data["responsible"],
                data["due_date"],
                data["status"],
                data["tasks"],
                data["done_tasks"],
                data["progress"],
                data["is_past_due"],
            ),
            # Without a deadline nothing can be past due.
            ("", None, None, "unfinished", [], 0, 0, False),
        )

    def test_a_passed_deadline_does_not_make_a_checkpoint_overdue(self):
        # The deadline went by a week ago, and the lead has said nothing yet.
        checkpoint = Checkpoint.objects.create(
            project=self.project,
            title="Planning",
            due_date=date.today() - timedelta(days=7),
        )
        self.login_as(self.owner)
        row = self.client.get(self.checkpoints_url()).json()[0]
        # That the deadline has passed is a fact said next to the status, not a status.
        self.assertEqual((row["status"], row["is_past_due"]), ("unfinished", True))
        # Overdue is the lead's own word, and so is finished.
        self.assertEqual(
            self.patch_checkpoint(checkpoint, {"status": "overdue"}).json()["status"],
            "overdue",
        )
        self.assertEqual(
            self.patch_checkpoint(checkpoint, {"status": "finished"}).json()["status"],
            "finished",
        )

    def test_rejects_a_checkpoint_deadline_in_the_past(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.login_as(self.owner)
        response = self.post(
            self.checkpoints_url(), {"title": "Planning", "due_date": yesterday}
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "due_date"]
        )
        self.assertFalse(Checkpoint.objects.exists())
        # A deadline that has passed may stay, but cannot be chosen anew.
        checkpoint = Checkpoint.objects.create(
            project=self.project, title="Planning", due_date=DUE
        )
        Checkpoint.objects.filter(pk=checkpoint.pk).update(
            due_date=date.today() - timedelta(days=1)
        )
        self.assertEqual(
            self.patch_checkpoint(checkpoint, {"title": "Design"}).status_code, 200
        )
        self.assertEqual(
            self.patch_checkpoint(checkpoint, {"due_date": yesterday}).status_code, 200
        )
        response = self.patch_checkpoint(
            checkpoint,
            {"due_date": (date.today() - timedelta(days=2)).isoformat()},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["detail"][0]["loc"], ["body", "payload", "due_date"]
        )
        # It may still be taken away altogether.
        self.assertEqual(
            self.patch_checkpoint(checkpoint, {"due_date": None}).status_code, 200
        )

    def test_only_the_lead_adds_checkpoints(self):
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.post(self.checkpoints_url(), {"title": "Planning"})
                self.assertEqual(response.status_code, expected)
        anonymous = Client().post(
            self.checkpoints_url(), {"title": "Planning"}, content_type="application/json"
        )
        self.assertEqual(anonymous.status_code, 401)
        self.assertFalse(Checkpoint.objects.exists())

    def test_rejects_a_responsible_person_outside_the_project(self):
        self.login_as(self.owner)
        response = self.post(
            self.checkpoints_url(),
            {"title": "Planning", "responsible_id": self.outsider.pk},
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json(),
            {
                "detail": [
                    {
                        "type": "value_error",
                        "loc": ["body", "payload", "responsible_id"],
                        "msg": "The responsible person must be a member of the project.",
                    }
                ]
            },
        )
        self.assertFalse(Checkpoint.objects.exists())

    def test_rejects_tasks_of_another_project(self):
        here = Task.objects.create(project=self.project, title="Spec")
        elsewhere = Task.objects.create(project=self.other, title="Build")
        self.login_as(self.owner)
        for task_ids in ([here.pk, elsewhere.pk], [elsewhere.pk]):
            with self.subTest(task_ids=task_ids):
                response = self.post(
                    self.checkpoints_url(), {"title": "Planning", "task_ids": task_ids}
                )
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", "task_ids"]
                )
        self.assertFalse(Checkpoint.objects.exists())

    def test_rejects_an_invalid_checkpoint(self):
        self.login_as(self.owner)
        for payload in (
            {"title": ""},
            {"title": "   "},
            {"title": "x" * 201},
            {"title": "Planning", "status": "later"},
            {"title": "Planning", "due_date": "not-a-date"},
        ):
            with self.subTest(payload=payload):
                response = self.post(self.checkpoints_url(), payload)
                self.assertEqual(response.status_code, 422)
        self.assertFalse(Checkpoint.objects.exists())

    def test_checkpoints_are_listed_by_deadline(self):
        today = date.today()
        week = timedelta(days=7)
        late = Checkpoint.objects.create(
            project=self.project, title="Delivery", due_date=today + 3 * week
        )
        design = Checkpoint.objects.create(
            project=self.project, title="Design", due_date=today + week
        )
        # The same day as another checkpoint: the name decides between them.
        approval = Checkpoint.objects.create(
            project=self.project, title="Approval", due_date=today + week
        )
        undated = Checkpoint.objects.create(project=self.project, title="Follow-up")
        Checkpoint.objects.create(project=self.other, title="Elsewhere")
        self.login_as(self.viewer)
        response = self.client.get(self.checkpoints_url())
        self.assertEqual(response.status_code, 200)
        # The earliest deadline comes first; a checkpoint without one goes last.
        self.assertEqual(
            [(row["title"], row["due_date"]) for row in response.json()],
            [
                ("Approval", approval.due_date.isoformat()),
                ("Design", design.due_date.isoformat()),
                ("Delivery", late.due_date.isoformat()),
                ("Follow-up", None),
            ],
        )

    def test_who_sees_the_checkpoints(self):
        self.member.email = "carol@example.com"
        self.member.save()
        Checkpoint.objects.create(
            project=self.project, title="Planning", responsible=self.member
        )
        self.login_as(self.viewer)
        rows = self.client.get(self.checkpoints_url()).json()
        self.assertEqual(rows[0]["responsible"], user_json(self.member))
        # A lead who is not in the project does not get the emails.
        self.login_as(self.outsider)
        rows = self.client.get(self.checkpoints_url()).json()
        self.assertEqual(rows[0]["responsible"]["email"], "")
        self.login_as(self.stranger)
        self.assertEqual(self.client.get(self.checkpoints_url()).status_code, 404)
        self.assertEqual(Client().get(self.checkpoints_url()).status_code, 401)

    def test_the_lead_edits_a_checkpoint(self):
        spec = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        build = Task.objects.create(project=self.project, title="Build", status="done")
        checkpoint = Checkpoint.objects.create(
            project=self.project, title="Planning", expected_result="A plan", due_date=DUE
        )
        checkpoint.tasks.set([spec])
        self.login_as(self.owner)
        response = self.patch_checkpoint(
            checkpoint,
            {
                "title": "Planning and design",
                "responsible_id": self.admin.pk,
                "status": "finished",
                "task_ids": [spec.pk, build.pk],
            },
        )
        checkpoint.refresh_from_db()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            (checkpoint.title, checkpoint.responsible, checkpoint.status),
            ("Planning and design", self.admin, "finished"),
        )
        # What was left out stays as it was; the tasks are the ones that were sent.
        data = response.json()
        self.assertEqual(
            (data["expected_result"], data["due_date"]), ("A plan", DUE.isoformat())
        )
        self.assertEqual([task["id"] for task in data["tasks"]], [spec.pk, build.pk])
        self.assertEqual((data["done_tasks"], data["progress"]), (1, 50))
        # The responsible person, the date and the tasks may all be emptied.
        response = self.patch_checkpoint(
            checkpoint, {"responsible_id": None, "due_date": None, "task_ids": []}
        )
        data = response.json()
        self.assertEqual(
            (data["responsible"], data["due_date"], data["tasks"], data["progress"]),
            (None, None, [], 0),
        )

    def test_nobody_but_the_lead_edits_a_checkpoint(self):
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.patch_checkpoint(checkpoint, {"title": "No say"})
                self.assertEqual(response.status_code, expected)
        anonymous = Client().patch(
            self.checkpoint_url(checkpoint), {"title": "No say"}, content_type="application/json"
        )
        self.assertEqual(anonymous.status_code, 401)
        checkpoint.refresh_from_db()
        self.assertEqual(checkpoint.title, "Planning")

    def test_an_edited_checkpoint_keeps_the_rules_of_a_new_one(self):
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        elsewhere = Task.objects.create(project=self.other, title="Build")
        self.login_as(self.owner)
        for payload, expected, field in (
            ({"responsible_id": self.outsider.pk}, 422, "responsible_id"),
            ({"task_ids": [elsewhere.pk]}, 422, "task_ids"),
            ({"title": "   "}, 422, "title"),
            ({"status": "later"}, 422, "status"),
            ({"title": None}, 422, "title"),
            ({"expected_result": None}, 422, "expected_result"),
            ({"status": None}, 422, "status"),
            ({}, 400, None),
        ):
            with self.subTest(payload=payload):
                response = self.patch_checkpoint(checkpoint, payload)
                self.assertEqual(response.status_code, expected)
                if field is not None:
                    self.assertEqual(
                        response.json()["detail"][0]["loc"], ["body", "payload", field]
                    )
        checkpoint.refresh_from_db()
        self.assertEqual(
            (checkpoint.title, checkpoint.responsible, checkpoint.status),
            ("Planning", None, "unfinished"),
        )
        self.assertEqual(list(checkpoint.tasks.all()), [])

    def test_the_lead_deletes_a_checkpoint_and_its_tasks_stay(self):
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        Project.objects.filter(pk=self.project.pk).update(updated_at=start)
        spec = Task.objects.create(project=self.project, title="Spec")
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        checkpoint.tasks.set([spec])
        self.login_as(self.owner)
        response = self.client.delete(self.checkpoint_url(checkpoint))
        self.assertEqual(response.status_code, 204)
        self.assertFalse(Checkpoint.objects.filter(pk=checkpoint.pk).exists())
        self.assertTrue(Task.objects.filter(pk=spec.pk).exists())
        # Deleting a checkpoint is something that happened in the project.
        self.project.refresh_from_db()
        self.assertGreater(self.project.updated_at, start)

    def test_nobody_but_the_lead_deletes_a_checkpoint(self):
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        for user, expected in (
            (self.admin, 403),
            (self.member, 403),
            (self.viewer, 403),
            (self.outsider, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                response = self.client.delete(self.checkpoint_url(checkpoint))
                self.assertEqual(response.status_code, expected)
        self.assertEqual(Client().delete(self.checkpoint_url(checkpoint)).status_code, 401)
        self.assertTrue(Checkpoint.objects.filter(pk=checkpoint.pk).exists())

    def test_a_checkpoint_of_another_project_is_not_found_here(self):
        elsewhere = Checkpoint.objects.create(project=self.other, title="Build")
        url = f"{self.checkpoints_url()}/{elsewhere.pk}"
        self.login_as(self.owner)
        self.assertEqual(self.client.delete(url).status_code, 404)
        self.assertEqual(
            self.client.patch(
                url, {"title": "No say"}, content_type="application/json"
            ).status_code,
            404,
        )
        self.assertTrue(Checkpoint.objects.filter(pk=elsewhere.pk).exists())

    def test_making_or_changing_a_checkpoint_is_an_activity(self):
        # A checkpoint made two days after the project.
        # The half second keeps the expected JSON form from losing the milliseconds.
        start = datetime(2026, 1, 1, 12, 0, 0, 500000, tzinfo=timezone.utc)
        day = timedelta(days=1)
        Project.objects.update(updated_at=start)
        Membership.objects.update(created_at=start)
        self.login_as(self.owner)
        self.post(self.checkpoints_url(), {"title": "Planning"})
        checkpoint = Checkpoint.objects.get(title="Planning")
        Checkpoint.objects.filter(pk=checkpoint.pk).update(updated_at=start + 2 * day)
        response = self.client.get(f"/api/projects/{self.project.pk}")
        self.assertEqual(
            response.json()["last_activity_at"], api_timestamp(start + 2 * day)
        )
        # A changed checkpoint counts like a made one.
        Checkpoint.objects.filter(pk=checkpoint.pk).update(updated_at=start + 5 * day)
        response = self.client.get(f"/api/projects/{self.project.pk}")
        self.assertEqual(
            response.json()["last_activity_at"], api_timestamp(start + 5 * day)
        )

    def test_removing_a_member_leaves_their_checkpoint_without_a_responsible_person(
        self,
    ):
        checkpoint = Checkpoint.objects.create(
            project=self.project, title="Planning", responsible=self.member
        )
        self.login_as(self.owner)
        self.client.delete(self.member_url(self.member))
        checkpoint.refresh_from_db()
        self.assertIsNone(checkpoint.responsible)

    def history_url(self, project=None):
        return f"/api/projects/{(project or self.project).pk}/history"

    def history_lines(self, project=None):
        """Who did what, newest first."""
        response = self.client.get(self.history_url(project))
        self.assertEqual(response.status_code, 200)
        return [
            (
                row["actor"]["username"] if row["actor"] else None,
                row["verb"],
                row["target_title"],
            )
            for row in response.json()
        ]

    def changes_of_newest(self, project=None):
        """What the newest entry says changed, by field: the old and the new value."""
        response = self.client.get(self.history_url(project))
        return {
            change["field"]: (change["old"], change["new"])
            for change in response.json()[0]["changes"]
        }

    def test_the_history_of_an_untouched_project_is_empty(self):
        # The fixtures were made without the API, so nothing was written down.
        self.login_as(self.owner)
        self.assertEqual(self.client.get(self.history_url()).json(), [])

    def test_a_project_made_through_the_api_starts_with_its_own_making(self):
        # Only a project lead can make a project.
        self.login_as(self.outsider)
        response = self.post(
            "/api/projects",
            {"name": "Nova", "description": "", "due_date": DUE.isoformat()},
        )
        self.assertEqual(response.status_code, 201, response.content)
        nova = Project.objects.get(name="Nova")
        self.assertEqual(self.history_lines(nova), [("erin", "project_created", "Nova")])

    def test_an_entry_says_who_when_and_what(self):
        self.login_as(self.owner)
        self.post(self.tasks_url(), {"title": "Spec"})
        action = Action.objects.get()
        response = self.client.get(self.history_url())
        self.assertEqual(
            response.json(),
            [
                {
                    "id": action.pk,
                    "project_id": self.project.pk,
                    "actor": user_json(self.owner),
                    "verb": "task_created",
                    "target_title": "Spec",
                    "changes": [],
                    "created_at": api_timestamp(action.created_at),
                }
            ],
        )

    def test_changing_a_project_keeps_what_the_deadline_and_status_were(self):
        self.login_as(self.owner)
        later = DUE + timedelta(days=5)
        response = self.patch_project(
            self.project,
            {"due_date": later.isoformat(), "status": "paused", "name": "Apollo"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.history_lines(), [("alice", "project_edited", "Apollo")])
        # The name was sent as it already was, so it is not among the changes.
        self.assertEqual(
            self.changes_of_newest(),
            {"due_date": (DUE.isoformat(), later.isoformat()), "status": ("active", "paused")},
        )
        # Sending what is already so writes nothing down.
        self.patch_project(self.project, {"status": "paused"})
        self.assertEqual(len(self.history_lines()), 1)

    def test_who_came_and_left_is_written_down(self):
        self.login_as(self.owner)
        response = self.post(self.members_url(), {"user_id": self.stranger.pk})
        self.assertEqual(response.status_code, 201)
        self.patch_member(self.stranger, {"responsibilities": "Front end"})
        self.assertEqual(self.history_lines()[0], ("alice", "member_edited", "grace"))
        self.assertEqual(
            self.changes_of_newest(), {"responsibilities": (None, "Front end")}
        )
        # A participant's status is their own say, and the history says so.
        self.login_as(self.member)
        self.patch_member(self.member, {"status": "inactive"})
        self.assertEqual(self.history_lines()[0], ("carol", "member_edited", "carol"))
        self.assertEqual(self.changes_of_newest(), {"status": ("active", "inactive")})
        self.login_as(self.owner)
        self.client.delete(self.member_url(self.stranger))
        self.assertEqual(
            self.history_lines(),
            [
                ("alice", "member_removed", "grace"),
                ("carol", "member_edited", "carol"),
                ("alice", "member_edited", "grace"),
                ("alice", "member_added", "grace"),
            ],
        )

    def test_making_changing_and_deleting_a_task_is_written_down(self):
        self.login_as(self.owner)
        self.post(self.tasks_url(), {"title": "Write spec"})
        task = Task.objects.get(title="Write spec")
        self.assertEqual(self.history_lines(), [("alice", "task_created", "Write spec")])
        later = DUE + timedelta(days=5)
        self.patch_task(
            task,
            {
                "title": "Spec",
                "description": "First draft",
                "assignee_id": self.member.pk,
                "status": "in_progress",
                "due_date": later.isoformat(),
            },
        )
        self.assertEqual(self.history_lines()[0], ("alice", "task_edited", "Spec"))
        self.assertEqual(
            self.changes_of_newest(),
            {
                "title": ("Write spec", "Spec"),
                "description": (None, "First draft"),
                "assignee": (None, "carol"),
                "status": ("todo", "in_progress"),
                "due_date": (None, later.isoformat()),
            },
        )
        self.client.delete(self.task_url(task))
        # What is gone stays in the history under its last name.
        self.assertEqual(self.history_lines()[0], ("alice", "task_deleted", "Spec"))
        self.assertTrue(Action.objects.filter(verb="task_created").exists())

    def test_a_long_text_is_kept_cut_short(self):
        task = Task.objects.create(project=self.project, title="Spec")
        self.login_as(self.owner)
        self.patch_task(task, {"description": "x" * 500})
        self.assertEqual(self.changes_of_newest()["description"], (None, "x" * 200))

    def test_a_task_that_sends_waits_and_is_decided_about_leaves_a_line(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        # The status and the report go in one request and are two entries.
        self.patch_task(task, {"status": "done", "report": "Written."})
        self.client.post(self.review_url(task))
        # Sending again changes nothing, so nothing more is written.
        self.assertEqual(self.client.post(self.review_url(task)).status_code, 200)
        self.login_as(self.owner)
        self.post(self.decision_url(task), {"decision": "approved"})
        # Worked on again, finished again and sent again, the task comes back.
        self.login_as(self.member)
        self.patch_task(task, {"status": "in_progress"})
        self.patch_task(task, {"status": "done"})
        self.client.post(self.review_url(task))
        self.login_as(self.owner)
        self.post(self.decision_url(task), {"decision": "returned", "comment": "Fix it."})
        self.assertEqual(
            [f"{actor}: {verb}" for actor, verb, _ in self.history_lines()],
            [
                "alice: task_returned",
                "carol: task_sent_for_review",
                "carol: task_edited",
                "carol: task_edited",
                "alice: task_approved",
                "carol: task_sent_for_review",
                "carol: task_reported",
                "carol: task_edited",
            ],
        )
        self.assertEqual(self.changes_of_newest(), {})

    def test_an_emptied_report_is_written_down_too(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        self.patch_task(task, {"report": "Written."})
        self.patch_task(task, {"report": ""})
        self.assertEqual(
            [verb for _, verb, _ in self.history_lines()],
            ["task_report_cleared", "task_reported"],
        )

    def test_a_comment_is_written_down(self):
        task = Task.objects.create(project=self.project, title="Spec")
        self.login_as(self.member)
        self.post(self.comments_url(task), {"text": "A note"})
        self.assertEqual(self.history_lines(), [("carol", "task_commented", "Spec")])

    def test_checkpoints_are_written_down(self):
        spec = Task.objects.create(project=self.project, title="Spec")
        self.login_as(self.owner)
        self.post(
            self.checkpoints_url(),
            {"title": "Planning", "due_date": DUE.isoformat(), "task_ids": [spec.pk]},
        )
        checkpoint = Checkpoint.objects.get(title="Planning")
        self.assertEqual(self.history_lines()[0], ("alice", "checkpoint_created", "Planning"))
        self.patch_checkpoint(
            checkpoint,
            {"title": "Design", "status": "overdue", "due_date": None, "task_ids": []},
        )
        self.assertEqual(self.history_lines()[0], ("alice", "checkpoint_edited", "Design"))
        self.assertEqual(
            self.changes_of_newest(),
            {
                "title": ("Planning", "Design"),
                "due_date": (DUE.isoformat(), None),
                "status": ("unfinished", "overdue"),
                "tasks": ("Spec", None),
            },
        )
        self.client.delete(self.checkpoint_url(checkpoint))
        self.assertEqual(self.history_lines()[0], ("alice", "checkpoint_deleted", "Design"))

    def test_nothing_is_written_when_a_request_changes_nothing_or_is_refused(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        checkpoint = Checkpoint.objects.create(project=self.project, title="Planning")
        self.login_as(self.member)
        self.assertEqual(self.post(self.tasks_url(), {"title": "No"}).status_code, 403)
        self.assertEqual(self.patch_task(task, {"title": "No say"}).status_code, 403)
        self.login_as(self.owner)
        self.assertEqual(self.post(self.tasks_url(), {"title": ""}).status_code, 422)
        # Sending what is already so changes nothing.
        self.assertEqual(self.patch_task(task, {"status": "todo"}).status_code, 200)
        self.assertEqual(
            self.patch_checkpoint(checkpoint, {"title": "Planning"}).status_code, 200
        )
        self.assertEqual(self.history_lines(), [])

    def test_who_sees_the_history(self):
        self.owner.email = "alice@example.com"
        self.owner.save()
        task = Task.objects.create(project=self.project, title="Spec")
        self.login_as(self.owner)
        self.client.delete(self.task_url(task))
        self.login_as(self.viewer)
        rows = self.client.get(self.history_url()).json()
        self.assertEqual(rows[0]["actor"], user_json(self.owner))
        # A lead who is not in the project does not get the emails.
        self.login_as(self.outsider)
        rows = self.client.get(self.history_url()).json()
        self.assertEqual(rows[0]["actor"]["email"], "")
        self.login_as(self.stranger)
        self.assertEqual(self.client.get(self.history_url()).status_code, 404)
        self.assertEqual(Client().get(self.history_url()).status_code, 401)

    def test_an_approved_task_is_not_sent_for_review_again(self):
        task = self.waiting_task(report="Please look.", report_by=self.member)
        self.login_as(self.owner)
        self.post(self.decision_url(task), {"decision": "approved"})
        self.login_as(self.member)
        response = self.client.post(self.review_url(task))
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json(), {"detail": "An approved task is not sent for review again."}
        )
        task.refresh_from_db()
        self.assertIsNone(task.review_requested_at)
        # Worked on again, the approval goes, and the task may be sent once it is finished.
        self.patch_task(task, {"status": "in_progress"})
        self.patch_task(task, {"status": "done"})
        self.assertEqual(self.client.post(self.review_url(task)).status_code, 200)

    def test_a_report_stays_while_the_task_waits_or_is_approved(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member, status="done"
        )
        self.login_as(self.member)
        self.patch_task(task, {"report": "Written."})
        self.client.post(self.review_url(task))
        response = self.patch_task(task, {"report": "Something else entirely."})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json(),
            {
                "detail": "The report cannot be changed while the task waits for review or is approved."
            },
        )
        self.login_as(self.owner)
        self.post(self.decision_url(task), {"decision": "approved"})
        self.login_as(self.member)
        self.assertEqual(
            self.patch_task(task, {"report": "Something else."}).status_code, 409
        )
        # Sending the report as it already is changes nothing, and is not refused.
        self.assertEqual(self.patch_task(task, {"report": "Written."}).status_code, 200)
        task.refresh_from_db()
        self.assertEqual(task.report, "Written.")
        # Taken back into work, the report is the assignee's again.
        response = self.patch_task(task, {"status": "in_progress", "report": "Changed."})
        self.assertEqual(response.status_code, 200)

    def test_a_report_is_credited_to_who_wrote_it(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.login_as(self.member)
        response = self.patch_task(task, {"report": "Carol wrote this."})
        self.assertEqual(response.json()["report_by"], user_json(self.member))
        # The lead hands the task to somebody else: the report stays Carol's.
        self.login_as_the_lead()
        response = self.patch_task(task, {"assignee_id": self.admin.pk})
        self.assertEqual(response.json()["report_by"], user_json(self.member))
        reports = self.client.get(self.reports_url()).json()
        people = {row["user"]["username"]: row for row in reports["participants"]}
        self.assertEqual(
            (
                people["carol"]["reported_tasks"],
                people["carol"]["latest_report"]["report"],
            ),
            (1, "Carol wrote this."),
        )
        self.assertEqual(
            (people["bob"]["reported_tasks"], people["bob"]["latest_report"]), (0, None)
        )
        # The new assignee writes their own report, and it becomes theirs.
        self.login_as(self.admin)
        self.patch_task(task, {"report": "Bob wrote this."})
        self.login_as_the_lead()
        people = {
            row["user"]["username"]: row
            for row in self.client.get(self.reports_url()).json()["participants"]
        }
        self.assertEqual(
            (people["carol"]["reported_tasks"], people["carol"]["latest_report"]),
            (0, None),
        )
        self.assertEqual(
            people["bob"]["latest_report"]["report"], "Bob wrote this."
        )
        # An emptied report has no author.
        self.login_as(self.admin)
        response = self.patch_task(task, {"report": ""})
        self.assertIsNone(response.json()["report_by"])

    def test_a_comment_of_a_deleted_account_says_what_it_said(self):
        task = Task.objects.create(project=self.project, title="Spec")
        self.login_as(self.member)
        self.post(self.comments_url(task), {"text": "A note"})
        self.member.delete()
        self.login_as(self.owner)
        comments = self.client.get(self.comments_url(task)).json()
        self.assertEqual(
            [(comment["author"], comment["text"]) for comment in comments],
            [(None, "A note")],
        )

    # --- A task says whether its deadline is near or has passed, for reminders.

    def task_due_in(self, days, status=Task.Status.TODO, title="Spec"):
        """Carol's task, due in so many days from today; a negative number is a
        deadline that has passed."""
        return Task.objects.create(
            project=self.project,
            title=title,
            assignee=self.member,
            status=status,
            due_date=date.today() + timedelta(days=days),
        )

    def deadline_saying(self, task):
        """What the list of tasks says of a task's deadline: near, passed."""
        self.login_as(self.member)
        rows = self.client.get(self.tasks_url()).json()
        row = next(row for row in rows if row["id"] == task.pk)
        return (row["is_due_soon"], row["is_overdue"])

    def test_a_task_says_when_its_deadline_is_three_days_off_or_less(self):
        for days in (4, 3, 1, 0):
            with self.subTest(days=days):
                task = self.task_due_in(days)
                self.assertEqual(self.deadline_saying(task), (days <= 3, False))

    def test_a_task_without_a_deadline_is_never_reminded_of(self):
        task = Task.objects.create(
            project=self.project, title="Spec", assignee=self.member
        )
        self.assertEqual(self.deadline_saying(task), (False, False))

    def test_an_unfinished_task_whose_deadline_has_passed_is_overdue(self):
        for status in ("todo", "in_progress"):
            with self.subTest(status=status):
                task = self.task_due_in(-1, status=status)
                self.assertEqual(self.deadline_saying(task), (False, True))

    def test_a_finished_task_is_not_reminded_of(self):
        # Yesterday's work finished, or tomorrow's finished early: neither waits.
        for days in (-1, 1):
            with self.subTest(days=days):
                task = self.task_due_in(days, status="done")
                self.assertEqual(self.deadline_saying(task), (False, False))

    def test_a_task_sent_back_for_correction_is_reminded_of_again(self):
        task = self.waiting_task(due_date=date.today() - timedelta(days=1))
        # While it waits for the lead, it is finished.
        self.assertEqual(self.deadline_saying(task), (False, False))
        self.login_as_the_lead()
        response = self.post(
            self.decision_url(task),
            {"decision": "returned", "comment": "Do it over."},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.deadline_saying(task), (False, True))

    def test_how_many_days_before_a_deadline_count_as_near_is_a_setting(self):
        task = self.task_due_in(2)
        with override_settings(TASK_DUE_SOON_DAYS=1):
            self.assertEqual(self.deadline_saying(task), (False, False))
        with override_settings(TASK_DUE_SOON_DAYS=7):
            self.assertEqual(self.deadline_saying(task), (True, False))

    def test_making_or_changing_a_task_answers_with_the_same_saying(self):
        self.login_as(self.owner)
        response = self.post(
            self.tasks_url(),
            {
                "title": "Spec",
                "assignee_id": self.member.pk,
                "due_date": (date.today() + timedelta(days=2)).isoformat(),
            },
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            (response.json()["is_due_soon"], response.json()["is_overdue"]),
            (True, False),
        )
        response = self.patch_task(Task.objects.get(title="Spec"), {"status": "done"})
        self.assertEqual(
            (response.json()["is_due_soon"], response.json()["is_overdue"]),
            (False, False),
        )

    # --- The signed-in user's waiting tasks, in every project, for the top bar.

    def waiting_url(self):
        return "/api/tasks"

    def test_my_waiting_tasks_of_every_project_come_earliest_deadline_first(self):
        second = Project.objects.create(
            name="Borealis", created_by=self.owner, due_date=DUE
        )
        second.memberships.create(user=self.member)
        self.task_due_in(0, title="Today")
        self.task_due_in(-3, title="Three days late")
        self.task_due_in(-40, title="Forty days late")
        self.task_due_in(2, title="Soon")
        tomorrow = date.today() + timedelta(days=1)
        Task.objects.create(
            project=second, title="Elsewhere", assignee=self.member, due_date=tomorrow
        )
        self.login_as(self.member)
        response = self.client.get(self.waiting_url())
        self.assertEqual(response.status_code, 200)
        rows = response.json()
        # A deadline that has passed lies before one that lies ahead.
        self.assertEqual(
            [row["title"] for row in rows],
            ["Forty days late", "Three days late", "Today", "Elsewhere", "Soon"],
        )
        self.assertEqual(
            [
                (row["project_name"], row["days_overdue"], row["is_overdue"])
                for row in rows
            ],
            [
                ("Apollo", 40, True),
                ("Apollo", 3, True),
                ("Apollo", 0, False),
                ("Borealis", 0, False),
                ("Apollo", 0, False),
            ],
        )
        # The whole task comes with each row, as from the list of tasks.
        self.assertEqual(rows[0]["assignee"]["username"], "carol")
        self.assertEqual(
            (rows[3]["project_id"], rows[3]["due_date"]), (second.pk, tomorrow.isoformat())
        )

    def test_only_what_waits_is_listed(self):
        # Hers, but finished, without a deadline, or far off.
        self.task_due_in(-1, status="done")
        Task.objects.create(project=self.project, title="No date", assignee=self.member)
        self.task_due_in(4, title="Far off")
        # Somebody else's, in her own project, though it waits.
        Task.objects.create(
            project=self.project,
            title="Dave's",
            assignee=self.viewer,
            due_date=date.today() - timedelta(days=1),
        )
        self.login_as(self.member)
        self.assertEqual(self.client.get(self.waiting_url()).json(), [])

    def test_what_counts_as_near_is_the_same_setting(self):
        self.task_due_in(2)
        self.login_as(self.member)
        with override_settings(TASK_DUE_SOON_DAYS=1):
            self.assertEqual(self.client.get(self.waiting_url()).json(), [])
        with override_settings(TASK_DUE_SOON_DAYS=5):
            rows = self.client.get(self.waiting_url()).json()
            self.assertEqual([(row["title"], row["is_due_soon"]) for row in rows], [("Spec", True)])

    def test_a_lead_is_told_only_of_their_own_waiting_tasks(self):
        self.task_due_in(-1)
        # The lead's own task waits as well.
        Task.objects.create(
            project=self.project,
            title="Lead's",
            assignee=self.owner,
            due_date=date.today() - timedelta(days=2),
        )
        self.login_as_the_lead()
        rows = self.client.get(self.waiting_url()).json()
        self.assertEqual(
            [(row["title"], row["days_overdue"]) for row in rows], [("Lead's", 2)]
        )

    def test_who_leaves_a_project_is_not_reminded_of_its_tasks(self):
        self.task_due_in(-1)
        self.login_as_the_lead()
        response = self.client.delete(
            f"{self.members_url()}/{self.membership_id(self.member)}"
        )
        self.assertEqual(response.status_code, 204)
        self.login_as(self.member)
        self.assertEqual(self.client.get(self.waiting_url()).json(), [])

    def test_a_visitor_is_refused(self):
        self.assertEqual(Client().get(self.waiting_url()).status_code, 401)


class DocumentApiTests(TestCase):
    PDF = b"%PDF-1.4 a small test file"

    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(
            "alice", password=PASSWORD, is_project_lead=True
        )
        cls.member = User.objects.create_user("bob", password=PASSWORD)
        cls.other_member = User.objects.create_user("carol", password=PASSWORD)
        cls.viewer = User.objects.create_user("dave", password=PASSWORD)
        # A project lead who is not in the project, and somebody outside it.
        cls.outsider_lead = User.objects.create_user(
            "erin", password=PASSWORD, is_project_lead=True
        )
        cls.stranger = User.objects.create_user("frank", password=PASSWORD)
        cls.project = Project.objects.create(
            name="Apollo", created_by=cls.owner, due_date=DUE
        )
        cls.project.memberships.create(user=cls.member)
        cls.project.memberships.create(user=cls.other_member)
        cls.project.memberships.create(user=cls.viewer, role=Membership.Role.VIEWER)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Uploaded files go to a folder of this test's own, not to the project's.
        cls.media = tempfile.mkdtemp()
        cls.media_override = override_settings(MEDIA_ROOT=cls.media)
        cls.media_override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.media_override.disable()
        shutil.rmtree(cls.media, ignore_errors=True)
        super().tearDownClass()

    def setUp(self):
        # Every test starts with an empty folder, whatever the one before kept.
        shutil.rmtree(settings.MEDIA_ROOT)
        Path(settings.MEDIA_ROOT).mkdir()

    def login_as(self, user):
        self.client.login(username=user.username, password=PASSWORD)

    def documents_url(self):
        return f"/api/projects/{self.project.pk}/documents"

    def upload(
        self, content=PDF, filename="spec.pdf", name=None, by=None
    ):
        """A file sent by a member, or by whoever is named."""
        self.login_as(by or self.member)
        data = {"file": SimpleUploadedFile(filename, content, content_type="application/pdf")}
        if name is not None:
            data["name"] = name
        return self.client.post(self.documents_url(), data)

    def files_kept(self):
        """The files in the media folder, by name."""
        return sorted(
            path.name
            for path in Path(settings.MEDIA_ROOT).rglob("*")
            if path.is_file()
        )

    def download(self, document, by=None):
        self.login_as(by or self.viewer)
        return self.client.get(f"{self.documents_url()}/{document.pk}/download")

    def test_whoever_works_in_the_project_adds_a_document(self):
        before = self.files_kept()
        response = self.upload(name="Specification")
        document = Document.objects.get()
        self.assertEqual(response.status_code, 201)
        created = response.json().pop("created_at")
        self.assertEqual(created, api_timestamp(document.created_at))
        self.assertEqual(
            response.json(),
            {
                "id": document.pk,
                "project_id": self.project.pk,
                # A name without an ending gets the file's own.
                "name": "Specification.pdf",
                "size": len(self.PDF),
                "uploaded_by": user_json(self.member),
                # A document begins as its first version.
                "version": 1,
            },
        )
        # The file itself lies under the project, under a name of its own.
        folder = Path(settings.MEDIA_ROOT) / "documents" / str(self.project.pk)
        self.assertEqual(Path(document.file.path).parent, folder)
        self.assertNotEqual(Path(document.file.path).name, "spec.pdf")
        with open(document.file.path, "rb") as kept:
            self.assertEqual(kept.read(), self.PDF)
        self.assertEqual(len(self.files_kept()), len(before) + 1)

    def test_without_a_name_the_file_s_own_is_kept(self):
        response = self.upload()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["name"], "spec.pdf")

    def test_a_name_is_only_a_name(self):
        # No path can come with it, and a name of nothing is no name.
        for given, expected in (
            ("../../evil", "evil.pdf"),
            ("C:\\tmp\\plan", "plan.pdf"),
            ("   ", "spec.pdf"),
            ("План", "План.pdf"),
            ("x" * 250, "x" * 196 + ".pdf"),
        ):
            with self.subTest(given=given[:20]):
                response = self.upload(name=given)
                self.assertEqual(response.status_code, 201)
                self.assertEqual(response.json()["name"], expected)

    def test_a_file_that_is_too_big_is_not_kept(self):
        before = self.files_kept()
        with override_settings(DOCUMENT_MAX_BYTES=8):
            response = self.upload()
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "payload", "file"])
        self.assertFalse(Document.objects.exists())
        self.assertEqual(self.files_kept(), before)

    def test_a_file_that_can_run_or_carry_scripts_is_not_taken(self):
        before = self.files_kept()
        for filename, name in (
            ("setup.exe", None),
            ("notes.html", "Clean"),
            ("setup.exe", "innocent.pdf"),
            ("tool.pdf", "run.exe"),
        ):
            with self.subTest(filename=filename, name=name):
                response = self.upload(filename=filename, name=name)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", "file"]
                )
        self.assertFalse(Document.objects.exists())
        self.assertEqual(self.files_kept(), before)

    def test_a_request_without_a_file_is_refused(self):
        self.login_as(self.member)
        response = self.client.post(self.documents_url(), {"name": "Nothing"})
        self.assertEqual(response.status_code, 422)
        self.assertFalse(Document.objects.exists())
        self.assertEqual(self.files_kept(), [])

    def test_only_whoever_works_in_the_project_adds_documents(self):
        for user, expected in (
            (self.viewer, 403),
            (self.outsider_lead, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.assertEqual(self.upload(by=user).status_code, expected)
        anonymous = Client().post(
            self.documents_url(), {"file": SimpleUploadedFile("a.pdf", self.PDF)}
        )
        self.assertEqual(anonymous.status_code, 401)
        self.assertFalse(Document.objects.exists())
        for user in (self.owner, self.member, self.other_member):
            with self.subTest(user=user.username):
                self.assertEqual(self.upload(by=user).status_code, 201)
        self.assertEqual(Document.objects.count(), 3)

    def test_everybody_who_sees_the_project_reads_the_documents_newest_first(self):
        self.upload(name="First")
        second = self.upload(name="Second").json()
        self.login_as(self.viewer)
        response = self.client.get(self.documents_url())
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["name"] for row in response.json()], ["Second.pdf", "First.pdf"])
        self.assertEqual(response.json()[0]["uploaded_by"], user_json(self.member))
        # A lead who is only looking in reads the same, without the emails.
        self.login_as(self.outsider_lead)
        rows = self.client.get(self.documents_url()).json()
        self.assertEqual([row["name"] for row in rows], ["Second.pdf", "First.pdf"])
        self.assertEqual([row["uploaded_by"]["email"] for row in rows], ["", ""])
        self.assertEqual((rows[0]["id"], rows[0]["size"]), (second["id"], len(self.PDF)))
        self.login_as(self.stranger)
        self.assertEqual(self.client.get(self.documents_url()).status_code, 404)
        self.assertEqual(Client().get(self.documents_url()).status_code, 401)

    def test_a_document_is_downloaded_as_itself_under_its_name(self):
        self.upload(content=b"%PDF-1.4 hello", name="План")
        document = Document.objects.get()
        response = self.download(document)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"%PDF-1.4 hello")
        # The server closes a sent file once it is sent; here it is done by hand.
        response.close()
        self.assertEqual(response["Content-Type"], "application/octet-stream")
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("filename*=utf-8''%D0%9F%D0%BB%D0%B0%D0%BD.pdf", response["Content-Disposition"])
        self.assertEqual(self.download(document, by=self.stranger).status_code, 404)
        # A document that is not there is not found.
        self.login_as(self.viewer)
        self.assertEqual(
            self.client.get(f"{self.documents_url()}/999999/download").status_code, 404
        )
        anonymous = Client().get(f"{self.documents_url()}/{document.pk}/download")
        self.assertEqual(anonymous.status_code, 401)

    def test_whoever_uploaded_a_document_or_leads_the_project_takes_it_away(self):
        self.upload(name="Mine")
        document = Document.objects.get()
        url = f"{self.documents_url()}/{document.pk}"
        for user, expected in (
            (self.other_member, 403),
            (self.viewer, 403),
            (self.outsider_lead, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.login_as(user)
                self.assertEqual(self.client.delete(url).status_code, expected)
        kept = document.file.path
        self.login_as(self.member)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.assertFalse(Document.objects.exists())
        self.assertFalse(Path(kept).exists())
        # The lead may take away what somebody else uploaded.
        self.upload(name="Theirs", by=self.other_member)
        document = Document.objects.get()
        self.login_as(self.owner)
        self.assertEqual(self.client.delete(f"{self.documents_url()}/{document.pk}").status_code, 204)
        self.assertEqual(self.files_kept(), [])

    def test_uploading_and_deleting_a_document_are_written_down(self):
        self.upload(name="Plan")
        document = Document.objects.get()
        self.login_as(self.owner)
        self.client.delete(f"{self.documents_url()}/{document.pk}")
        history = self.client.get(f"/api/projects/{self.project.pk}/history").json()
        self.assertEqual(
            [(row["verb"], row["target_title"], row["actor"]["username"]) for row in history],
            [("document_deleted", "Plan.pdf", "alice"), ("document_uploaded", "Plan.pdf", "bob")],
        )

    def test_an_upload_is_an_activity_of_the_project(self):
        self.upload(name="Plan")
        document = Document.objects.get()
        self.login_as(self.owner)
        project = self.client.get(f"/api/projects/{self.project.pk}").json()
        self.assertGreaterEqual(project["last_activity_at"], api_timestamp(document.created_at))

    def test_deleting_the_uploader_leaves_the_document_without_them(self):
        self.upload(name="Plan")
        User.objects.filter(pk=self.member.pk).delete()
        self.login_as(self.owner)
        rows = self.client.get(self.documents_url()).json()
        self.assertEqual([(row["name"], row["uploaded_by"]) for row in rows], [("Plan.pdf", None)])

    def versions_url(self, document):
        return f"{self.documents_url()}/{document.pk}/versions"

    def add_version(
        self,
        document,
        content=b"%PDF-1.4 second",
        filename="spec.pdf",
        note="Added the budget",
        by=None,
    ):
        """A newer version of a document sent by a member, or by whoever is named."""
        self.login_as(by or self.member)
        data = {"file": SimpleUploadedFile(filename, content, content_type="application/pdf")}
        if note is not None:
            data["note"] = note
        return self.client.post(self.versions_url(document), data)

    def uploaded(self, name="Plan", content=PDF):
        """A document uploaded by a member, as its row."""
        return Document.objects.get(pk=self.upload(name=name, content=content).json()["id"])

    def test_a_new_version_takes_the_place_of_the_old_one_and_keeps_it(self):
        first_bytes, second_bytes = b"%PDF-1.4 first", b"%PDF-1.4 second"
        old = self.uploaded(content=first_bytes)
        response = self.add_version(old, content=second_bytes)
        self.assertEqual(response.status_code, 201)
        old, new = Document.objects.order_by("pk")
        self.assertEqual(response.json().pop("created_at"), api_timestamp(new.created_at))
        self.assertEqual(
            response.json(),
            {
                "id": new.pk,
                "project_id": self.project.pk,
                # The document keeps its name; only the file is another.
                "name": "Plan.pdf",
                "size": len(second_bytes),
                "uploaded_by": user_json(self.member),
                "version": 2,
            },
        )
        self.assertEqual(
            (new.version, new.note, new.is_newest), (2, "Added the budget", True)
        )
        self.assertFalse(old.is_newest)
        # The versions belong to one line of versions.
        self.assertEqual(new.line, old.line)
        # Both files are kept, each under the project folder.
        self.assertTrue(Path(old.file.path).exists())
        self.assertTrue(Path(new.file.path).exists())
        # The list shows the document once, as its newest version.
        self.login_as(self.viewer)
        rows = self.client.get(self.documents_url()).json()
        self.assertEqual(
            [(row["id"], row["name"], row["version"], row["size"]) for row in rows],
            [(new.pk, "Plan.pdf", 2, len(second_bytes))],
        )

    def test_the_versions_of_a_document_read_from_the_newest(self):
        one_bytes, two_bytes, three_bytes = b"%PDF one", b"%PDF two", b"%PDF three"
        one = self.uploaded(content=one_bytes)
        two = Document.objects.get(
            pk=self.add_version(one, content=two_bytes, note="Two", by=self.other_member).json()["id"]
        )
        three = Document.objects.get(
            pk=self.add_version(two, content=three_bytes, note="Three").json()["id"]
        )
        self.login_as(self.viewer)
        # Whichever version is named, the answer is the versions of the document.
        for named in (one, three):
            with self.subTest(version=named.version):
                response = self.client.get(self.versions_url(named))
                self.assertEqual(response.status_code, 200)
                rows = response.json()
                self.assertEqual(
                    [(row["id"], row["version"], row["note"], row["size"]) for row in rows],
                    [
                        (three.pk, 3, "Three", len(three_bytes)),
                        (two.pk, 2, "Two", len(two_bytes)),
                        (one.pk, 1, "", len(one_bytes)),
                    ],
                )
                self.assertEqual(
                    [row["created_at"] for row in rows],
                    [api_timestamp(row.created_at) for row in (three, two, one)],
                )
                self.assertEqual(
                    [row["uploaded_by"] for row in rows],
                    [
                        user_json(self.member),
                        user_json(self.other_member),
                        user_json(self.member),
                    ],
                )
        # A lead who is only looking in reads the versions without the emails.
        self.login_as(self.outsider_lead)
        rows = self.client.get(self.versions_url(one)).json()
        self.assertEqual([row["version"] for row in rows], [3, 2, 1])
        self.assertEqual([row["uploaded_by"]["email"] for row in rows], ["", "", ""])
        self.login_as(self.stranger)
        self.assertEqual(self.client.get(self.versions_url(one)).status_code, 404)
        self.assertEqual(Client().get(self.versions_url(one)).status_code, 401)
        self.login_as(self.viewer)
        self.assertEqual(
            self.client.get(f"{self.documents_url()}/999999/versions").status_code, 404
        )

    def test_every_version_is_downloaded_as_itself(self):
        first_bytes, second_bytes = b"%PDF-1.4 first", b"%PDF-1.4 second"
        one = self.uploaded(content=first_bytes)
        two = Document.objects.get(
            pk=self.add_version(one, content=second_bytes).json()["id"]
        )
        for version, content in ((two, second_bytes), (one, first_bytes)):
            with self.subTest(version=version.version):
                response = self.download(version)
                self.assertEqual(b"".join(response.streaming_content), content)
                response.close()
                self.assertIn("Plan.pdf", response["Content-Disposition"])

    def test_a_new_version_says_what_changed(self):
        document = self.uploaded()
        before = self.files_kept()
        for note in (None, "", "   ", "x" * 501):
            with self.subTest(note=note):
                response = self.add_version(document, note=note)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"], ["body", "payload", "note"]
                )
        self.assertEqual(Document.objects.count(), 1)
        self.assertEqual(self.files_kept(), before)
        # A note as long as allowed is taken, without what surrounds it.
        response = self.add_version(document, note="  " + "x" * 500 + "  ")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Document.objects.get(pk=response.json()["id"]).note, "x" * 500)

    def test_a_new_version_is_of_the_document_s_kind(self):
        document = self.uploaded()
        before = self.files_kept()
        response = self.add_version(document, filename="plan.docx")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "payload", "file"])
        with override_settings(DOCUMENT_MAX_BYTES=8):
            response = self.add_version(document)
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"][0]["loc"], ["body", "payload", "file"])
        self.assertEqual(Document.objects.count(), 1)
        self.assertEqual(self.files_kept(), before)
        # The kind is read without regard to capital letters.
        response = self.add_version(document, filename="PLAN.PDF")
        self.assertEqual(response.status_code, 201)

    def test_only_whoever_works_in_the_project_adds_versions(self):
        document = self.uploaded()
        for user, expected in (
            (self.viewer, 403),
            (self.outsider_lead, 403),
            (self.stranger, 404),
        ):
            with self.subTest(user=user.username):
                self.assertEqual(self.add_version(document, by=user).status_code, expected)
        anonymous = Client().post(
            self.versions_url(document),
            {"file": SimpleUploadedFile("spec.pdf", self.PDF), "note": "More"},
        )
        self.assertEqual(anonymous.status_code, 401)
        self.assertEqual(Document.objects.count(), 1)
        for user in (self.owner, self.other_member, self.member):
            with self.subTest(user=user.username):
                response = self.add_version(document, by=user)
                self.assertEqual(response.status_code, 201)
                document = Document.objects.get(pk=response.json()["id"])
        self.login_as(self.viewer)
        versions = self.client.get(self.versions_url(document)).json()
        self.assertEqual([row["version"] for row in versions], [4, 3, 2, 1])

    def test_only_the_newest_version_gets_a_new_one(self):
        one = self.uploaded()
        two = self.add_version(one).json()
        # A version that has been replaced gets no second newer version.
        response = self.add_version(one, content=b"%PDF-1.4 third")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Document.objects.count(), 2)
        response = self.add_version(Document.objects.get(pk=two["id"]), content=b"%PDF-1.4 third")
        self.assertEqual(response.status_code, 201)

    def test_two_newer_versions_at_once_leave_one(self):
        one = self.uploaded()
        kept_before = self.files_kept()
        rival_bytes = b"%PDF-1.4 rival"
        rival_of = {}

        def refused_kind_with_a_rival(name):
            # Right before the request makes room for its version, another one
            # turns up, as from a second request at the same moment.
            if not rival_of:
                rival_of["coming"] = True
                Document.objects.filter(pk=one.pk).update(is_newest=False)
                rival_of["version"] = Document.objects.create(
                    project=self.project,
                    name=one.name,
                    file=SimpleUploadedFile("rival.pdf", rival_bytes),
                    size=len(rival_bytes),
                    uploaded_by=self.other_member,
                    line=one.line,
                    version=2,
                    note="Rival",
                )
            return False

        with mock.patch("core.api.refused_kind", refused_kind_with_a_rival):
            response = self.add_version(one, content=b"%PDF-1.4 too late")
        self.assertEqual(response.status_code, 409)
        # Only the rival is there as the second version; the file that lost is not kept.
        self.assertEqual(Document.objects.count(), 2)
        one.refresh_from_db()
        self.assertFalse(one.is_newest)
        self.assertTrue(rival_of["version"].is_newest)
        self.assertEqual(
            self.files_kept(), sorted([*kept_before, Path(rival_of["version"].file.path).name])
        )

    def test_deleting_a_document_takes_all_its_versions_and_their_files(self):
        one = self.uploaded()
        two = Document.objects.get(pk=self.add_version(one, note="Two").json()["id"])
        three = Document.objects.get(
            pk=self.add_version(two, note="Three", by=self.other_member).json()["id"]
        )
        paths = [version.file.path for version in (one, two, three)]
        # An older version does not go on its own: that would cut the document in two.
        self.login_as(self.owner)
        response = self.client.delete(f"{self.documents_url()}/{two.pk}")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Document.objects.count(), 3)
        # Whoever uploaded the newest version takes the document with every version.
        self.login_as(self.other_member)
        self.assertEqual(self.client.delete(f"{self.documents_url()}/{three.pk}").status_code, 204)
        self.assertFalse(Document.objects.exists())
        self.assertEqual([Path(path).exists() for path in paths], [False, False, False])
        history = self.client.get(f"/api/projects/{self.project.pk}/history").json()
        self.assertEqual(
            [row["verb"] for row in history],
            ["document_deleted", "document_new_version", "document_new_version", "document_uploaded"],
        )
        self.assertEqual({row["target_title"] for row in history}, {"Plan.pdf"})

    def test_a_new_version_is_written_down_and_is_an_activity(self):
        one = self.uploaded()
        two = Document.objects.get(pk=self.add_version(one).json()["id"])
        self.login_as(self.owner)
        history = self.client.get(f"/api/projects/{self.project.pk}/history").json()
        self.assertEqual(
            [(row["verb"], row["target_title"], row["actor"]["username"]) for row in history],
            [("document_new_version", "Plan.pdf", "bob"), ("document_uploaded", "Plan.pdf", "bob")],
        )
        project = self.client.get(f"/api/projects/{self.project.pk}").json()
        self.assertGreaterEqual(project["last_activity_at"], api_timestamp(two.created_at))
