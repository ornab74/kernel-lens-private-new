"""Local text-only inference through a llama.cpp Unix socket. No tools or server-side files."""
from argparse import ArgumentParser
import hashlib
import http.client
import json
from pathlib import Path
import socket
import time

ROOT = Path(__file__).resolve().parent
SEED = 135016
TEMPERATURES = (0.15, 0.25, 0.35, 0.45)
LIMIT = 3600


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


class Local(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        self.path = str(path)
        super().__init__("localhost", timeout=timeout)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def payload(text, previous=(), seed=SEED, temperature=TEMPERATURES[0], limit=LIMIT,
            *, constrained=False, reasoning=True, guide_file="guide.txt"):
    if not isinstance(text, str) or not text.strip() or len(text.encode()) > 8192 or "<|" in text:
        raise ValueError("provide a plain, nonempty request up to 8192 UTF-8 bytes")
    guide = (ROOT/guide_file).read_text()
    messages = [dict(role="system", content=guide), dict(role="user", content=text)]
    for answer, correction in previous:
        messages.extend((dict(role="assistant", content=answer), dict(role="user", content=correction)))
    data = dict(model="local", messages=messages, stream=False, temperature=temperature, seed=seed,
                max_tokens=limit, chat_template_kwargs=dict(enable_thinking=reasoning))
    if constrained:
        from constraint import grammar
        data["grammar"] = grammar()
    args = json.dumps(data, ensure_ascii=True, separators=(",", ":")).encode()
    info = dict(request=text, guide=digest(guide.encode()), constraint=digest(data.get("grammar", "").encode()),
                parameters={k: v for k, v in data.items() if k not in ("messages", "grammar")}, payload=digest(args))
    return info, args


def sample(text, path, previous=(), seed=SEED, temperature=TEMPERATURES[0], limit=LIMIT,
           timeout=1800, **options):
    info, args = payload(text, previous, seed, temperature, limit, **options)
    start = time.monotonic_ns()
    conn = Local(path, timeout)
    try:
        conn.request("POST", "/v1/chat/completions", body=args, headers={"Content-Type": "application/json"})
        response = conn.getresponse()
        raw = response.read(2**20)
        if response.status != 200:
            raise ValueError(f"local model returned HTTP {response.status}. Check its log and context size.")
        reply = json.loads(raw)
    finally:
        conn.close()
    elapsed = time.monotonic_ns()-start
    choice = reply["choices"][0]
    result = choice["message"].get("content") or ""
    if not isinstance(result, str) or len(result.encode()) > 48000 or "<think>" in result or "</think>" in result:
        raise ValueError("no compact answer")
    return dict(**info, text=result,
                engine=reply.get("model"), fingerprint=reply.get("system_fingerprint"),
                finish=choice["finish_reason"], elapsed_ns=elapsed, usage=reply["usage"],
                timings=reply.get("timings", {}))


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("socket", type=Path)
    cli.add_argument("request")
    cli.add_argument("--limit", type=int, default=LIMIT)
    args = cli.parse_args()
    print(json.dumps(sample(args.request, args.socket, limit=args.limit), indent=2))
