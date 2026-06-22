#!/usr/bin/env python3
"""Local OpenAI API reverse proxy for SSH reverse-tunnel use."""

import argparse
import http.client
import os
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Iterable


HOP_BY_HOP_HEADERS = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailer",
    "transfer-encoding",
    "upgrade",
    "host",
}


@dataclass(frozen=True)
class ProxyConfig:
    """Runtime settings for the local reverse proxy."""

    listen_host: str
    listen_port: int
    upstream_host: str
    upstream_port: int
    api_key: str
    timeout_seconds: int


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments for the proxy process."""

    parser = argparse.ArgumentParser(
        description="Forward local HTTP requests to the OpenAI API with an injected API key."
    )
    parser.add_argument("--host", default="127.0.0.1", help="Local listen host.")
    parser.add_argument("--port", type=int, default=8080, help="Local listen port.")
    parser.add_argument(
        "--upstream-host",
        default="llmapi.roboscience.xyz",
        help="Upstream OpenAI-compatible API host.",
    )
    parser.add_argument(
        "--upstream-port",
        type=int,
        default=443,
        help="Upstream HTTPS port.",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="Upstream request timeout in seconds.",
    )
    return parser.parse_args()


def load_config(args: argparse.Namespace) -> ProxyConfig:
    """Load proxy configuration from CLI arguments and environment variables."""

    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("OPENAI_API_KEY is required on the intranet machine.")

    return ProxyConfig(
        listen_host=args.host,
        listen_port=args.port,
        upstream_host=args.upstream_host,
        upstream_port=args.upstream_port,
        api_key=api_key,
        timeout_seconds=args.timeout,
    )


def filtered_request_headers(headers: Iterable[tuple[str, str]], config: ProxyConfig) -> dict[str, str]:
    """Build upstream request headers while injecting OpenAI authentication."""

    forwarded = {
        key: value
        for key, value in headers
        if key.lower() not in HOP_BY_HOP_HEADERS and key.lower() != "authorization"
    }
    forwarded["Host"] = config.upstream_host
    forwarded["Authorization"] = f"Bearer {config.api_key}"
    forwarded["Connection"] = "close"
    return forwarded


def filtered_response_headers(headers: Iterable[tuple[str, str]]) -> list[tuple[str, str]]:
    """Remove hop-by-hop headers before returning the upstream response."""

    return [
        (key, value)
        for key, value in headers
        if key.lower() not in HOP_BY_HOP_HEADERS
    ]


def make_handler(config: ProxyConfig) -> type[BaseHTTPRequestHandler]:
    """Create an HTTP handler bound to the current proxy configuration."""

    class OpenAIProxyHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            """Proxy a GET request."""

            self.proxy()

        def do_POST(self) -> None:
            """Proxy a POST request."""

            self.proxy()

        def do_PUT(self) -> None:
            """Proxy a PUT request."""

            self.proxy()

        def do_PATCH(self) -> None:
            """Proxy a PATCH request."""

            self.proxy()

        def do_DELETE(self) -> None:
            """Proxy a DELETE request."""

            self.proxy()

        def do_OPTIONS(self) -> None:
            """Proxy an OPTIONS request."""

            self.proxy()

        def proxy(self) -> None:
            """Forward the current request to the configured upstream API."""

            if self.path == "/healthz":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.send_header("Content-Length", "2")
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(b"ok")
                self.close_connection = True
                return

            content_length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(content_length) if content_length else None
            upstream_headers = filtered_request_headers(self.headers.items(), config)

            connection = http.client.HTTPSConnection(
                config.upstream_host,
                config.upstream_port,
                timeout=config.timeout_seconds,
            )

            try:
                connection.request(
                    self.command,
                    self.path,
                    body=body,
                    headers=upstream_headers,
                )
                upstream = connection.getresponse()

                self.send_response(upstream.status, upstream.reason)
                for key, value in filtered_response_headers(upstream.getheaders()):
                    self.send_header(key, value)
                self.send_header("Connection", "close")
                self.end_headers()

                while True:
                    chunk = upstream.read(8192)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except Exception as exc:
                message = f"proxy error: {exc}\n".encode("utf-8", errors="replace")
                self.send_response(502)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(message)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(message)
            finally:
                connection.close()
                self.close_connection = True

    return OpenAIProxyHandler


def main() -> None:
    """Start the local OpenAI API reverse proxy."""

    config = load_config(parse_args())
    server = ThreadingHTTPServer(
        (config.listen_host, config.listen_port),
        make_handler(config),
    )
    print(
        f"OpenAI proxy listening on http://{config.listen_host}:{config.listen_port} "
        f"-> https://{config.upstream_host}:{config.upstream_port}",
        flush=True,
    )
    server.serve_forever()


if __name__ == "__main__":
    main()
