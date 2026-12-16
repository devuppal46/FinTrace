"""Signed cookie sessions for registered users and the passwordless test demo.

``.env``: DEMO_PASSWORD, SESSION_SECRET.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Dict, Optional

from server.config import _get
from server.sources import read_rows

COOKIE = "pd_session"
MAX_AGE = 12 * 3600
DEMO_PASSWORD = _get("DEMO_PASSWORD", "")
SESSION_VERSION = "3"
_SECRET = (_get("SESSION_SECRET", "") or secrets.token_hex(32)).encode()


def users() -> Dict[str, Dict]:
    return {r["email"].lower(): {"id": r["user_id"], "email": r["email"],
                                 "name": f"{r['first_name'].title()} {r['last_name'].title()}".strip()}
            for r in read_rows("emails/users_data.csv")}


def check(email: str, password: str) -> Optional[Dict]:
    if not DEMO_PASSWORD or not isinstance(email, str) or not isinstance(password, str):
        return None
    if not hmac.compare_digest(password.encode(), DEMO_PASSWORD.encode()):
        return None
    return users().get(email.strip().lower())


@dataclass(frozen=True)
class Session:
    user_id: str
    demo: bool = False


def sign(session: Session) -> str:
    scope = "demo" if session.demo else "account"
    payload = f"{SESSION_VERSION}|{scope}|{session.user_id}|{int(time.time()) + MAX_AGE}"
    mac = hmac.new(_SECRET, payload.encode(), hashlib.sha256).hexdigest()
    return base64.urlsafe_b64encode(f"{payload}|{mac}".encode()).decode()


def verify(token: Optional[str]) -> Optional[Session]:
    if not token:
        return None
    try:
        version, scope, user_id, exp, mac = base64.urlsafe_b64decode(token.encode()).decode().split("|")
        if version != SESSION_VERSION or scope not in {"demo", "account"} or int(exp) < time.time():
            return None
    except Exception:   # noqa: BLE001
        return None
    good = hmac.new(_SECRET, f"{version}|{scope}|{user_id}|{exp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(mac, good):
        return None
    if scope == "account" and not DEMO_PASSWORD:
        return None
    return Session(user_id, demo=scope == "demo")


def user_by_id(user_id: str) -> Optional[Dict]:
    return next((u for u in users().values() if u["id"] == user_id), None)
