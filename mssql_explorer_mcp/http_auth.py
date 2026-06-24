# Copyright 2026 Debabrata Saha
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Bearer-token authentication for the optional localhost HTTP transport (ADR 0005).

The default stdio transport needs no auth: the server is a private child process of
the client and nothing else can speak to it. The HTTP transport exists only for the
integrated daemon bridge, where the server runs as the privileged account and Claude (running
as the unprivileged account) connects over a loopback port. A loopback port has no OS-level
access control, so any local process could reach it; a shared bearer token gates it.

The token is compared in constant time so a wrong guess cannot be refined by timing.
The middleware is plain ASGI (no web framework) so it can wrap any ASGI app and be
tested without standing up a server.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from typing import Mapping

BEARER_PREFIX = "Bearer "

# The HTTP transport carries the privileged daemon's database access, so it may bind
# loopback only. Binding a routable address would expose that access to the network.
LOOPBACK_HOSTS = {"127.0.0.1", "::1", "localhost"}
DEFAULT_HTTP_HOST = "127.0.0.1"
DEFAULT_HTTP_PORT = 8765


@dataclass(frozen=True)
class HttpConfig:
    host: str
    port: int
    token: str


def resolve_http_config(env: Mapping[str, str]) -> HttpConfig:
    """Validate the HTTP-transport environment and return its resolved config.

    Raises ValueError on any misconfiguration that would weaken the bridge: a
    missing/blank token, a non-loopback bind address, or a non-integer port.
    """
    token = env.get("MSSQL_EXPLORER_HTTP_TOKEN", "").strip()
    if not token:
        raise ValueError(
            "MSSQL_EXPLORER_HTTP_TOKEN must be set for the HTTP transport"
        )

    host = env.get("MSSQL_EXPLORER_HTTP_HOST", DEFAULT_HTTP_HOST).strip()
    if host not in LOOPBACK_HOSTS:
        raise ValueError(
            f"the HTTP transport may bind to loopback only "
            f"({', '.join(sorted(LOOPBACK_HOSTS))}); refusing host {host!r}"
        )

    port_raw = env.get("MSSQL_EXPLORER_HTTP_PORT", str(DEFAULT_HTTP_PORT))
    try:
        port = int(port_raw)
    except ValueError:
        raise ValueError(
            f"MSSQL_EXPLORER_HTTP_PORT must be an integer; got {port_raw!r}"
        ) from None

    return HttpConfig(host=host, port=port, token=token)


def parse_bearer_token(authorization_header: str | None) -> str | None:
    """Return the token from an `Authorization: Bearer <token>` header, or None."""
    if not authorization_header:
        return None
    if not authorization_header.startswith(BEARER_PREFIX):
        return None
    token = authorization_header[len(BEARER_PREFIX) :].strip()
    return token or None


def token_matches(provided: str | None, expected: str) -> bool:
    """Constant-time check that `provided` equals `expected`.

    Returns False if either side is empty, so an unset expected token (the
    misconfiguration of "no token required") never authorizes a request.
    """
    if not provided or not expected:
        return False
    return hmac.compare_digest(provided, expected)


class BearerTokenASGIMiddleware:
    """Reject HTTP requests that do not carry the expected bearer token.

    Non-HTTP scopes (lifespan, websocket) pass through untouched so the wrapped
    app can start and shut down normally.
    """

    def __init__(self, app, expected_token: str):
        self.app = app
        self.expected_token = expected_token

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            headers = dict(scope.get("headers") or [])
            raw = headers.get(b"authorization")
            provided = parse_bearer_token(raw.decode("latin-1") if raw else None)
            if not token_matches(provided, self.expected_token):
                await self._reject(send)
                return
        await self.app(scope, receive, send)

    @staticmethod
    async def _reject(send):
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"text/plain; charset=utf-8")],
            }
        )
        await send({"type": "http.response.body", "body": b"unauthorized"})
