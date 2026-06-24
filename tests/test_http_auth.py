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

"""Tests for the bearer-token auth on the optional localhost HTTP transport."""

import pytest

from mssql_explorer_mcp.http_auth import (
    BearerTokenASGIMiddleware,
    parse_bearer_token,
    resolve_http_config,
    token_matches,
)


# --- header parsing ----------------------------------------------------------

def test_parses_a_well_formed_bearer_header():
    assert parse_bearer_token("Bearer abc123") == "abc123"


def test_strips_surrounding_whitespace_from_the_token():
    assert parse_bearer_token("Bearer   tok  ") == "tok"


def test_missing_header_yields_none():
    assert parse_bearer_token(None) is None


def test_empty_header_yields_none():
    assert parse_bearer_token("") is None


def test_wrong_scheme_yields_none():
    assert parse_bearer_token("Basic abc123") is None


def test_bearer_with_no_token_yields_none():
    assert parse_bearer_token("Bearer ") is None


# --- constant-time comparison ------------------------------------------------

def test_matching_tokens_pass():
    assert token_matches("s3cret", "s3cret") is True


def test_different_tokens_fail():
    assert token_matches("nope", "s3cret") is False


def test_missing_provided_token_fails():
    assert token_matches(None, "s3cret") is False


def test_empty_expected_token_fails():
    # An unset expected token must never authorize anything.
    assert token_matches("anything", "") is False


# --- ASGI middleware ---------------------------------------------------------

class _Recorder:
    """A minimal downstream ASGI app that records whether it was called."""

    def __init__(self):
        self.called = False

    async def __call__(self, scope, receive, send):
        self.called = True
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


async def _drive(middleware, scope):
    sent = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    await middleware(scope, receive, send)
    return sent


def _http_scope(authorization: str | None):
    headers = []
    if authorization is not None:
        headers.append((b"authorization", authorization.encode()))
    return {"type": "http", "headers": headers}


async def test_request_with_correct_token_reaches_the_app():
    app = _Recorder()
    mw = BearerTokenASGIMiddleware(app, expected_token="s3cret")
    sent = await _drive(mw, _http_scope("Bearer s3cret"))
    assert app.called is True
    assert sent[0]["status"] == 200


async def test_request_with_wrong_token_is_rejected_before_the_app():
    app = _Recorder()
    mw = BearerTokenASGIMiddleware(app, expected_token="s3cret")
    sent = await _drive(mw, _http_scope("Bearer wrong"))
    assert app.called is False
    assert sent[0]["status"] == 401


async def test_request_with_no_token_is_rejected():
    app = _Recorder()
    mw = BearerTokenASGIMiddleware(app, expected_token="s3cret")
    sent = await _drive(mw, _http_scope(None))
    assert app.called is False
    assert sent[0]["status"] == 401


async def test_non_http_scopes_pass_through_untouched():
    # The lifespan scope must reach the app so the server can start up.
    app = _Recorder()
    mw = BearerTokenASGIMiddleware(app, expected_token="s3cret")
    await _drive(mw, {"type": "lifespan"})
    assert app.called is True


# --- transport config resolution --------------------------------------------

def test_resolves_defaults_with_a_token():
    cfg = resolve_http_config({"MSSQL_EXPLORER_HTTP_TOKEN": "s3cret"})
    assert cfg.host == "127.0.0.1"
    assert cfg.port == 8765
    assert cfg.token == "s3cret"


def test_missing_token_is_rejected():
    with pytest.raises(ValueError, match="TOKEN"):
        resolve_http_config({})


def test_blank_token_is_rejected():
    with pytest.raises(ValueError, match="TOKEN"):
        resolve_http_config({"MSSQL_EXPLORER_HTTP_TOKEN": "   "})


def test_non_loopback_host_is_refused():
    with pytest.raises(ValueError, match="loopback"):
        resolve_http_config(
            {"MSSQL_EXPLORER_HTTP_TOKEN": "s3cret", "MSSQL_EXPLORER_HTTP_HOST": "0.0.0.0"}
        )


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_loopback_hosts_are_allowed(host):
    cfg = resolve_http_config(
        {"MSSQL_EXPLORER_HTTP_TOKEN": "s3cret", "MSSQL_EXPLORER_HTTP_HOST": host}
    )
    assert cfg.host == host


def test_custom_port_is_honoured():
    cfg = resolve_http_config(
        {"MSSQL_EXPLORER_HTTP_TOKEN": "s3cret", "MSSQL_EXPLORER_HTTP_PORT": "9001"}
    )
    assert cfg.port == 9001


def test_non_integer_port_is_rejected():
    with pytest.raises(ValueError, match="PORT"):
        resolve_http_config(
            {"MSSQL_EXPLORER_HTTP_TOKEN": "s3cret", "MSSQL_EXPLORER_HTTP_PORT": "abc"}
        )
