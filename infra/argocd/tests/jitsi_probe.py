"""Join and leave a lecture room as a student would, over XMPP (#302).

Used by root-test.sh inside the cluster. It listens for the attendance events
Prosody sends, logs in with a signed token, asks Jicofo to open the room,
enters, leaves, and prints every event received as one JSON line. Only the
Python standard library is used.

Environment: BOSH_URL, DOMAIN, KEY (token signing key), WEBHOOK_SECRET, ROOM.
"""

import base64
import hashlib
import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

DOMAIN = os.environ["DOMAIN"]
ROOM = os.environ["ROOM"]
USER_ID = "0193f0c4-0000-7000-8000-000000000302"
EVENTS = []


class Receiver(BaseHTTPRequestHandler):
    """Stand-in for the API's webhook: records path, authentication and body."""

    def do_POST(self):
        """Store one event and answer 204 like the API."""
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        ok = self.headers.get("Authorization") == "Bearer " + os.environ["WEBHOOK_SECRET"]
        EVENTS.append({"path": self.path, "authenticated": ok, "body": json.loads(body)})
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        """Keep the output to the events only."""


def b64(data):
    """URL-safe base64 without padding, as JWT needs."""
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def mint():
    """A lecture token as the API signs it (cohorts/live.py)."""
    now = int(time.time())
    claims = {
        "aud": "jitsi", "iss": "edurima", "sub": DOMAIN, "room": ROOM,
        "nbf": now - 10, "exp": now + 300,
        "context": {"user": {"id": USER_ID, "name": "Probe", "email": "p@example.com",
                             "moderator": True}},
    }
    head = b64(b'{"alg":"HS256","typ":"JWT"}') + b"." + b64(json.dumps(claims).encode())
    sign = hmac.new(os.environ["KEY"].encode(), head, hashlib.sha256).digest()
    return (head + b"." + b64(sign)).decode()


class Bosh:
    """A minimal XMPP-over-HTTP session."""

    NS = "xmlns='http://jabber.org/protocol/httpbind' xmlns:xmpp='urn:xmpp:xbosh'"

    def __init__(self):
        """Open the session with the token in the URL, as the web app does."""
        self.url = f"{os.environ['BOSH_URL']}?room={ROOM}&token={mint()}"
        self.rid = 1000
        out = self.post(f"to='{DOMAIN}' ver='1.6' wait='3' hold='1' xmpp:version='1.0'")
        self.sid = re.search(r"\bsid=['\"]([^'\"]+)", out).group(1)

    def post(self, attrs, stanza=""):
        """Send one body and return the raw answer."""
        self.rid += 1
        data = f"<body {self.NS} rid='{self.rid}' {attrs}>{stanza}</body>".encode()
        headers = {"Host": DOMAIN, "Content-Type": "text/xml"}
        request = urllib.request.Request(self.url, data, headers)
        with urllib.request.urlopen(request, timeout=20) as answer:
            return answer.read().decode()

    def send(self, stanza, until=None):
        """Send a stanza and poll until ``until`` appears in an answer."""
        out = self.post(f"sid='{self.sid}'", stanza)
        for _ in range(8):
            if until is None or until in out:
                return out
            out += self.post(f"sid='{self.sid}'")
        sys.exit(f"no {until!r} in: {out[-900:]}")


def main():
    """Run the visit and print the events."""
    server = HTTPServer(("0.0.0.0", 8080), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    xmpp = Bosh()
    sasl = "xmlns='urn:ietf:params:xml:ns:xmpp-sasl'"
    xmpp.send(f"<auth {sasl} mechanism='ANONYMOUS'/>", "<success")
    xmpp.post(f"sid='{xmpp.sid}' to='{DOMAIN}' xmpp:restart='true'")
    bind = xmpp.send(
        "<iq xmlns='jabber:client' type='set' id='b'>"
        "<bind xmlns='urn:ietf:params:xml:ns:xmpp-bind'/></iq>", "</jid>")
    jid = re.search(r"<jid>([^<]+)", bind).group(1)
    # Only Jicofo may create rooms: ask it first, as the web app does.
    xmpp.send(
        f"<iq xmlns='jabber:client' type='set' id='c' to='focus.{DOMAIN}'>"
        f"<conference xmlns='http://jitsi.org/protocol/focus' "
        f"room='{ROOM.lower()}@muc.{DOMAIN}' machine-uid='probe'/></iq>", "ready=")
    seat = f"{ROOM.lower()}@muc.{DOMAIN}/{jid.split('-')[0]}"
    xmpp.send(
        f"<presence xmlns='jabber:client' to='{seat}'>"
        "<x xmlns='http://jabber.org/protocol/muc'/></presence>", "code='110'")
    time.sleep(2)
    xmpp.send(f"<presence xmlns='jabber:client' to='{seat}' type='unavailable'/>")
    # Give Prosody time to deliver the leave event.
    for _ in range(20):
        if any(e["path"].endswith("/occupant/left") for e in EVENTS):
            break
        time.sleep(1)
    for event in EVENTS:
        print(json.dumps(event))


if __name__ == "__main__":
    main()
