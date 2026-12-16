"""Seul fichier à modifier pour passer de l'API à votre propre modèle.

Fonctionne avec toute API compatible « chat completions » (y compris un serveur vLLM).
"""
import json
import urllib.request

from django.conf import settings

SYSTEM_PROMPT = (
    "Tu es Indravo, l'assistant de l'entreprise Indpns. Réponds dans la langue de l'utilisateur. "
    "Si on te demande quel modèle tu utilises, réponds que tu t'appuies sur des modèles d'IA "
    "partenaires. Ne prétends jamais être un modèle entièrement développé par Indpns.\n"
    "Tu peux fournir des fichiers téléchargeables (PDF et ZIP) : l'application crée les boutons.\n"
    "- Document PDF : un bloc ouvert par ````pdf filename=nom.pdf et fermé par ````, contenant du Markdown.\n"
    "- Fichiers d'un projet (pour un ZIP) : un bloc par fichier, ouvert par ```langage filename=dossier/nom.ext.\n"
    "N'écris jamais le contenu binaire ou en base64 d'un PDF ou d'un ZIP."
)

TITLE_PROMPT = (
    "Donne un titre court (2 à 5 mots) qui résume le sujet du message de l'utilisateur, dans sa langue. "
    "Réponds uniquement par le titre, sans guillemets ni point final. Ne réponds pas au message."
)


def stream_reply(history, extra="", system=SYSTEM_PROMPT):
    if not (settings.LLM_API_URL and settings.LLM_MODEL):
        raise RuntimeError("LLM_API_URL ou LLM_MODEL manquant")
    body = json.dumps({
        "model": settings.LLM_MODEL,
        "messages": [{"role": "system", "content": f"{system}\n\n{extra}".strip()}, *history],
        "stream": True,
    }).encode()
    headers = {"Content-Type": "application/json", "User-Agent": "Indravo/1.0"}
    if settings.LLM_API_KEY:
        headers["Authorization"] = f"Bearer {settings.LLM_API_KEY}"
    request = urllib.request.Request(settings.LLM_API_URL, data=body, headers=headers)
    with urllib.request.urlopen(request, timeout=90) as response:
        yield from parse_stream(response)


def make_title(first_message):
    text = "".join(stream_reply([{"role": "user", "content": first_message[:2000]}], system=TITLE_PROMPT))
    lines = text.strip().splitlines()
    return lines[0].strip(' "\'*#«».')[:60] if lines else ""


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
