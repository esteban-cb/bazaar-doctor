from __future__ import annotations

import base64
import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

HandlerFn = Callable[["LocalHTTPServer", BaseHTTPRequestHandler], None]


class LocalHTTPServer:
    """Tiny in-process HTTP server so probe tests do not hit the network."""

    def __init__(self) -> None:
        self.handler: HandlerFn | None = None
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def base_url(self) -> str:
        assert self._server is not None
        host, port = self._server.server_address
        if isinstance(host, bytes):
            host = host.decode()
        return f"http://{host}:{port}"

    def url(self, path: str = "/") -> str:
        if not path.startswith("/"):
            path = "/" + path
        return f"{self.base_url}{path}"

    def set_handler(self, handler: HandlerFn) -> None:
        self.handler = handler

    def start(self) -> None:
        outer = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                assert outer.handler is not None, "no handler configured"
                outer.handler(outer, self)

            def do_POST(self) -> None:
                assert outer.handler is not None, "no handler configured"
                outer.handler(outer, self)

            def do_HEAD(self) -> None:
                assert outer.handler is not None, "no handler configured"
                outer.handler(outer, self)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None


@pytest.fixture()
def http_server() -> Iterator[LocalHTTPServer]:
    server = LocalHTTPServer()
    server.start()
    try:
        yield server
    finally:
        server.stop()


def write_response(
    request: BaseHTTPRequestHandler,
    *,
    status: int,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
) -> None:
    request.send_response(status)
    if headers:
        for name, value in headers.items():
            request.send_header(name, value)
    request.send_header("Content-Length", str(len(body)))
    request.end_headers()
    if body and request.command != "HEAD":
        request.wfile.write(body)


def make_payment_required_header(payload: dict[str, Any]) -> str:
    return base64.b64encode(json.dumps(payload).encode("utf-8")).decode("ascii")
