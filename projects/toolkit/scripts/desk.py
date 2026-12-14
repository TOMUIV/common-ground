"""On-demand, loopback-only view of one local coordination ref."""

import argparse
import secrets
import subprocess
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import cg
import overview


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # Do not log the capability URL or request headers.
        pass

    def do_GET(self):
        app = self.server
        if self.headers.get_all("Host") != [app.authority] or self.path not in (
            app.path,
            app.path + "tip",
        ):
            self.send_error(404)
            return
        if self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            self.send_error(403)
            return
        try:
            tip = app.tip()
            if self.path == app.path:
                if app.cached_tip != tip:
                    data = cg.board_data(tip, cg.load_events(tip), app.remote)
                    app.page = overview.render(data, live=True).encode()
                    app.cached_tip = tip
                body = app.page
                mime = "text/html"
            else:
                body = tip.encode()
                mime = "text/plain"
        except (OSError, ValueError, subprocess.SubprocessError, KeyError):
            self.send_error(503)
            return
        app.last = time.monotonic()
        self.send_response(200)
        for name, value in {
            "Content-Type": mime + "; charset=utf-8",
            "Content-Length": str(len(body)),
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
        }.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


class Desk(HTTPServer):
    def __init__(self, root):
        cg.ROOT = root.resolve(strict=True)
        if Path(cg.git("rev-parse", "--show-toplevel")).resolve() != cg.ROOT:
            raise ValueError("Specify a Git workspace root")
        self.remote = "origin" in cg.git("remote").splitlines()
        self.ref = "refs/remotes/origin/coordination" if self.remote else cg.REF
        self.tip()
        super().__init__(("127.0.0.1", 0), Page)
        self.authority = f"127.0.0.1:{self.server_port}"
        self.path = "/" + secrets.token_urlsafe(24) + "/"
        self.url = "http://" + self.authority + self.path
        self.cached_tip = None
        self.timeout = 1
        self.last = time.monotonic()

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(2)
        return connection, address

    def tip(self):
        tip = cg.git("rev-parse", "--verify", self.ref, optional=True)
        if not tip:
            raise ValueError(
                "Local snapshot unavailable. Check board or initialize coordination first."
            )
        return tip

    def serve(self, idle):
        while time.monotonic() - self.last < idle:
            self.handle_request()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--repo", required=True, type=Path)
    p.add_argument("--idle", type=int, default=180)
    p.add_argument("--open", action="store_true")
    a = p.parse_args()
    if not 30 <= a.idle <= 3600:
        p.error("Use 30 to 3600 idle seconds")
    try:
        with Desk(a.repo) as server:
            print(server.url, flush=True)
            if a.open:
                webbrowser.open(server.url)
            server.serve(a.idle)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        p.error(str(exc))
    except KeyboardInterrupt:
        pass
