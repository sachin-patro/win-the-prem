"""Private sidecar. Only the current public observation crosses the network."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from queue import Queue
from threading import Thread

from harbor_prem.protocol import Manager
from prem.league import Scenario
from prem.runner import encode, read, run


def create_server(settings, root, address):
    # An empty journal is a real no-submission trial. A missing one means
    # the verifier did not receive evidence from this service.
    root.mkdir(parents=True, exist_ok=True)
    (root / "attempts.jsonl").touch(exist_ok=False)
    views, replies = Queue(), Queue()

    def exchange(view):
        views.put(view)
        packet = replies.get()
        with (root / "attempts.jsonl").open("a") as journal:
            print(encode(packet), file=journal)
        return packet

    def simulate():
        try:
            result = run(
                Scenario(**settings["scenario"]),
                "model",
                Manager(settings["label"], exchange),
                root,
            )
            if result["complete"]:
                views.put({"done": True})
            elif result["failure_type"] in ("attempts_exhausted", "notebook_limit"):
                views.put(dict(done=True, completed=False, failure=result["failure"]))
            else:
                views.put(None)
        except Exception:
            views.put(None)
            raise

    class Handler(BaseHTTPRequestHandler):
        timeout = 15

        def log_request(self, code, size="-"):
            # Health probes and normal turns need no per-request logs.
            if code >= 400:
                super().log_request(code, size)

        def respond(self):
            if self.server.view is None:
                return self.send_error(500)
            body = encode(self.server.view).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != "/observe":
                return self.send_error(404)
            self.respond()

        def do_POST(self):
            if self.path != "/submit":
                return self.send_error(404)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 65536:
                    return self.send_error(413)
                packet = json.loads(self.rfile.read(size))
                encode(packet)
            except (ValueError, RecursionError):
                return self.send_error(400)
            view = self.server.view
            if (
                not view
                or view["done"]
                or not isinstance(packet, dict)
                or type(packet.get("turn")) is not int
                or packet["turn"] != view["turn"]
            ):
                return self.send_error(409)
            replies.put(packet)
            self.server.view = views.get()
            self.respond()

    # A single HTTP worker serializes submissions, including stale retries.
    server = HTTPServer(address, Handler)
    Thread(target=simulate, daemon=True).start()
    server.view = views.get()
    return server


if __name__ == "__main__":
    with create_server(
        read(Path("settings.json")), Path("/episode"), ("0.0.0.0", 8765)
    ) as server:
        server.serve_forever()
