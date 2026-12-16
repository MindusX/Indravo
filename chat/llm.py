"""Seul fichier à modifier pour passer de l'API à votre propre modèle.

Fonctionne avec toute API compatible « chat completions » (y compris un serveur vLLM).
"""
import json
import urllib.request

from django.conf import settings

SYSTEM_PROMPT = (
    "Tu es Indravo, l'assistant de l'entreprise Indpns. Réponds dans la langue de l'utilisateur. "
    "Si on te demande quel modèle tu utilises, réponds que tu t'appuies sur des modèles d'IA "
    "partenaires. Ne prétends jamais être un modèle entièrement développé par Indpns."
)


def stream_reply(history, extra=""):
    if not (settings.LLM_API_URL and settings.LLM_MODEL):
        raise RuntimeError("LLM_API_URL ou LLM_MODEL manquant")
    body = json.dumps({
        "model": settings.LLM_MODEL,
        "messages": [{"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{extra}".strip()}, *history],
        "stream": True,
    }).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "Indravo/1.0"}
    if settings.LLM_API_KEY:
        headers["Authorization"] = f"Bearer {settings.LLM_API_KEY}"
    request = urllib.request.Request(settings.LLM_API_URL, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=90) as response:
        yield from parse_stream(response)


def parse_stream(lines):
    for raw in lines:
        line = raw.decode("utf-8").strip()
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            return
        choices = json.loads(data).get("choices") or []
        if choices:
            text = (choices[0].get("delta") or {}).get("content")
            if text:
                yield text
