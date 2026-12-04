"""Run the synthetic FollowThrough demo on loopback."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from workflow import PEOPLE, RuleError, Store

WEB = Path(__file__).with_name("web")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


def make_handler(store):
    class Handler(BaseHTTPRequestHandler):
        def respond(self, code, body, mime="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path in ASSETS:
                name, mime = ASSETS[path]
                self.respond(200, (WEB / name).read_bytes(), mime)
            else:
                self.api(path)

        def do_POST(self):
            self.api(urlsplit(self.path).path, write=True)

        def api(self, path, write=False):
            try:
                actor = self.headers.get("X-Demo-Role")
                if actor not in PEOPLE:
                    raise RuleError("Select a demo role.", 403)
                data = {}
                if write:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 10000 or self.headers.get_content_type() != "application/json":
                        raise RuleError("Expected a small JSON request.")
                    data = json.loads(self.rfile.read(size))
                    if not isinstance(data, dict):
                        raise RuleError("Expected a JSON object.")
                result = self.route(path, actor, data, write)
                self.respond(200, json.dumps(result).encode())
            except RuleError as exc:
                self.respond(exc.status, json.dumps({"error": str(exc)}).encode())
            except (ValueError, UnicodeError):
                self.respond(400, b'{"error":"Invalid request."}')

        @staticmethod
        def route(path, actor, data, write):
            if path == "/api/cases":
                if write:
                    return {"id": store.intake(actor, data)}
                return store.listing(actor)
            if path == "/api/coverage" and write:
                store.coverage(actor, data)
                return {"ok": True}
            if path == "/api/policy" and write:
                store.approve_policy(actor, data)
                return {"ok": True}
            parts = path.strip("/").split("/")
            if len(parts) == 3 and parts[:2] == ["api", "cases"] and parts[2].isdigit():
                case_id = int(parts[2])
                return store.mutate(actor, case_id, data) if write else store.detail(actor, case_id)
            raise RuleError("Page not found.", 404)
    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", default="followthrough.sqlite3")
    args = parser.parse_args()
    store = Store(args.db)
    store.initialize()
    with ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(store)) as server:
        print(f"FollowThrough · http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
