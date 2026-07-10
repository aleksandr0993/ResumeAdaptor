from __future__ import annotations

import json
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from core.config import Settings, get_settings


class HHAuth:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()
        self.tokens_path = self.settings.hh_tokens_path

    def get_access_token(self) -> str:
        tokens = self._load_tokens()
        if tokens.get("access_token") and not self._is_expired(tokens):
            return tokens["access_token"]
        if tokens.get("refresh_token"):
            try:
                return self.refresh_access_token()
            except httpx.HTTPStatusError:
                pass
        return self.authenticate()

    def refresh_access_token(self) -> str:
        tokens = self._load_tokens()
        refresh_token = tokens.get("refresh_token")
        if not refresh_token:
            return self.authenticate()

        if not self.settings.hh_client_id or not self.settings.hh_client_secret:
            raise ValueError("HH_CLIENT_ID and HH_CLIENT_SECRET must be set.")

        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.settings.hh_oauth_base}/token",
                data={
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                    "client_id": self.settings.hh_client_id,
                    "client_secret": self.settings.hh_client_secret,
                },
            )
            resp.raise_for_status()
            token_data = resp.json()

        self._save_tokens(token_data)
        return token_data["access_token"]

    def authenticate(self) -> str:
        if not self.settings.hh_client_id or not self.settings.hh_client_secret:
            raise ValueError(
                "HH_CLIENT_ID and HH_CLIENT_SECRET must be set. "
                "Register an app at https://dev.hh.ru/admin"
            )

        auth_url = (
            f"{self.settings.hh_oauth_base}/authorize?"
            + urlencode(
                {
                    "response_type": "code",
                    "client_id": self.settings.hh_client_id,
                    "redirect_uri": self.settings.hh_redirect_uri,
                }
            )
        )
        print(f"Opening browser for hh.ru authorization...\n{auth_url}")
        webbrowser.open(auth_url)

        parsed = urlparse(self.settings.hh_redirect_uri)
        port = parsed.port or 8765

        code_holder: dict[str, str] = {}

        class CallbackHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                query = parse_qs(urlparse(self.path).query)
                if "code" in query:
                    code_holder["code"] = query["code"][0]
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(b"<h1>Authorization successful. You can close this tab.</h1>")
                else:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"Authorization failed")

            def log_message(self, format, *args):
                pass

        server = HTTPServer(("localhost", port), CallbackHandler)
        print(f"Waiting for OAuth callback on http://localhost:{port}/callback ...")
        server.handle_request()

        if "code" not in code_holder:
            raise RuntimeError("OAuth authorization failed: no code received")

        token_data = self._exchange_code(code_holder["code"])
        self._save_tokens(token_data)
        return token_data["access_token"]

    def _exchange_code(self, code: str) -> dict:
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.settings.hh_oauth_base}/token",
                data={
                    "grant_type": "authorization_code",
                    "client_id": self.settings.hh_client_id,
                    "client_secret": self.settings.hh_client_secret,
                    "redirect_uri": self.settings.hh_redirect_uri,
                    "code": code,
                },
            )
            resp.raise_for_status()
            return resp.json()

    def _is_expired(self, tokens: dict) -> bool:
        obtained = tokens.get("obtained_at")
        if obtained is None:
            return True
        expires_in = tokens.get("expires_in", 1_209_600)
        return time.time() >= obtained + expires_in - 300

    def _load_tokens(self) -> dict:
        if self.tokens_path.exists():
            return json.loads(self.tokens_path.read_text(encoding="utf-8"))
        return {}

    def _save_tokens(self, tokens: dict) -> None:
        tokens = dict(tokens)
        tokens["obtained_at"] = time.time()
        self.tokens_path.parent.mkdir(parents=True, exist_ok=True)
        self.tokens_path.write_text(json.dumps(tokens, indent=2), encoding="utf-8")
