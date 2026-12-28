import argparse
import logging
import os
import sys

from . import demo
from .clients import HubSpot, Stripe
from .queue import Queue
from .server import make_server
from .worker import drain


def env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        sys.exit(f"Set {name} first. See .env.example.")
    return value


def main(argv=None):
    logging.basicConfig(format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="stripesync", description="Stripe payments to HubSpot.")
    parser.add_argument("--db", default="queue.db")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="shuffled and repeated events, offline")
    listen = sub.add_parser("listen", help="receive webhooks on /stripe")
    listen.add_argument("--port", type=int, default=4242)
    sub.add_parser("work", help="save waiting payments to HubSpot; run every minute")
    args = parser.parse_args(argv)
    if args.command == "demo":
        demo.run()
    elif args.command == "listen":
        server = make_server(args.port, args.db, env("STRIPE_WEBHOOK_SECRET"))
        print(f"Listening on http://127.0.0.1:{args.port}/stripe")
        server.serve_forever()
    else:
        clients = Stripe(env("STRIPE_API_KEY")), HubSpot(env("HUBSPOT_TOKEN"))
        saved, failed = drain(Queue(args.db), *clients)
        print(f"Saved {saved}. Failed {failed}, still in the queue.")
        sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
