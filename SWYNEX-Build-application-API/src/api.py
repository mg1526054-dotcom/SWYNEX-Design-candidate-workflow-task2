"""Application API (standard library only). Start with: python src/api.py"""
import json, sqlite3
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from workflow import CONFIG, FIELDS, connect, load, transition

ROOT = Path(__file__).resolve().parent.parent
ACTORS = ("candidate", "recruiter", "viewer")

def open_db(path):
    """Create the database from the practice CSV the first time, then reuse it."""
    if Path(path).exists():
        db = sqlite3.connect(path, check_same_thread=False)
        db.execute("PRAGMA foreign_keys = ON")
    else:
        Path(path).parent.mkdir(exist_ok=True)
        db = connect(":memory:")
        load(db, ROOT / "input" / "practice-data.csv")
        saved = sqlite3.connect(path, check_same_thread=False)
        db.backup(saved)
        db.close()
        db = saved
        db.execute("PRAGMA foreign_keys = ON")
    return db

class ApiError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message

def record(db, app_id):
    row = db.execute("SELECT application_id, role, submitted_date_raw, reviewer_role, state "
                     "FROM application WHERE application_id=?", (app_id,)).fetchone()
    if row is None:
        raise ApiError(404, "application not found")
    data = dict(zip(["application_id", "role", "submitted_date", "reviewer_role", "state"], row))
    data["candidate_view"] = CONFIG["states"][data["state"]]["candidate"]
    data["recruiter_view"] = CONFIG["states"][data["state"]]["recruiter"]
    return data

def require_text(body, names):
    missing = [n for n in names if not isinstance(body.get(n), str) or not body[n].strip()]
    if missing:
        raise ApiError(400, "missing or not text: " + ", ".join(missing))

def create(db, actor, body):
    if actor != "candidate":
        raise ApiError(403, "only a candidate can create an application")
    require_text(body, FIELDS)
    if body["status"] != "open":
        raise ApiError(400, "a new application must have status open")
    try:
        datetime.fromisoformat(body["submitted_date"])
    except ValueError:
        raise ApiError(400, "submitted_date must be ISO format, e.g. 2026-12-27")
    try:
        with db:
            db.execute("INSERT INTO application (application_id, role, source_status, "
                       "submitted_date_raw, reviewer_role, state) VALUES (?,?,?,?,?,?)",
                       (body["application_id"], body["role"], body["status"],
                        body["submitted_date"], body["reviewer_role"], "SUBMITTED"))
    except sqlite3.IntegrityError as error:
        if "UNIQUE" in str(error):
            raise ApiError(409, "application_id already exists")
        raise ApiError(400, "role or reviewer_role is not an allowed value")
    return record(db, body["application_id"])

def change_status(db, actor, app_id, body):
    current = record(db, app_id)["state"]
    require_text(body, ["to_state"])
    target, reason = body["to_state"], body.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise ApiError(400, "reason must be text")
    allowed_actors = [a for f, t, a in CONFIG["transitions"] if f == current and t == target]
    if not allowed_actors:
        raise ApiError(409, f"cannot move from {current} to {target}")
    if actor not in allowed_actors:
        raise ApiError(403, f"{actor} is not permitted to make this move")
    if target == "REJECTED" and not (reason or "").strip():
        raise ApiError(400, "rejection requires a reason")
    transition(db, app_id, target, actor, reason)
    return record(db, app_id)

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):   self.handle_request("GET")
    def do_POST(self):  self.handle_request("POST")
    def do_PATCH(self): self.handle_request("PATCH")

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 10000:
                raise ValueError
            body = json.loads(self.rfile.read(length))
        except ValueError:
            raise ApiError(400, "body must be a small JSON object")
        if not isinstance(body, dict):
            raise ApiError(400, "body must be a small JSON object")
        return body

    def route(self, method):
        db = self.server.db
        actor = self.headers.get("X-Role")
        if actor not in ACTORS:
            raise ApiError(401, "X-Role header must be candidate, recruiter or viewer")
        url = urlparse(self.path)
        parts = url.path.strip("/").split("/")
        if parts == ["applications"] and method == "GET":
            wanted = parse_qs(url.query).get("state", [None])[0]
            if wanted and wanted not in CONFIG["states"]:
                raise ApiError(400, "unknown state")
            ids = db.execute("SELECT application_id FROM application WHERE ? IS NULL OR state=? "
                             "ORDER BY application_id", (wanted, wanted)).fetchall()
            return 200, {"count": len(ids), "applications": [record(db, i[0]) for i in ids]}
        if parts == ["applications"] and method == "POST":
            return 201, create(db, actor, self.read_json())
        if len(parts) == 3 and parts[0] == "applications" and parts[2] == "status":
            if method == "GET":
                return 200, record(db, parts[1])
            if method == "PATCH":
                return 200, change_status(db, actor, parts[1], self.read_json())
        raise ApiError(404, "no such endpoint")

    def handle_request(self, method):
        try:
            code, data = self.route(method)
        except ApiError as error:
            code, data = error.code, {"error": error.message}
        payload = json.dumps(data, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):
        pass

def make_server(db_path, port):
    server = HTTPServer(("127.0.0.1", port), Handler)
    server.db = open_db(db_path)
    return server

if __name__ == "__main__":
    print("API running at http://127.0.0.1:8000 (Ctrl+C to stop)")
    make_server(ROOT / "output" / "portal.db", 8000).serve_forever()
