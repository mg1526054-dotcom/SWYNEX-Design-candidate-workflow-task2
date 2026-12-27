"""Send real HTTP requests to the API and save the evidence: python src/test_api.py"""
import csv, json, sys, tempfile, threading
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from api import ROOT, make_server

NEW = {"application_id": "SYN-0001", "role": "agent", "status": "open",
       "submitted_date": "2026-12-27", "reviewer_role": "recruiter"}
NO_STATUS = {k: v for k, v in NEW.items() if k != "status"}
A1 = "/applications/APPLICATION-0001/status"

# id, description, method, path, role, body, expected code
CASES = [
    ("V01", "Create a synthetic application", "POST", "/applications", "candidate", NEW, 201),
    ("V02", "List all applications", "GET", "/applications", "recruiter", None, 200),
    ("V03", "Read one status", "GET", A1, "candidate", None, 200),
    ("V04", "Recruiter shortlists", "PATCH", A1, "recruiter", {"to_state": "SHORTLISTED"}, 200),
    ("V05", "Missing status field", "POST", "/applications", "candidate", NO_STATUS, 400),
    ("V06", "Empty body", "POST", "/applications", "candidate", {}, 400),
    ("V07", "Candidate tries a recruiter move", "PATCH", A1, "candidate", {"to_state": "INTERVIEW"}, 403),
    ("V08", "Duplicate application_id", "POST", "/applications", "candidate", NEW, 409),
    ("V09", "Skipping stages", "PATCH", A1, "recruiter", {"to_state": "HIRED"}, 409),
    ("V10", "Unknown application", "GET", "/applications/NONE/status", "viewer", None, 404),
    ("V11", "No role header", "GET", "/applications", None, None, 401),
]

def call(base, method, path, role, body):
    data = None if body is None else json.dumps(body).encode()
    headers = {"X-Role": role} if role else {}
    try:
        with urlopen(Request(base + path, data=data, headers=headers, method=method), timeout=5) as r:
            return r.status, json.load(r)
    except HTTPError as e:
        return e.code, json.load(e)

def summary(code, data):
    if "error" in data:
        return f"{code}: {data['error']}"
    if "count" in data:
        return f"{code}: count={data['count']}"
    return f"{code}: {data['state']}"

EXPECTED = ["201: SUBMITTED", "200: count=25", "200: UNDER_REVIEW", "200: SHORTLISTED",
            "400: missing or not text: status",
            "400: missing or not text: application_id, role, status, submitted_date, reviewer_role",
            "403: candidate is not permitted to make this move",
            "409: application_id already exists",
            "409: cannot move from SHORTLISTED to HIRED",
            "404: application not found",
            "401: X-Role header must be candidate, recruiter or viewer"]

with tempfile.TemporaryDirectory() as folder:
    server = make_server(Path(folder) / "test.db", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    results, log = [], []
    for (cid, desc, method, path, role, body, _), expected in zip(CASES, EXPECTED):
        code, data = call(base, method, path, role, body)
        observed = summary(code, data)
        verdict = "PASS" if observed == expected else "FAIL"
        results.append(dict(case_id=cid, test_case=desc, expected=expected, observed=observed,
                            pass_fail=verdict, evidence=f"evidence/test-log.txt {cid}"))
        shown = data if "count" not in data else {"count": data["count"], "first": data["applications"][0]}
        log.append(f"{cid} [{verdict}] {desc}\n{method} {path}  X-Role: {role}\n"
                   f"body: {json.dumps(body)}\nresponse {code}: {json.dumps(shown)}\n")
    server.shutdown()
    server.server_close()
    server.db.close()

(ROOT / "evidence").mkdir(exist_ok=True)

def write(name, rows):
    with open(ROOT / "evidence" / name, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

write("validation-results.csv", results)
by_id = {r["case_id"]: r for r in results}
write("validation-template.csv", [
    dict(test_id=t, test_case=name, expected=by_id[c]["expected"], observed=by_id[c]["observed"],
         pass_fail=by_id[c]["pass_fail"], evidence=by_id[c]["evidence"])
    for t, name, c in [("T01", "Normal input", "V01"), ("T02", "Missing or empty input", "V05"),
                       ("T03", "Constraint violation", "V07")]])
passed = sum(r["pass_fail"] == "PASS" for r in results)
log.append(f"{passed}/{len(results)} passed")
(ROOT / "evidence" / "test-log.txt").write_text("\n".join(log) + "\n")
for r in results:
    print(r["case_id"], r["pass_fail"], r["test_case"], "->", r["observed"])
print(log[-1])
sys.exit(passed != len(results))
