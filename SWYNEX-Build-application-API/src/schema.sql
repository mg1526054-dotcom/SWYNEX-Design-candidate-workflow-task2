PRAGMA foreign_keys = ON;
CREATE TABLE state (code TEXT PRIMARY KEY, candidate_label TEXT NOT NULL, recruiter_label TEXT NOT NULL);
CREATE TABLE transition (
  from_state TEXT NOT NULL REFERENCES state, to_state TEXT NOT NULL REFERENCES state,
  actor TEXT NOT NULL CHECK (actor IN ('candidate','recruiter')),
  PRIMARY KEY (from_state, to_state, actor));
CREATE TABLE application (
  application_id TEXT PRIMARY KEY,
  role TEXT NOT NULL CHECK (role IN ('owner','agent','requester')),
  source_status TEXT CHECK (source_status IN ('open','pending','closed')),
  submitted_date_raw TEXT,
  reviewer_role TEXT CHECK (reviewer_role IN ('recruiter','viewer')),
  state TEXT NOT NULL REFERENCES state,
  version INTEGER NOT NULL DEFAULT 0);
CREATE TABLE application_event (
  event_id INTEGER PRIMARY KEY,
  application_id TEXT NOT NULL REFERENCES application,
  version INTEGER NOT NULL,
  from_state TEXT NOT NULL, to_state TEXT NOT NULL, actor TEXT NOT NULL,
  reason TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (application_id, version));

CREATE TRIGGER check_event BEFORE INSERT ON application_event BEGIN
  SELECT RAISE(ABORT,'stale or wrong current state') WHERE NOT EXISTS (
    SELECT 1 FROM application WHERE application_id=NEW.application_id
      AND state=NEW.from_state AND version+1=NEW.version);
  SELECT RAISE(ABORT,'transition not permitted for actor') WHERE NOT EXISTS (
    SELECT 1 FROM transition WHERE from_state=NEW.from_state
      AND to_state=NEW.to_state AND actor=NEW.actor);
  SELECT RAISE(ABORT,'rejection requires a reason')
    WHERE NEW.to_state='REJECTED' AND trim(coalesce(NEW.reason,''))='';
END;
CREATE TRIGGER apply_event AFTER INSERT ON application_event BEGIN
  UPDATE application SET state=NEW.to_state, version=NEW.version
  WHERE application_id=NEW.application_id;
END;
CREATE TRIGGER guard_state BEFORE UPDATE OF state, version ON application BEGIN
  SELECT RAISE(ABORT,'change state through application_event') WHERE NOT EXISTS (
    SELECT 1 FROM application_event WHERE application_id=OLD.application_id
      AND version=NEW.version AND version=OLD.version+1
      AND from_state=OLD.state AND to_state=NEW.state);
END;
CREATE TRIGGER events_no_update BEFORE UPDATE ON application_event
  BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
CREATE TRIGGER events_no_delete BEFORE DELETE ON application_event
  BEGIN SELECT RAISE(ABORT,'audit log is append-only'); END;
