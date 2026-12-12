"""Authenticated HTTP probes through ZAP; save passive alerts without credentials."""

import argparse
import json
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

parser = argparse.ArgumentParser()
parser.add_argument("--target", default="http://goat-ek3-api:8000")
parser.add_argument("--proxy", default="http://127.0.0.1:18090")
parser.add_argument("--output", default="evidence/raw")
args = parser.parse_args()
opener = build_opener(ProxyHandler({"http": args.proxy}))
direct = build_opener(ProxyHandler({}))
observations = []
credentials = ["local-dast-password"]


def zap(path, **params):
    with direct.open(args.proxy + "/JSON/" + path + "/?" + urlencode(params), timeout=10) as response:
        return json.load(response)


def call(method, path, expected, token=None, body=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(args.target + path, headers=headers, method=method,
                      data=json.dumps(body).encode() if body is not None else None)
    try:
        response = opener.open(request, timeout=15)
    except HTTPError as error:
        response = error
    with response:
        content = response.read().decode()
        observations.append({"method": method, "path": path, "expected": expected, "actual": response.code})
        if response.code != expected:
            raise AssertionError(observations[-1])
        return json.loads(content) if content and response.headers.get_content_type() == "application/json" else None


users = {}
for name in ("dast-admin", "dast-member", "dast-observer", "dast-outsider"):
    user = call("POST", "/users", 201, body={"username": name, "password": credentials[0]})
    login = call("POST", "/login", 200, body={"username": name, "password": credentials[0]})
    users[name] = (user["id"], login["token"])
    credentials.append(login["token"])
admin, a = users["dast-admin"]
member, b = users["dast-member"]
observer, c = users["dast-observer"]
outsider, x = users["dast-outsider"]
team = call("POST", "/teams", 201, a, {"name": "DAST X", "admin_id": outsider})["id"]
call("POST", "/teams", 201, x, {"name": "DAST Y"})
for user, token in ((member, b), (observer, c)):
    call("POST", f"/teams/{team}/members", 201, a, {"user_id": user})
    call("POST", f"/teams/{team}/invitations/accept", 403, x, {"user_id": user})
    call("POST", f"/teams/{team}/invitations/accept", 201, token)
task = call("POST", f"/teams/{team}/tasks", 201, a, {"title": "Private", "assignee_id": member})["id"]
for path in (f"/teams/{team}", f"/teams/{team}/tasks", f"/tasks/{task}"):
    call("GET", path, 401)
    call("GET", path, 403, x)
    call("GET", path, 200, c)
call("POST", f"/teams/{team}/tasks", 403, c, {"title": "Fake", "author_id": admin})
call("POST", f"/teams/{team}/tasks", 400, a, {"title": "Invalid", "assignee_id": outsider})
call("POST", f"/teams/{team}/members", 403, c, {"user_id": outsider})
call("PATCH", f"/tasks/{task}/status", 403, c, {"status": "done", "user_id": member, "role": "admin"})
call("PATCH", f"/tasks/{task}/assignee", 403, b, {"assignee_id": observer})
call("PATCH", f"/tasks/{task}/assignee", 400, a, {"assignee_id": outsider})
call("DELETE", f"/tasks/{task}", 403, b)
assert call("GET", f"/tasks/{task}", 200, a)["status"] == "new"
call("PATCH", f"/tasks/{task}/status", 200, b, {"status": "done"})
call("DELETE", f"/teams/{team}/members/{member}", 403, c)
call("DELETE", f"/teams/{team}/members/{member}", 204, a)
call("GET", f"/tasks/{task}", 403, b)
call("PATCH", f"/tasks/{task}/status", 403, b, {"status": "new"})
assert call("GET", f"/tasks/{task}", 200, a)["assignee_id"] is None
call("DELETE", f"/tasks/{task}", 204, a)
call("POST", "/logout", 204, b)
call("GET", "/users", 401, b)
for path in ("/health", "/docs", "/openapi.yaml"):
    call("GET", path, 200)
for attempt in range(60):
    pending = int(zap("pscan/view/recordsToScan")["recordsToScan"])
    if pending == 0:
        break
    if attempt % 10 == 0:
        print(f"ZAP passive records remaining: {pending}", flush=True)
    time.sleep(1)
else:
    raise RuntimeError("ZAP passive scan did not finish")
out = Path(args.output)
out.mkdir(parents=True, exist_ok=True)
report = json.dumps(zap("core/view/alerts", baseurl=args.target), indent=2)
for credential in credentials:
    report = report.replace(credential, "[REDACTED]")
(out / "dast.json").write_text(report + "\n")
(out / "http.json").write_text(json.dumps({
    "zap": zap("core/view/version"), "scope": args.target,
    "mode": "passive ZAP + explicit authenticated negative/regression HTTP probes; no active scan",
    "observations": observations,
}, indent=2) + "\n")
print(f"HTTP probes passed: {len(observations)}; ZAP report saved")
