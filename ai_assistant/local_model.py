"""Bounded direct transport for a local Ollama instance."""
import http.client
import ipaddress
import json
import socket
from threading import Timer
from time import monotonic
from urllib.parse import urlsplit

MAX_RESPONSE = 64 * 1024
DEADLINE = 60


class ModelResponse(str):
    """Keep the text transport compatible while exposing completion status."""

    def __new__(cls, text, done, done_reason):
        value = super().__new__(cls, text)
        value.done = done
        value.done_reason = done_reason
        return value


def generate(url, payload, *, timeout=DEADLINE):
    endpoint = urlsplit(url)
    host = endpoint.hostname
    if host == "localhost":
        host = "127.0.0.1"
    try:
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if (not loopback or endpoint.scheme != "http" or endpoint.username is not None
            or endpoint.path != "/api/generate" or endpoint.query or endpoint.fragment):
        raise ValueError("Offline Ollama requires an HTTP loopback /api/generate endpoint")
    deadline = monotonic() + timeout
    conn = http.client.HTTPConnection(host, endpoint.port or 11434, timeout=timeout)
    watchdog = None
    try:
        conn.connect()
        sock = conn.sock
        remaining = max(0.001, deadline - monotonic())
        sock.settimeout(remaining)

        def interrupt():
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        watchdog = Timer(remaining, interrupt)
        watchdog.daemon = True
        watchdog.start()
        conn.request("POST", endpoint.path, json.dumps(payload),
                     {"Content-Type": "application/json", "Connection": "close"})
        response = conn.getresponse()
        if response.status != 200:
            raise OSError(f"Ollama returned HTTP {response.status}")
        body = bytearray()
        while not response.isclosed():
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("Ollama request deadline exceeded")
            sock.settimeout(remaining)
            chunk = response.read1(min(8192, MAX_RESPONSE + 1 - len(body)))
            if not chunk:
                break
            body.extend(chunk)
            if len(body) > MAX_RESPONSE:
                raise ValueError("Ollama response exceeded size limit")
        message = json.loads(body)
        if not isinstance(message, dict) or not isinstance(message.get("response"), str):
            raise ValueError("Invalid Ollama response")
        return ModelResponse(message["response"], message.get("done"), message.get("done_reason"))
    finally:
        if watchdog:
            watchdog.cancel()
        conn.close()

