"""Shared structured Gemini transport."""
import json
from access import reserve

import requests
from monitoring import measure
from settings import setting


class GeminiError(Exception):
    """Safe to display without provider response details."""


def configured_model():
    return setting("GEMINI_MODEL") or "gemini-3.5-flash-lite"


def generate(instructions, payload, schema):
    key = setting("GEMINI_API_KEY")
    if not key:
        raise GeminiError("Set GEMINI_API_KEY in Streamlit Secrets or .env.")
    model = configured_model()
    body = {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(payload, ensure_ascii=False)}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema.model_json_schema(),
            "maxOutputTokens": 1800,
        },
    }
    operation = "Assessment" if "answers" in payload else "Feedback analysis"
    if len(body["contents"][0]["parts"][0]["text"]) > 24000:
        raise GeminiError("Input exceeds the request limit. Shorten the notes or feedback before retrying.")
    reserve("Gemini", GeminiError)
    with measure(model, operation) as event:
        return request(model, key, body, schema, event)


def request(model, key, body, schema, event):
    try:
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key}, json=body, timeout=35, allow_redirects=False,
        )
    except requests.RequestException:
        raise GeminiError("Could not reach Gemini. Check your connection and retry.") from None

    event["HTTP"] = response.status_code
    if response.status_code == 429:
        raise GeminiError("Gemini quota or rate limit reached. Check Google AI Studio limits before retrying.")
    if response.status_code in (401, 403):
        raise GeminiError("Gemini denied access. Check GEMINI_API_KEY and project permissions.")
    if response.status_code != 200:
        raise GeminiError(f"Gemini request failed (HTTP {response.status_code}). Check the key, model and input length or retry later.")
    try:
        data = response.json()
        usage = data.get("usageMetadata") or {}
        event["Input tokens"] = usage.get("promptTokenCount")
        event["Output tokens"] = usage.get("candidatesTokenCount")
        event["Model"] = data.get("modelVersion") or model
        candidate = data["candidates"][0]
        if candidate["finishReason"] != "STOP":
            raise GeminiError("Gemini returned an incomplete response. Review the entries and retry.")
        parts = candidate["content"]["parts"]
        text = "".join(part["text"] for part in parts if not part.get("thought"))
        result = schema.model_validate_json(text)
        if hasattr(result, "decisions"):
            event["Clarifications"] = sum(d.status == "uncertain" or d.issue != "none" for d in result.decisions)
        return result
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise GeminiError("Gemini returned no usable response. Check the model and retry.") from None
