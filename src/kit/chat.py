# src/kit/chat.py
"""Chat helpers for Ollama's /api/chat endpoint."""

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from kit.config import get_settings

DEFAULT_CHAT_MODEL = "qwen3:14b"


def chat_model() -> str:
    """Return the chat model name, read from KIT_CHAT_MODEL at call time."""
    raw = os.environ.get("KIT_CHAT_MODEL", "")
    stripped = raw.strip()
    return stripped or DEFAULT_CHAT_MODEL


SYSTEM_PROMPT = (
    "Tu esi dokumentų asistentas. Atsakyk klausimo kalba, trumpai (2–4 sakiniai), "
    "remdamasis TIK pateiktomis ištraukomis. Po kiekvieno teiginio nurodyk šaltinį "
    "kaip [1], [2]. Jei ištraukose atsakymo nėra, taip ir pasakyk."
)

NO_ANSWER = "Indeksuotuose dokumentuose atsakymo nerasta."


@dataclass(frozen=True)
class Excerpt:
    n: int
    source: str
    text: str


class ChatError(RuntimeError):
    """Raised when the chat service is unreachable or returns an error."""


def build_messages(question: str, excerpts: list[Excerpt], lang: str | None = None) -> list[dict]:
    """Build system + user messages from excerpts and a question."""
    user_content = (
        "Ištraukos:\n"
        + "\n".join(f"[{e.n}] {e.source}: {e.text}" for e in excerpts)
        + "\n\nKlausimas: "
        + question
    )
    if re.search(r"[Ѐ-ӿ]", question):
        user_content += "\n\nAtsakyk rusų kalba (отвечай на русском языке)."
    elif lang == 'ru':
        user_content += "\n\nAtsakyk rusų kalba (отвечай на русском языке)."
    elif lang == 'en':
        user_content += "\n\nAnswer in English."
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def stream_answer(
    question: str,
    excerpts: list[Excerpt],
    model: str | None = None,
    url: str | None = None,
    timeout: float = 300.0,
    lang: str | None = None,
):
    """Yield text pieces from Ollama's streaming chat endpoint."""
    if not excerpts:
        yield NO_ANSWER
        return

    model = model or chat_model()
    base = url or get_settings().ollama_url
    endpoint = f"{base}/api/chat"

    body = {
        "model": model,
        "stream": True,
        "options": {"temperature": 0.2},
        "messages": build_messages(question, excerpts, lang=lang),
    }

    if model.startswith("qwen3"):
        body["think"] = False

    payload = json.dumps(body).encode()
    req = urllib.request.Request(
        endpoint, data=payload, headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # type: ignore[arg-type]
            for raw_line in resp:
                line = raw_line.decode().strip()
                if not line:
                    continue
                obj = json.loads(line)
                if "error" in obj:
                    raise ChatError(obj["error"])
                content = obj.get("message", {}).get("content", "")
                if isinstance(content, str) and content:
                    yield content
                if obj.get("done") is True:
                    return
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ChatError(f"{endpoint}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ChatError(f"{endpoint}: bad response: {exc}") from exc


def _lt_number(value) -> str:
    """Format '1000.00' as '1 000,00' (Lithuanian style); pass other values through."""
    if value is None:
        return "—"
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        return str(value)
    sign = "-" if number < 0 else ""
    whole, _, frac = f"{abs(number):f}".partition(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    text = sign + " ".join(groups)
    return text + ("," + frac if frac else "")


def discrepancy_excerpts(run: dict, start: int = 1) -> list[Excerpt]:
    """Build excerpts from a reconciliation run's discrepancies.

    *run* is the dict returned by ``kit.service.run_reconciliation``
    (keys ``results`` → list of result dicts with ``discrepancies``).
    """
    excerpts: list[Excerpt] = []
    n = start
    for r in run.get("results", []):
        for d in r.get("discrepancies", []):
            if d.get("expected_source"):
                excerpts.append(
                    Excerpt(n, d["expected_source"], f"{d['line']}: {_lt_number(d['expected'])}")
                )
                n += 1
            if d.get("actual_source"):
                excerpts.append(
                    Excerpt(n, d["actual_source"], f"{d['line']}: {_lt_number(d['actual'])}")
                )
                n += 1
            excerpts.append(
                Excerpt(
                    n,
                    f"Suderinimas · {r['order_no']}",
                    (
                        f"{d['kind']}, eilutė '{d['line']}': "
                        f"tikėtina {_lt_number(d['expected'])}, faktiška {_lt_number(d['actual'])}, "
                        f"skirtumas {_lt_number(d['difference'])}"
                    ),
                )
            )
            n += 1
    return excerpts
