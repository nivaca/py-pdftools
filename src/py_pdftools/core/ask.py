"""Preguntar por el texto seleccionado a un modelo de lenguaje, como en el visor de Calibre: explicarlo,
traducirlo, resumirlo, o una pregunta propia, y seguir la conversación. Desactivado al principio; se usa un
servidor del propio computador (Ollama, LM Studio, llama.cpp), por su API compatible con la de OpenAI
(/v1/chat/completions y /v1/models). Nada sale del computador salvo que el usuario ponga otra dirección, y
entonces se le avisa. La respuesta llega por partes (stream), para leerla mientras se escribe."""

from __future__ import annotations

import ipaddress
import json
import socket
from collections.abc import Callable, Iterator
from urllib.parse import urlsplit

# (urllib.request is imported where a question is asked: it cost the start 8 ms, for something off at first)

from .interface import N_, tr

ADDRESSES = {"ollama": "http://localhost:11434/v1", "lmstudio": "http://localhost:1234/v1",
             "llamacpp": "http://localhost:8080/v1"}
TIMEOUT = 120  # seconds without a word from the server
LONGEST = 12_000  # characters of the selection sent at most

# (clave, nombre en el menú, instrucción); {language}: el idioma de la interfaz
ACTIONS = [
    ("explain", N_("Explain it"), "Explain the following passage clearly and briefly. If it uses technical terms, "
                                  "names or allusions, say what they are."),
    ("translate", N_("Translate it"), "Translate the following passage into {language}. Give only the "
                                      "translation."),
    ("summarise", N_("Summarise it"), "Summarise the following passage in a few sentences."),
    ("define", N_("Define the words"), "Say what the following word or phrase means here, as a dictionary would, "
                                       "and give its origin if it is useful."),
]
SYSTEM = ("You help someone reading a document, {title}. Answer in {language}, plainly and without padding. "
          "When you are not sure, say so.")
LANGUAGES = {"en": "English", "es": "Spanish"}


class AskError(Exception):
    pass


def is_local(address: str) -> bool:
    """Whether ADDRESS is on this computer (localhost, 127.x, ::1), so that nothing leaves it."""
    host = (urlsplit(address).hostname or "").strip("[]").lower()
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def language_name(code: str) -> str:
    return LANGUAGES.get(code.split("_")[0], code or "English")


def messages_for(action: str, text: str, title: str, language: str, question: str = "") -> list[dict]:
    """The messages of a first question: ACTION (a key of ACTIONS, or 'ask' with QUESTION) about TEXT."""
    text = " ".join(text.split())[:LONGEST]
    system = SYSTEM.format(title=title or "a PDF", language=language)
    if action == "ask":
        prompt = f"{question.strip()}\n\nThe passage:\n\n{text}"
    else:
        what = next(i for k, _, i in ACTIONS if k == action).format(language=language)
        prompt = f"{what}\n\n{text}"
    return [{"role": "system", "content": system}, {"role": "user", "content": prompt}]


def _request(address: str, path: str, body: dict | None = None) -> urllib.request.Request:
    import urllib.error
    import urllib.request

    url = address.rstrip("/") + path
    if not url.startswith(("http://", "https://")):
        raise AskError(tr("The address must start with http:// or https://"))
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    return urllib.request.Request(url, data=data, headers=headers, method="POST" if body is not None else "GET")


def _fail(e: Exception, address: str) -> AskError:
    import urllib.error
    import urllib.request

    if isinstance(e, urllib.error.HTTPError):
        try:
            detail = json.loads(e.read().decode("utf-8", "replace")).get("error", "")
            detail = detail.get("message", "") if isinstance(detail, dict) else str(detail)
        except (ValueError, AttributeError, OSError):
            detail = ""
        return AskError(tr("The server answered {code}: {detail}", code=e.code, detail=detail or e.reason))
    if isinstance(e, (urllib.error.URLError, ConnectionError, socket.timeout, TimeoutError)):
        return AskError(tr("No model server answers at {address} (is Ollama or LM Studio running?)",
                           address=address))
    return AskError(str(e))


def models(address: str) -> list[str]:
    """The models the server at ADDRESS offers."""
    import urllib.error
    import urllib.request

    try:
        with urllib.request.urlopen(_request(address, "/models"), timeout=10) as answer:
            found = json.loads(answer.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError) as e:
        raise _fail(e, address) from None
    return sorted(m.get("id", "") for m in found.get("data", []) if m.get("id"))


def stream(address: str, model: str, messages: list[dict], stop: Callable[[], bool] = lambda: False) -> Iterator[str]:
    """The answer of MODEL to MESSAGES, piece by piece, as the server writes it (STOP: whether to stop)."""
    import urllib.error
    import urllib.request

    if not model:
        raise AskError(tr("No model is chosen (Settings > Documents > Ask about the selection)"))
    request = _request(address, "/chat/completions", {"model": model, "messages": messages, "stream": True})
    try:
        answer = urllib.request.urlopen(request, timeout=TIMEOUT)
    except (OSError, urllib.error.URLError) as e:
        raise _fail(e, address) from None
    with answer:
        try:
            for raw in answer:
                if stop():
                    return
                line = raw.decode("utf-8", "replace").strip()
                # (cada parte: «data: {...}»; la última, «data: [DONE]»)
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    piece = json.loads(data)["choices"][0].get("delta", {}).get("content") or ""
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if piece:
                    yield piece
        except (OSError, socket.timeout) as e:
            raise _fail(e, address) from None
