import hashlib
import os
import unittest
from datetime import timedelta

from flask_migrate import upgrade
from sqlalchemy import select
from werkzeug.security import check_password_hash

from app import create_app
from app.extensions import db
from app.models import AuthSession, User, utcnow


class AuthTests(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("DATABASE_URL", "sqlite://")
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.context = self.app.app_context()
        self.context.push()
        upgrade()
        self.client = self.app.test_client()
        self.password = "local-test-password"

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        db.session.execute(db.text("DROP TABLE IF EXISTS alembic_version"))
        db.session.commit()
        self.context.pop()

    def account(self, username):
        result = self.client.post("/users", json={"username": username, "password": self.password})
        self.assertEqual(result.status_code, 201)
        login = self.client.post("/login", json={"username": username, "password": self.password})
        self.assertEqual(login.status_code, 200)
        return result.json["id"], {"Authorization": "Bearer " + login.json["token"]}

    def test_password_and_session_are_not_stored_in_plaintext(self):
        user_id, headers = self.account("alice")
        user = db.session.get(User, user_id)
        self.assertTrue(check_password_hash(user.password_hash, self.password))
        self.assertNotEqual(user.password_hash, self.password)
        token = headers["Authorization"].split()[1]
        self.assertIsNotNone(db.session.get(AuthSession, hashlib.sha256(token.encode()).hexdigest()))
        self.assertIsNone(db.session.get(AuthSession, token))
        self.assertNotIn("password", self.client.get("/users", headers=headers).text)

    def test_login_failure_has_same_response_for_unknown_user(self):
        self.account("alice")
        responses = [self.client.post("/login", json={"username": name, "password": "wrong-password"})
                     for name in ("alice", "unknown")]
        self.assertEqual([r.status_code for r in responses], [401, 401])
        self.assertEqual(responses[0].json, responses[1].json)

    def test_expiry_logout_and_forged_token(self):
        _, headers = self.account("alice")
        self.assertEqual(self.client.get("/users", headers=headers).status_code, 200)
        session = db.session.scalar(select(AuthSession))
        session.expires_at = utcnow() - timedelta(seconds=1)
        db.session.commit()
        self.assertEqual(self.client.get("/users", headers=headers).status_code, 401)
        _, headers = self.account("bob")
        self.assertEqual(self.client.post("/logout", headers=headers).status_code, 204)
        self.assertEqual(self.client.get("/users", headers=headers).status_code, 401)
        self.assertEqual(self.client.get("/users", headers={"Authorization": "Bearer " + "0" * 64}).status_code, 401)

    def test_registration_validation(self):
        for data in ({"username": "alice"}, {"username": "x" * 65, "password": self.password},
                     {"username": "alice", "password": "short"}, [], None):
            with self.subTest(data=data):
                self.assertEqual(self.client.post("/users", json=data).status_code, 400)
        self.account("alice")
        self.assertEqual(self.client.post("/users", json={"username": "alice", "password": self.password}).status_code, 400)

    def test_request_without_session_cannot_act_as_another_user(self):
        # SR-04/SR-10, T-04: on d9ffd4a this request created a team for user 1 (201).
        user_id, _ = self.account("alice")
        for headers in ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer short"}):
            with self.subTest(headers=headers):
                response = self.client.post("/teams", json={"name": "X", "admin_id": user_id}, headers=headers)
                self.assertEqual(response.status_code, 401)
        self.assertEqual(db.session.scalar(db.text("SELECT COUNT(*) FROM teams")), 0)

    def test_identity_fields_in_body_are_ignored(self):
        # SR-10, T-10, D-01: the acting user comes from the session, not from admin_id/author_id.
        alice_id, alice = self.account("alice")
        bob_id, bob = self.account("bob")
        team = self.client.post("/teams", json={"name": "X", "admin_id": alice_id}, headers=bob)
        self.assertEqual(team.status_code, 201)
        self.assertEqual(team.json["admin_id"], bob_id)
        task = self.client.post(f"/teams/{team.json['id']}/tasks",
                                json={"title": "Y", "author_id": alice_id}, headers=bob)
        self.assertEqual(task.status_code, 201)
        self.assertEqual(task.json["author_id"], bob_id)


if __name__ == "__main__":
    unittest.main()
