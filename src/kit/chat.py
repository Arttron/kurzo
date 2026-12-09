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

GENERAL_PROMPT = (
    "Tu esi naudingas asistentas, veikiantis šiame kompiuteryje be interneto. "
    "Atsakyk vartotojo kalba, aiškiai ir glaustai. Jei nežinai, taip ir pasakyk."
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


def _lang_hint(question: str, lang: str | None) -> str:
    """Return the language hint suffix matching build_messages logic."""
    if re.search(r"[Ѐ-ӿ]", question):
        return "\n\nAtsakyk rusų kalba (отвечай на русском языке)."
    if lang == 'ru':
        return "\n\nAtsakyk rusų kalba (отвечай на русском языке)."
    if lang == 'en':
        return "\n\nAnswer in English."
    return ""


def _stream_ollama(
    messages: list[dict],
    model: str,
    url: str,
    timeout: float,
):
    """Internal: send *messages* to Ollama and yield content chunks."""
    endpoint = f"{url}/api/chat"

    body = {
        "model": model,
        "stream": True,
        "options": {"temperature": 0.2},
        "messages": messages,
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


def _stream(messages, model, url, timeout):
    """Use the configured provider unless the caller passed model/url explicitly."""
    from kit import providers
    try:
        cfg = providers.active('chat') if (model is None and url is None) else None
    except providers.ProviderError as exc:
        raise ChatError(str(exc)) from exc
    if cfg is None:
        yield from _stream_ollama(messages, model or chat_model(), url or get_settings().ollama_url, timeout)
        return
    try:
        yield from providers.stream_chat(cfg, messages, timeout=timeout)
    except providers.ProviderError as exc:
        raise ChatError(str(exc)) from exc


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

    yield from _stream(
        build_messages(question, excerpts, lang=lang), model, url, timeout
    )


def build_chat_messages(
    question: str,
    history: list[dict],
    excerpts: list[Excerpt] | None,
    lang: str | None = None,
) -> list[dict]:
    """Build messages for a chat turn (with or without knowledge base).

    When *excerpts* is None the general system prompt is used.
    When *excerpts* is given the KB system prompt is used.
    """
    if excerpts is None:
        msgs: list[dict] = [
            {"role": "system", "content": GENERAL_PROMPT},
        ]
        msgs.extend(history)
        msgs.append({"role": "user", "content": question + _lang_hint(question, lang)})
        return msgs

    # KB mode: use build_messages to construct the user message
    kb_user = build_messages(question, excerpts, lang)[1]
    msgs = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]
    msgs.extend(history)
    msgs.append(kb_user)
    return msgs


def stream_chat(
    question: str,
    history: list[dict],
    excerpts: list[Excerpt] | None = None,
    model: str | None = None,
    url: str | None = None,
    timeout: float = 300.0,
    lang: str | None = None,
):
    """Yield text pieces from Ollama for a chat conversation turn."""
    if excerpts is not None and len(excerpts) == 0:
        yield NO_ANSWER
        return

    yield from _stream(
        build_chat_messages(question, history, excerpts, lang=lang), model, url, timeout
    )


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
