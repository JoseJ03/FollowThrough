"""SQLite case intake, worklist rules and human-controlled transitions."""
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import date, datetime, timedelta, timezone

from drafting import generate

PEOPLE = {"alex": "Alex Rivera", "sam": "Sam Patel", "morgan": "Morgan Lee"}
ADVISORS = {"alex", "sam"}
CHANNELS = {"Outlook email": "email", "Store phone": "phone"}
OUTCOMES = {"Reached", "No answer", "Resolved", "Escalated", "Channel failed"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
 id INTEGER PRIMARY KEY, version INTEGER NOT NULL DEFAULT 1, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS history (
 id INTEGER PRIMARY KEY, case_id INTEGER NOT NULL REFERENCES cases(id),
 actor TEXT NOT NULL, at TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS history_no_update BEFORE UPDATE ON history
 BEGIN SELECT RAISE(ABORT, 'Case history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS history_no_delete BEFORE DELETE ON history
 BEGIN SELECT RAISE(ABORT, 'Case history is append-only'); END;
CREATE TABLE IF NOT EXISTS coverage (owner TEXT PRIMARY KEY, covering TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS policy (
 version INTEGER PRIMARY KEY, lead_days INTEGER NOT NULL, actor TEXT NOT NULL,
 at TEXT NOT NULL, rationale TEXT NOT NULL
);
INSERT OR IGNORE INTO policy VALUES (1, 2, 'baseline', 'initial', 'Assignment 2 baseline');
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY);
"""


class RuleError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def clean(data, key, limit=200):
    value = data.get(key, "")
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise RuleError(f"Invalid {key.replace('_', ' ')}.")
    return value.strip()


def day(data, key):
    value = clean(data, key, 10)
    if not value:
        return ""
    try:
        if date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise RuleError(f"Use YYYY-MM-DD for {key.replace('_', ' ')}.")


def worklist_reasons(case, today, lead_days):
    if case["status"] == "closed":
        return []
    reasons = []
    if not (case["email"] or case["phone"]):
        reasons.append("No contact info · needs alternate outreach")
    if not case["reference"]:
        reasons.append("Missing upstream reference")
    if case["escalated"]:
        reasons.append("Escalated for supervisor review")
    if case["kind"] == "order":
        if case["concern"]:
            reasons.append("Concern still open")
        if not case["date"]:
            reasons.append("Delivery date missing")
        elif case["communicated"] and case["date"] != case["communicated"]:
            reasons.append("Delivery date changed · notify customer")
        if case["date"]:
            days = (date.fromisoformat(case["date"]) - today).days
            if 0 <= days <= lead_days and case["date"] != case["communicated"]:
                reasons.append(f"Delivery in {days} day(s)")
            elif days < 0 and not case["delivery_checked"]:
                reasons.append("Delivery date passed · check outcome")
    else:
        promotion = bool(case["promo_end"] and case["promo_end"] >= today.isoformat())
        interest = bool(case["last_interest"] and
                        0 <= (today - date.fromisoformat(case["last_interest"])).days < 14)
        new_without_promotion = (not case["promo_end"] and not case["last_interest"] and
                                 0 <= (today - date.fromisoformat(case["created"])).days < 14)
        if promotion:
            reasons.append("Quote eligible · active promotion")
        if interest:
            reasons.append("Quote eligible · recent customer interest")
        if new_without_promotion:
            reasons.append("Quote eligible · within 14 days of intake")
        if case["future_date"]:
            reasons.append("Quote eligible · advisor recorded purchase timeframe")
    return reasons


class Store:
    def __init__(self, path, today=date.today, drafter=generate):
        self.path, self.today, self.drafter = path, today, drafter

    @contextmanager
    def connection(self, write=False):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            if write:
                conn.execute("BEGIN IMMEDIATE")
            yield conn

    def initialize(self):
        with self.connection() as conn:
            conn.executescript(SCHEMA)
        with self.connection(write=True) as conn:
            if not conn.execute("INSERT OR IGNORE INTO settings VALUES ('seeded')").rowcount:
                return
            today = self.today()
            def offset(days):
                return (today + timedelta(days=days)).isoformat()
            fixtures = [
                dict(kind="order", reference="O-1042", customer="Jordan", date=offset(2),
                     email="jordan@example.invalid"),
                dict(kind="quote", reference="Q-2051", customer="Taylor", promo_end=offset(4)),
                dict(kind="order", reference="O-1049", customer="Casey", date=offset(3),
                     communicated=offset(1), phone="202-555-0142", concern="Check delivery timing."),
                dict(kind="quote", reference="Q-2040", customer="Avery", promo_end=offset(-2),
                     last_interest=offset(-20), email="avery@example.invalid"),
                dict(kind="quote", reference="Q-2045", customer="Riley", promo_end=offset(-5),
                     last_interest=offset(-25), future_date=offset(22), email="riley@example.invalid"),
            ]
            for position, data in enumerate(fixtures):
                self._intake(conn, "sam" if position == 2 else "alex", data)

    def _timestamp(self):
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def _history(self, conn, case_id, actor, action, detail):
        conn.execute("INSERT INTO history(case_id, actor, at, action, detail) VALUES (?,?,?,?,?)",
                     (case_id, actor, self._timestamp(), action, json.dumps(detail)))

    def _intake(self, conn, actor, data):
        kind = clean(data, "kind")
        if kind not in {"order", "quote"}:
            raise RuleError("Choose an order or quote.")
        case = {key: clean(data, key) for key in ("reference", "customer", "email", "phone", "concern")}
        if not case["customer"]:
            raise RuleError("A customer display name is required.")
        case.update({key: day(data, key) for key in
                     ("date", "communicated", "promo_end", "last_interest", "future_date")})
        case.update(kind=kind, created=self.today().isoformat(), owner=actor, status="open", escalated=False,
                    delivery_checked=False, draft=None)
        case_id = conn.execute("INSERT INTO cases(payload) VALUES (?)",
                               (json.dumps(case),)).lastrowid
        self._history(conn, case_id, actor, "intake", {"kind": kind, "reference": case["reference"]})
        return case_id

    def intake(self, actor, data):
        self._advisor(actor)
        with self.connection(write=True) as conn:
            return self._intake(conn, actor, data)

    @staticmethod
    def _advisor(actor):
        if actor not in ADVISORS:
            raise RuleError("Choose an advisor account for this action.", 403)

    @staticmethod
    def _supervisor(actor):
        if actor != "morgan":
            raise RuleError("Supervisor access is required.", 403)

    def _get(self, conn, case_id):
        row = conn.execute("SELECT * FROM cases WHERE id = ?", (case_id,)).fetchone()
        if row is None:
            raise RuleError("Case not found.", 404)
        return dict(json.loads(row["payload"]), id=row["id"], version=row["version"])

    def _may_view(self, conn, actor, case):
        return (actor == "morgan" or actor == case["owner"] or
                conn.execute("SELECT 1 FROM coverage WHERE owner=? AND covering=?",
                             (case["owner"], actor)).fetchone() is not None)

    def _events(self, conn, case_id):
        return [dict(row, detail=json.loads(row["detail"])) for row in conn.execute(
            "SELECT actor, at, action, detail FROM history WHERE case_id=? ORDER BY id", (case_id,))]

    def _policy(self, conn):
        return dict(conn.execute("SELECT * FROM policy ORDER BY version DESC LIMIT 1").fetchone())

    def listing(self, actor):
        with self.connection() as conn:
            policy = self._policy(conn)
            cases = [dict(json.loads(row["payload"]), id=row["id"], version=row["version"])
                     for row in conn.execute("SELECT * FROM cases ORDER BY id")]
            visible = [dict(case, reasons=worklist_reasons(case, self.today(), policy["lead_days"]))
                       for case in cases if self._may_view(conn, actor, case)]
            for case in visible:
                for key in ("email", "phone", "concern"):
                    del case[key]
            coverage = [dict(row) for row in conn.execute("SELECT * FROM coverage")] if actor == "morgan" else []
            return {"cases": visible, "policy": policy, "coverage": coverage, "as_of": self.today().isoformat()}

    def detail(self, actor, case_id):
        with self.connection() as conn:
            case = self._get(conn, case_id)
            if not self._may_view(conn, actor, case):
                raise RuleError("This case is outside the selected role’s coverage.", 403)
            case["reasons"] = worklist_reasons(case, self.today(), self._policy(conn)["lead_days"])
            case["history"] = self._events(conn, case_id)
            case["previous"] = self._same_day(case["history"])
            return case

    def _same_day(self, history):
        today = datetime.now().astimezone().date()
        return next((event for event in history
                     if event["action"] == "outreach" and
                     datetime.fromisoformat(event["at"]).astimezone().date() == today), None)

    def coverage(self, actor, data):
        self._supervisor(actor)
        owner, delegate = clean(data, "owner"), clean(data, "covering")
        if owner not in ADVISORS or (delegate and (delegate not in ADVISORS or owner == delegate)):
            raise RuleError("Select an owner and a different covering advisor.")
        with self.connection(write=True) as conn:
            if delegate:
                conn.execute("INSERT OR REPLACE INTO coverage VALUES (?,?)", (owner, delegate))
            else:
                conn.execute("DELETE FROM coverage WHERE owner=?", (owner,))

    def approve_policy(self, actor, data):
        self._supervisor(actor)
        try:
            lead = int(clean(data, "lead_days"))
        except ValueError as exc:
            raise RuleError("Enter a whole number of days.") from exc
        rationale = clean(data, "rationale")
        if not 0 <= lead <= 14 or not rationale:
            raise RuleError("Use 0–14 days and give a reason for the change.")
        with self.connection(write=True) as conn:
            version = self._policy(conn)["version"] + 1
            conn.execute("INSERT INTO policy VALUES (?,?,?,?,?)",
                         (version, lead, actor, self._timestamp(), rationale))

    def _require_channel(self, case, data):
        channel = clean(data, "channel")
        if channel not in CHANNELS or not case[CHANNELS[channel]]:
            raise RuleError("Choose Outlook or the store phone with captured contact information.")
        return channel

    def mutate(self, actor, case_id, data):
        action = clean(data, "action")
        self._advisor(actor)
        with self.connection(write=True) as conn:
            case = self._get(conn, case_id)
            if not self._may_view(conn, actor, case):
                raise RuleError("This case is outside the selected role’s coverage.", 403)
            if data.get("version") != case["version"]:
                raise RuleError("The case changed. Reload it before saving.", 409)
            if case["status"] == "closed":
                raise RuleError("A closed case is read-only.", 409)
            details = self._apply(conn, case, data, action)
            version = case.pop("version")
            case.pop("id")
            conn.execute("UPDATE cases SET payload=?, version=? WHERE id=?",
                         (json.dumps(case), version + 1, case_id))
            self._history(conn, case_id, actor, action, details)
            return details

    def _apply(self, conn, case, data, action):
        draft = case["draft"]
        if action == "draft":
            channel = self._require_channel(case, data)
            if draft and draft["state"] == "draft":
                raise RuleError("Review or discard the current draft first.")
            try:
                result = self.drafter(case, channel)
            except Exception as exc:
                raise RuleError("Drafting is unavailable. The case and manual workflow remain available.", 503) from exc
            case["draft"] = dict(result, channel=channel, state="draft")
            return {"channel": channel, "outline": result["outline"], "features": result["features"]}
        if action == "discard":
            if not draft or draft["state"] != "draft":
                raise RuleError("There is no pending draft.")
            draft["state"] = "discarded"
            return {"channel": draft["channel"]}
        if action == "outreach":
            return self._outreach(conn, case, data)
        if action == "update_fields":
            allowed = (("reference", "email", "phone", "date", "communicated") if case["kind"] == "order"
                       else ("reference", "email", "phone", "promo_end", "last_interest", "future_date"))
            changes = {}
            for key in allowed:
                if key in data:
                    value = clean(data, key) if key in allowed[:3] else day(data, key)
                    if value != case[key]:
                        changes[key] = value
            if not changes:
                raise RuleError("Change a case field before saving.")
            if case["draft"] and case["draft"]["state"] == "draft":
                case["draft"]["state"] = "discarded"
            if "date" in changes:
                case["delivery_checked"] = False
            case.update(changes)
            return {"fields_changed": list(changes)}
        note = clean(data, "note", 500)
        if action in {"concern", "resolve_concern"} and case["kind"] == "order" and note:
            if action == "resolve_concern" and not case["concern"]:
                raise RuleError("There is no open concern to resolve.")
            case["concern"] = note if action == "concern" else ""
            if action == "resolve_concern":
                case["escalated"] = False
            return {"note": note}
        if action == "close" and note and self._events(conn, case["id"]):
            terminal = clean(data, "terminal")
            expected = {"resolved"} if case["kind"] == "order" else {"recaptured", "lost"}
            if terminal not in expected or case["concern"] or case["escalated"]:
                raise RuleError("Use a valid disposition and resolve any open concern or escalation first.")
            if terminal == "recaptured" and not clean(data, "order_ref"):
                raise RuleError("Add the linked order reference for a recaptured quote.")
            if draft and draft["state"] == "draft":
                raise RuleError("Review or discard the pending draft before closing.")
            case["status"] = "closed"
            return {"disposition": terminal, "note": note, "linked_order": clean(data, "order_ref")}
        raise RuleError("Choose a valid case action and provide any required note.")

    def _outreach(self, conn, case, data):
        channel = self._require_channel(case, data)
        outcome, note = clean(data, "outcome"), clean(data, "note", 500)
        if outcome not in OUTCOMES or (outcome in {"Resolved", "Escalated", "Channel failed"} and not note):
            raise RuleError("Choose an outcome. For resolution, escalation or failure, add a note.")
        previous = self._same_day(self._events(conn, case["id"]))
        if previous and data.get("acknowledge") is not True:
            raise RuleError("Review the earlier outreach warning and acknowledge the repeat attempt.", 409)
        draft = case["draft"]
        draft_confirmed = False
        if data.get("use_draft") is True:
            body = clean(data, "body", 1500)
            if not draft or draft["state"] != "draft" or channel != draft["channel"] or not body:
                raise RuleError("Review the pending draft and choose its original channel.")
            draft_confirmed = outcome != "Channel failed" and (channel != "Store phone" or outcome != "No answer")
            if draft_confirmed:
                draft.update(body=body, state="sent")
        if outcome == "Escalated":
            case["escalated"] = True
        if outcome == "Resolved":
            case.update(concern="", escalated=False, delivery_checked=True)
        if (data.get("confirm_date") is True and case["kind"] == "order" and
                outcome in {"Reached", "Resolved"} and case["date"]):
            case.update(communicated=case["date"], delivery_checked=True)
        case["status"] = "in_progress"
        return {"channel": channel, "outcome": outcome, "note": note,
                "draft_used": draft_confirmed,
                "duplicate_acknowledged": bool(previous)}
