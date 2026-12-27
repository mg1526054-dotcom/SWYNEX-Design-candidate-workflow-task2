"""Candidate workflow: load the CSV, enforce transitions. Standard library only."""
import csv, json, sqlite3
from datetime import datetime
from pathlib import Path

SRC = Path(__file__).parent
CONFIG = json.loads((SRC / "workflow.json").read_text())
FIELDS = ["application_id", "role", "status", "submitted_date", "reviewer_role"]

def connect(path=":memory:"):
    db = sqlite3.connect(path)
    db.executescript((SRC / "schema.sql").read_text())
    db.executemany("INSERT INTO state VALUES (?,?,?)",
                   [(k, v["candidate"], v["recruiter"]) for k, v in CONFIG["states"].items()])
    db.executemany("INSERT INTO transition VALUES (?,?,?)", CONFIG["transitions"])
    db.commit()
    return db

def is_iso(text):
    try:
        datetime.fromisoformat(text)
        return True
    except ValueError:
        return False

def load(db, csv_path):
    """Return (report_rows, accepted_count). Bad rows are reported, never filled in."""
    with open(csv_path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError("empty file or unexpected header")
        rows = list(reader)
    if not rows:
        raise ValueError("no data rows")
    report, accepted = [], 0
    for row in rows:
        out = {k: row[k] or "" for k in FIELDS}
        missing = [k for k in FIELDS if not out[k].strip()]
        state = CONFIG["legacy_status_map"].get(out["status"])
        error = "missing: " + ",".join(missing) if missing else ""
        if not error and state is None:
            error = "unknown status: " + out["status"]
        if not error:
            try:
                db.execute("INSERT INTO application (application_id,role,source_status,"
                           "submitted_date_raw,reviewer_role,state) VALUES (?,?,?,?,?,?)",
                           (out["application_id"], out["role"], out["status"],
                            out["submitted_date"], out["reviewer_role"], state))
                accepted += 1
            except sqlite3.IntegrityError as e:
                error = str(e)
        out["workflow_state"] = "" if error else state
        out["date_flag"] = "" if is_iso(out["submitted_date"]) else "NOT_ISO"
        out["load_error"] = error
        report.append(out)
    db.commit()
    return report, accepted

def transition(db, app_id, to_state, actor, reason=None):
    row = db.execute("SELECT state, version FROM application WHERE application_id=?",
                     (app_id,)).fetchone()
    if row is None:
        raise ValueError("unknown application_id")
    with db:
        db.execute("INSERT INTO application_event (application_id,version,from_state,to_state,"
                   "actor,reason) VALUES (?,?,?,?,?,?)",
                   (app_id, row[1] + 1, row[0], to_state, actor, reason))
    return to_state
