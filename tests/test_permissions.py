from test_auth import ApiTestCase

from app.extensions import db
from app.models import Task, Team, TeamInvitation, TeamMember


class PermissionTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.admin, self.a = self.account("admin")
        self.member, self.b = self.account("member")
        self.observer, self.c = self.account("observer")
        self.outsider, self.x = self.account("outsider")
        result = self.client.post("/teams", headers=self.a, json={"name": "X"})
        self.assertEqual(result.status_code, 201)
        self.team = result.json["id"]
        for user, headers in ((self.member, self.b), (self.observer, self.c)):
            self.assertEqual(self.client.post(f"/teams/{self.team}/members", headers=self.a,
                                             json={"user_id": user}).status_code, 201)
            self.assertEqual(self.client.post(f"/teams/{self.team}/invitations/accept", headers=headers).status_code, 201)
        self.client.post("/teams", headers=self.x, json={"name": "Y"})
        result = self.client.post(f"/teams/{self.team}/tasks", headers=self.a,
                                  json={"title": "Private", "assignee_id": self.member})
        self.assertEqual(result.status_code, 201)
        self.task = result.json["id"]

    def test_anonymous_cannot_use_protected_routes(self):
        for method, path, body in self.operations():
            with self.subTest(path=path, method=method):
                self.assertEqual(self.client.open(path, method=method, json=body).status_code, 401)
        self.assertIsNotNone(db.session.get(Task, self.task))

    def operations(self):
        return [
            ("POST", "/teams", {"name": "Fake", "admin_id": self.admin}),
            ("GET", f"/teams/{self.team}", None),
            ("GET", f"/teams/{self.team}/tasks", None),
            ("GET", f"/tasks/{self.task}", None),
            ("POST", f"/teams/{self.team}/tasks", {"title": "Fake", "author_id": self.admin}),
            ("POST", f"/teams/{self.team}/members", {"user_id": self.outsider}),
            ("DELETE", f"/teams/{self.team}/members/{self.member}", {"role": "admin", "user_id": self.admin}),
            ("PATCH", f"/tasks/{self.task}/assignee", {"assignee_id": self.observer}),
            ("PATCH", f"/tasks/{self.task}/status", {"status": "done", "user_id": self.member}),
            ("DELETE", f"/tasks/{self.task}", None),
        ]

    def test_foreign_admin_cannot_read_or_modify_other_team(self):
        for method, path, body in self.operations()[1:]:
            with self.subTest(path=path, method=method):
                response = self.client.open(path, method=method, json=body, headers=self.x)
                self.assertEqual(response.status_code, 403)
                self.assertNotIn("Private", response.text)
        self.assertEqual(db.session.get(Task, self.task).status.value, "new")
        self.assertEqual(db.session.get(Task, self.task).assignee_id, self.member)
        self.assertIsNotNone(db.session.get(TeamMember, (self.team, self.member)))
        self.assertEqual(db.session.query(Task).count(), 1)

    def test_member_cannot_spoof_admin_or_assignee(self):
        for method, path, body in self.operations()[4:]:
            with self.subTest(path=path, method=method):
                self.assertEqual(self.client.open(path, method=method, json=body, headers=self.c).status_code, 403)
        task = db.session.get(Task, self.task)
        self.assertEqual(task.status.value, "new")
        self.assertEqual(task.assignee_id, self.member)
        self.assertIsNotNone(db.session.get(TeamMember, (self.team, self.member)))
        self.assertIsNone(db.session.get(TeamInvitation, (self.team, self.outsider)))
        self.assertEqual(db.session.query(Task).count(), 1)

    def test_actor_is_taken_from_session(self):
        response = self.client.post("/teams", headers=self.x,
                                    json={"name": "Z", "admin_id": self.admin, "role": "admin"})
        self.assertEqual(response.json["admin_id"], self.outsider)
        response = self.client.post(f"/teams/{self.team}/tasks", headers=self.a,
                                    json={"title": "Real author", "author_id": self.outsider})
        self.assertEqual(response.json["author_id"], self.admin)

    def test_member_reads_and_assignee_and_admin_change_status(self):
        for path in (f"/teams/{self.team}", f"/teams/{self.team}/tasks", f"/tasks/{self.task}"):
            self.assertEqual(self.client.get(path, headers=self.c).status_code, 200)
        for headers, status in ((self.b, "in_progress"), (self.b, "done"), (self.a, "in_progress")):
            response = self.client.patch(f"/tasks/{self.task}/status", headers=headers, json={"status": status})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json["status"], status)

    def test_assignee_cannot_reassign_or_delete(self):
        self.assertEqual(self.client.patch(f"/tasks/{self.task}/assignee", headers=self.b,
                                           json={"assignee_id": self.observer}).status_code, 403)
        self.assertEqual(self.client.delete(f"/tasks/{self.task}", headers=self.b).status_code, 403)

    def test_invitation_requires_admin_and_only_addressee_accepts(self):
        path = f"/teams/{self.team}/members"
        self.assertEqual(self.client.post(path, headers=self.b, json={"user_id": self.outsider}).status_code, 403)
        self.assertEqual(self.client.post(path, headers=self.a, json={"user_id": self.outsider}).status_code, 201)
        self.assertIsNone(db.session.get(TeamMember, (self.team, self.outsider)))
        accept = f"/teams/{self.team}/invitations/accept"
        self.assertEqual(self.client.post(accept, headers=self.b, json={"user_id": self.outsider}).status_code, 403)
        self.assertEqual(self.client.post(accept, headers=self.x).status_code, 201)
        self.assertEqual(self.client.post(accept, headers=self.x).status_code, 403)
        self.assertIsNone(db.session.get(TeamInvitation, (self.team, self.outsider)))

    def test_external_assignee_is_rejected_without_state_change(self):
        self.assertEqual(self.client.post(f"/teams/{self.team}/tasks", headers=self.a,
                                          json={"title": "No", "assignee_id": self.outsider}).status_code, 400)
        self.assertEqual(self.client.patch(f"/tasks/{self.task}/assignee", headers=self.a,
                                           json={"assignee_id": self.outsider}).status_code, 400)
        self.assertEqual(db.session.query(Task).count(), 1)
        self.assertEqual(db.session.get(Task, self.task).assignee_id, self.member)
        self.assertEqual(self.client.patch(f"/tasks/{self.task}/assignee", headers=self.a,
                                           json={"assignee_id": self.observer}).status_code, 200)

    def test_removal_revokes_existing_session_and_unassigns_tasks(self):
        self.assertEqual(self.client.delete(f"/teams/{self.team}/members/{self.member}", headers=self.c).status_code, 403)
        self.assertEqual(self.client.delete(f"/teams/{self.team}/members/{self.admin}", headers=self.a).status_code, 400)
        self.assertEqual(self.client.delete(f"/teams/{self.team}/members/{self.member}", headers=self.a).status_code, 204)
        for path in (f"/teams/{self.team}", f"/teams/{self.team}/tasks", f"/tasks/{self.task}"):
            self.assertEqual(self.client.get(path, headers=self.b).status_code, 403)
        self.assertEqual(self.client.patch(f"/tasks/{self.task}/status", headers=self.b,
                                           json={"status": "done", "user_id": self.member}).status_code, 403)
        self.assertIsNone(db.session.get(Task, self.task).assignee_id)
        self.assertEqual(db.session.get(Task, self.task).status.value, "new")
        self.assertEqual(self.client.get("/users", headers=self.b).status_code, 200)

    def test_admin_can_delete_task(self):
        self.assertEqual(self.client.delete(f"/tasks/{self.task}", headers=self.a).status_code, 204)
        self.assertIsNone(db.session.get(Task, self.task))

    def test_invalid_input_and_unknown_objects(self):
        for body in ({"title": "x" * 201}, {"title": "ok", "assignee_id": True},
                     {"title": "ok", "description": []}, []):
            self.assertEqual(self.client.post(f"/teams/{self.team}/tasks", headers=self.a, json=body).status_code, 400)
        self.assertEqual(self.client.patch(f"/tasks/{self.task}/status", headers=self.b,
                                           json={"status": "root"}).status_code, 400)
        self.assertEqual(self.client.get("/tasks/999999", headers=self.a).status_code, 404)
        self.assertEqual(self.client.post("/teams", headers=self.a, json={"name": "x" * 129}).status_code, 400)
        self.assertEqual(self.client.post("/teams", headers=self.a, json={"name": "x" * 17000}).status_code, 413)
        self.assertEqual(db.session.query(Team).count(), 2)
