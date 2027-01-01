import unittest
from urllib.parse import parse_qs, urlparse

import httpx

from agent.auth import SCOPES, OAuth, Vault
from agent.core import Problem


class Memory(dict):
    def ids(self):
        return [k for k in self if len(k) == 64]

    def save(self, k, v):
        self[k] = v

    def delete(self, k):
        del self[k]


class Login(unittest.TestCase):
    def setUp(self):
        self.num = 0

        def handler(req):
            if req.url.path == "/revoke":
                return httpx.Response(200)
            if req.url.path.endswith("userinfo"):
                self.num += 1
                return httpx.Response(
                    200,
                    json={
                        "sub": str(self.num),
                        "email_verified": True,
                        "email": f"a{self.num}@example.invalid",
                    },
                )
            return httpx.Response(
                200,
                json={
                    "access_token": "fixture",
                    "refresh_token": "fixture",
                    "scope": SCOPES["ads"],
                },
            )

        self.auth = OAuth(
            Memory(client={"client_id": "fixture"}),
            httpx.Client(transport=httpx.MockTransport(handler)),
        )

    def test_oauth(self):
        for _ in range(2):
            q = parse_qs(urlparse(self.auth.start()).query)
            self.assertEqual(q["code_challenge_method"], ["S256"])
            self.assertEqual(q["redirect_uri"], ["http://127.0.0.1:8765/"])
            granted = q["scope"][0].split()
            self.assertIn(SCOPES["ads"], granted)
            state = q["state"][0]
            key = self.auth.finish(state, "code")
            with self.assertRaises(Problem):
                self.auth.finish(state, "code")
        self.assertEqual(len(self.auth.vault.ids()), 2)
        self.assertEqual(self.auth.access(key, "ads", True), "fixture")
        with self.assertRaises(Problem):
            self.auth.access(key, "ga4")
        self.auth.remove(key, True)
        with self.assertRaises(Problem):
            self.auth.access(key, "ads")
        with self.assertRaises(Problem):
            Vault().file("../client")
