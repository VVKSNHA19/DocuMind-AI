
import json
import os
from urllib.request import Request, build_opener, ProxyHandler
from urllib.parse import urlparse


def ollama_post(endpoint, payload):
    base = os.getenv(
        "DOCUMIND_OLLAMA_URL",
        "http://127.0.0.1:11434"
    ).rstrip("/")

    parsed = urlparse(base)
    if parsed.scheme != "http" or parsed.hostname not in {
        "127.0.0.1", "localhost", "host.docker.internal"
    }:
        raise ValueError("Only local Ollama hosts are permitted")

    request = Request(
        base + endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST"
    )

    opener = build_opener(ProxyHandler({}))
    with opener.open(request, timeout=180) as response:
        return json.loads(response.read())
