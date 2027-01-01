"""Installed-client OAuth with PKCE and a per-Windows-user encrypted vault."""

import base64
import hashlib
import json
import os
import re
import secrets
import threading
import time
from urllib.parse import urlencode

import httpx

from .core import HOME, ORIGIN, Problem

CALLBACK = ORIGIN + "/"
TOKEN = "https://oauth2.googleapis.com/token"
SCOPES = {
    k: "https://www.googleapis.com/auth/" + v
    for k, v in {
        "ga4": "analytics.readonly",
        "admob": "admob.report",
        "admob_readonly": "admob.readonly",
        "ads": "adwords",
    }.items()
}


class Vault:
    def __init__(self):
        self.folder = HOME / "vault"

    def file(self, key):
        if not re.fullmatch(r"client|[a-f0-9]{64}", key):
            raise Problem("Unknown identity.")
        return self.folder / (key + ".bin")

    def ids(self):
        return [
            p.stem
            for p in self.folder.glob("*.bin")
            if re.fullmatch("[a-f0-9]{64}", p.stem)
        ]

    def get(self, key):
        f = self.file(key)
        if not f.exists():
            return None
        try:
            import win32crypt

            return json.loads(
                win32crypt.CryptUnprotectData(f.read_bytes(), None, None, None, 1)[1]
            )
        except Exception:
            raise Problem(
                "Cannot unlock Windows credentials. Check the Windows profile and DPAPI installation."
            ) from None

    def save(self, key, value):
        path = self.file(key)
        self.folder.mkdir(parents=True, exist_ok=True)
        try:
            import win32crypt

            encrypted = win32crypt.CryptProtectData(
                json.dumps(value).encode(), "Voice Agent", None, None, None, 1
            )
            tmp = path.with_suffix("." + secrets.token_hex(8))
            tmp.write_bytes(encrypted)
            os.replace(tmp, path)
        except Exception:
            raise Problem(
                "Windows DPAPI storage failed. Credentials were not saved."
            ) from None

    def delete(self, key):
        self.file(key).unlink(missing_ok=True)


class OAuth:
    def __init__(self, vault=None, client=None):
        self.vault = Vault() if vault is None else vault
        self.http = client or httpx.Client(timeout=25, trust_env=False)
        self.pending = {}
        self.tokens = {}
        self.lock = threading.RLock()

    def start(self):
        client = self.vault.get("client")
        if not client:
            raise Problem(
                "Open Google Accounts and select Sign in with Google to configure access."
            )
        verifier = secrets.token_urlsafe(64)
        state = secrets.token_urlsafe(32)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
            .decode()
            .rstrip("=")
        )
        with self.lock:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[1] > now}
            if len(self.pending) >= 10:
                self.pending.pop(next(iter(self.pending)))
            self.pending[state] = (verifier, now + 600)
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
            {
                "client_id": client["client_id"],
                "redirect_uri": CALLBACK,
                "response_type": "code",
                "access_type": "offline",
                "prompt": "select_account consent",
                "state": state,
                "scope": " ".join(
                    [
                        "openid",
                        "email",
                        SCOPES["ga4"],
                        SCOPES["admob"],
                        SCOPES["admob_readonly"],
                        SCOPES["ads"],
                    ]
                ),
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            }
        )

    def exchange(self, **fields):
        client = self.vault.get("client")
        if not client:
            raise Problem("Set up Google access in Google Accounts first.")
        result = self.http.post(TOKEN, data={**client, **fields})
        if result.status_code != 200:
            if result.status_code >= 500:
                raise Problem(
                    "Google sign-in service is temporarily unavailable. Try again."
                )
            try:
                code = result.json().get("error")
            except (ValueError, AttributeError):
                code = ""
            if code in ("invalid_client", "unauthorized_client"):
                raise Problem(
                    "Check the Desktop OAuth client in Credentials.cmd and the Google Cloud project."
                )
            raise Problem(
                "Google authorization expired or was denied. Reconnect this identity."
            )
        data = result.json()
        if not data.get("access_token"):
            raise Problem("Missing Google access grant. Reconnect.")
        return data

    def cache(self, key, data):
        self.tokens[key] = (
            data["access_token"],
            time.monotonic() + int(data.get("expires_in", 3600)) - 90,
        )

    def finish(self, state, code):
        with self.lock:
            result = self.pending.pop(state, None)
            if not result or time.monotonic() > result[1] or not code:
                raise Problem("Sign-in cancelled, expired or invalid. Start again.")
            data = self.exchange(
                code=code,
                code_verifier=result[0],
                redirect_uri=CALLBACK,
                grant_type="authorization_code",
            )
            response = self.http.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": "Bearer " + data["access_token"]},
            )
            if response.status_code != 200:
                raise Problem("Unable to verify Google identity. Allow email access.")
            user = response.json()
            if (
                not user.get("email_verified")
                or not user.get("sub")
                or not user.get("email")
            ):
                raise Problem("A verified Google identity is required.")
            key = hashlib.sha256(user["sub"].encode()).hexdigest()
            prior = self.vault.get(key) or {}
            refresh = data.get("refresh_token") or prior.get("refresh")
            if not refresh:
                raise Problem("No offline grant. Revoke the prior grant and reconnect.")
            self.vault.save(
                key,
                {
                    "email": user["email"],
                    "refresh": refresh,
                    "scopes": data.get("scope", "").split(),
                },
            )
            self.cache(key, data)
            return key

    def access(self, key, source, force=False):
        with self.lock:
            if key not in self.vault.ids():
                raise Problem("Disconnected identity.")
            user = self.vault.get(key)
            required = {
                "admob": (SCOPES["admob"], SCOPES["admob_readonly"]),
            }.get(source, (SCOPES[source],))
            if not any(scope in user["scopes"] for scope in required):
                raise Problem(
                    f"Missing {source} permission (Google OAuth scope). Reconnect and grant the required scope."
                )
            if force or self.tokens.get(key, ("", 0))[1] <= time.monotonic():
                data = self.exchange(
                    refresh_token=user["refresh"], grant_type="refresh_token"
                )
                if data.get("refresh_token"):
                    user["refresh"] = data["refresh_token"]
                    self.vault.save(key, user)
                self.cache(key, data)
            return self.tokens[key][0]

    def remove(self, key, revoke):
        with self.lock:
            if key not in self.vault.ids():
                raise Problem("Unknown identity.")
            if revoke:
                response = self.http.post(
                    "https://oauth2.googleapis.com/revoke",
                    data={"token": self.vault.get(key)["refresh"]},
                )
                if response.status_code != 200:
                    raise Problem(
                        "Revocation failed. Remove access in your Google account, then forget locally."
                    )
            self.tokens.pop(key, None)
            self.vault.delete(key)
