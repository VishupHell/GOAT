import os
import re
import unittest
from pathlib import Path

import yaml

from app import create_app
from app.auth import PUBLIC


class ContractTests(unittest.TestCase):
    def test_every_operation_documents_actual_authentication(self):
        os.environ.setdefault("DATABASE_URL", "sqlite://")
        app = create_app()
        spec = yaml.safe_load(Path("app/docs/openapi.yaml").read_text())
        actual = set()
        for rule in app.url_map.iter_rules():
            if rule.endpoint == "static":
                continue
            path = re.sub(r"<int:(\w+)>", r"{\1}", rule.rule)
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                actual.add((path, method.lower()))
                operation = spec["paths"][path][method.lower()]
                protected = bool(operation.get("security", spec["security"]))
                self.assertEqual(protected, rule.endpoint not in PUBLIC, (method, path))
        documented = {(p, m) for p, item in spec["paths"].items()
                      for m in item if m in {"get", "post", "patch", "delete", "put"}}
        self.assertEqual(actual, documented)

    def test_spec_does_not_accept_actor_identity_as_authority(self):
        spec = yaml.safe_load(Path("app/docs/openapi.yaml").read_text())
        for path, method in (("/teams", "post"), ("/teams/{team_id}/tasks", "post"),
                             ("/tasks/{task_id}/status", "patch")):
            schema = spec["paths"][path][method]["requestBody"]["content"]["application/json"]["schema"]
            self.assertFalse({"admin_id", "author_id", "user_id", "role"} & schema["properties"].keys())
