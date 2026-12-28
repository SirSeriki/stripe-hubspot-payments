"""Takes Stripe's webhooks. It only checks, queues and answers, so Stripe never times out."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

from .queue import Queue
from .rules import charge_id_from
from .signature import is_genuine

MAX_BODY = 1_000_000


def make_server(port: int, db_path: str, secret: str, host="127.0.0.1") -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if self.path != "/stripe" or not 0 < size <= MAX_BODY:
                return self.answer(404)
            body = self.rfile.read(size)
            if not is_genuine(body, self.headers.get("Stripe-Signature", ""), secret):
                return self.answer(400)
            charge = charge_id_from(json.loads(body))
            if charge:
                queue = Queue(db_path)
                queue.add(charge)
                queue.db.close()
            self.answer(200)

        def answer(self, status):
            self.send_response(status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_):
            pass

    return HTTPServer((host, port), Handler)
