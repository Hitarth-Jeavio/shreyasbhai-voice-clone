"""Direct text-only Mini session. The key stays in the host's HTTP client."""

import asyncio
import os

import httpx

MODEL = "gpt-5.4-mini"
EFFORT = "none"
URL = "https://api.openai.com/v1/responses"


async def drain_tail(lines):
    """Release a completed HTTP/1.1 stream back to the pool, without waiting on a stalled peer."""
    try:
        async with asyncio.timeout(0.2):
            async for _ in lines:
                pass
        return True
    except (TimeoutError, httpx.HTTPError):
        return False


KEY_VAR = "OPENAI_API_KEY"


def load_key(model=MODEL, env=None):
    """Read the OpenAI key from the environment (.env is loaded by the host). Never echoed."""
    own = env is None
    env = os.environ if own else env
    key = (env.get(KEY_VAR) or "").strip()
    if not key:
        raise SystemExit(
            f"{KEY_VAR} is not set. Put it in .env (see .env.example) or export it, then start again."
        )
    if not key.isascii() or not key.isprintable() or " " in key or key.startswith("sk-or-"):
        raise SystemExit(f"{KEY_VAR} should be a direct OpenAI key.")
    if own:
        # The voice worker and LiveKit server are children of this process. Keep the key
        # in this process only.
        os.environ.pop(KEY_VAR, None)
    print(
        f"Paid OpenAI {model} session ({EFFORT} reasoning). One opening request, then up to two requests per turn."
    )
    print(
        "OpenAI receives persona, selected conversation text, turn metadata and a phone level label. Audio and cloning stay local."
    )
    print("Response storage off. Abuse monitoring logs may be retained up to 30 days.")
    print(f"Key read from {KEY_VAR}. Tell everyone before answering.")
    return key


def check_env_file(path=".env"):
    """Warn when the file holding the key can be read by other accounts."""
    try:
        mode = os.stat(path).st_mode
    except FileNotFoundError:
        return
    if mode & 0o077:
        print(f"Warning: {path} is readable by other users. Run: chmod 600 {path}", flush=True)


class Mini:
    def __init__(self, key, *, transport=None, model=MODEL):
        if model != MODEL:
            raise ValueError("Unsupported voice model")
        self.model = model
        self.client = httpx.AsyncClient(
            headers={"Authorization": "Bearer " + key},
            trust_env=False,
            follow_redirects=False,
            timeout=20,
            transport=transport,
            limits=httpx.Limits(max_connections=2, keepalive_expiry=90),
        )

    async def generate(self, model, messages):
        if model != self.model or messages[0]["role"] != "system":
            raise ValueError("Unexpected Mini configuration")
        turns = []
        for msg in messages[1:]:
            if msg["role"] not in ("user", "assistant") or not isinstance(msg["content"], str):
                raise ValueError("Expected plain conversation text")
            turns.append({"role": msg["role"], "content": msg["content"]})
        response = await self.client.post(
            URL,
            json={
                "model": model,
                "instructions": messages[0]["content"],
                "input": turns[-20:],
                "store": False,
                "reasoning": {"effort": EFFORT},
                "max_output_tokens": 384,
            },
        )
        response.raise_for_status()
        body = response.json()
        if not isinstance(body, dict) or body.get("status") != "completed":
            raise ValueError("Incomplete response")
        text = " ".join(
            part["text"]
            for item in body["output"]
            if item["type"] == "message"
            for part in item["content"]
            if part["type"] == "output_text"
        ).strip()
        if not text:
            raise ValueError("Empty response")
        return text
