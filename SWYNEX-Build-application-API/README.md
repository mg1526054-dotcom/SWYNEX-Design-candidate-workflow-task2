# SWYNEX Task 2: Build application API

Create, list and status endpoints for a simulated recruitment portal, built on the Task 1 workflow. All data is synthetic.

## Run
Python 3.8+, no packages.

    python src/test_api.py    # 11 checks over HTTP, writes evidence/
    python src/api.py         # server at http://127.0.0.1:8000

## Endpoints
Every request needs the header `X-Role: candidate`, `recruiter` or `viewer`.

| Method and path | Purpose | Body |
|---|---|---|
| POST `/applications` | Create (candidate only) | `application_id`, `role`, `status`, `submitted_date`, `reviewer_role` |
| GET `/applications?state=SUBMITTED` | List, filter is optional | none |
| GET `/applications/{id}/status` | Current status | none |
| PATCH `/applications/{id}/status` | Change status | `to_state`, `reason` (needed to reject) |

Errors: 400 bad input, 401 no role, 403 wrong role, 404 not found, 409 duplicate or invalid move.

Try it while the server runs (macOS/Linux; on Windows use `curl.exe` in Command Prompt):

    curl -H "X-Role: recruiter" http://127.0.0.1:8000/applications

## Flow
`input/practice-data.csv` -> `output/portal.db` (created on first start) -> API -> JSON responses.
Delete `output/portal.db` to reset.

## Changes from Task 1
`workflow.py`, `workflow.json` and `schema.sql` are reused unchanged. `api.py` and `test_api.py` are new.

## Assumptions
- New applications need all five fields, `status` of `open`, and an ISO `submitted_date`.
- `role` is `owner`, `agent` or `requester`; `reviewer_role` is `recruiter` or `viewer`.
- Imported dates are placeholders in the supplied data and are returned unchanged.

## Limitations
- `X-Role` is not authentication: anyone can claim any role.
- Candidates can list every application, and are not tied to their own.
- No paging, no HTTPS, one request at a time. For local use only.
- Status history is stored in the database but has no endpoint.
