"""Exercise the public HTTP workflow on disposable fictional data."""
import json
import sys
import tempfile
import threading
from pathlib import Path
from time import perf_counter
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import ThreadingHTTPServer, make_handler
from workflow import Store


def run(base):
    def call(path, role="alex", data=None):
        body = json.dumps(data).encode() if data is not None else None
        headers = {"X-Demo-Role": role, "Content-Type": "application/json"}
        with urlopen(Request(base + "/api/" + path, body, headers), timeout=5) as response:
            return json.load(response)

    start = perf_counter()
    initial = call("cases")
    duration = round((perf_counter() - start) * 1000, 1)
    due = [case["reference"] for case in initial["cases"] if case["reasons"]]
    assert due == ["O-1042", "Q-2051", "Q-2045"], due
    assert "No contact info" in call("cases/2")["reasons"][0]
    assert not call("cases/4")["reasons"]

    def action(action_name, **data):
        version = call("cases/1")["version"]
        return call("cases/1", data={"action": action_name, "version": version, **data})

    action("draft", channel="Outlook email")
    assert call("cases/1")["draft"]["state"] == "draft"
    action("outreach", channel="Outlook email", outcome="Channel failed",
           note="Simulated Outlook outage.", use_draft=True, body="Reviewed draft.")
    assert call("cases/1")["draft"]["state"] == "draft"
    action("outreach", channel="Outlook email", outcome="Reached", acknowledge=True,
           confirm_date=True, use_draft=True, body="Reviewed delivery follow-up.")
    assert call("cases/1")["draft"]["state"] == "sent"
    action("close", terminal="resolved", note="Synthetic customer confirmed delivery timing.")
    closed = call("cases/1")
    assert closed["status"] == "closed"
    events = closed["history"]
    assert [event["action"] for event in events] == ["intake", "draft", "outreach", "outreach", "close"]

    assert "Q-2051" not in [case["reference"] for case in call("cases", "sam")["cases"]]
    call("coverage", "morgan", {"owner": "alex", "covering": "sam"})
    assert "Q-2051" in [case["reference"] for case in call("cases", "sam")["cases"]]
    print(f"HTTP demo passed; initial worklist returned in {duration} ms (one local sample).",
          file=sys.stderr)
    return {"case_id": closed["id"], "source_reference": closed["reference"], "history": events}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        store = Store(Path(directory) / "demo.sqlite3")
        store.initialize()
        with ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store)) as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                print(json.dumps(run(f"http://127.0.0.1:{server.server_port}"), indent=2))
            finally:
                server.shutdown()
                worker.join()
