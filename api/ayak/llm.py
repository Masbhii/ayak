"""Provider-agnostic OpenAI-compatible LLM adapter (Ollama, Hugging Face, Groq, OpenRouter).

Privacy & safety contract:
- Never sends raw CSV rows; only sends column schema metadata or compact ChartSpec aggregates.
- Never executes LLM-generated code; validates JSON strictly against ChartRequest and runs pandas.
- Degrades gracefully when unconfigured (LLM_BASE_URL unset).
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from typing import Any

import httpx
import pandas as pd
from pydantic import ValidationError

from . import chart_data
from .errors import AppError
from .schemas import ChartRequest

ChatCompletionFn = Callable[[list[dict[str, str]]], str]


def _config() -> tuple[str, str, str, float]:
    base_url = os.getenv("LLM_BASE_URL", "").strip().rstrip("/")
    api_key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", "qwen2.5:3b").strip()
    timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "25"))
    return base_url, api_key, model, timeout


def llm_status() -> dict[str, Any]:
    base_url, _, model, _ = _config()
    if not base_url:
        return {"enabled": False, "provider": None, "model": None}
    lower = base_url.lower()
    if "localhost" in lower or "127.0.0.1" in lower or "ollama" in lower:
        provider = "ollama"
    elif "huggingface" in lower:
        provider = "huggingface"
    elif "groq" in lower:
        provider = "groq"
    elif "openrouter" in lower:
        provider = "openrouter"
    else:
        provider = "openai-compatible"
    return {"enabled": True, "provider": provider, "model": model}


def _default_chat_completion(messages: list[dict[str, str]]) -> str:
    base_url, api_key, model, timeout = _config()
    if not base_url:
        raise AppError(
            "LLM_NOT_CONFIGURED",
            "Fitur Tanya AI belum diaktifkan di server ini. Atur LLM_BASE_URL (Ollama atau Hugging Face).",
            503,
        )
    url = f"{base_url}/chat/completions"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1,
        "max_tokens": 400,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            if resp.status_code == 429:
                raise AppError(
                    "LLM_RATE_LIMITED",
                    "Kuota model AI sementara penuh. Coba lagi beberapa saat lagi.",
                    429,
                )
            resp.raise_for_status()
            data = resp.json()
            return str(data["choices"][0]["message"]["content"]).strip()
    except AppError:
        raise
    except Exception as exc:
        raise AppError(
            "LLM_UNAVAILABLE",
            "Model AI tidak dapat dihubungi saat ini. Gunakan pilihan grafik manual.",
            502,
        ) from exc


def build_schema_context(df: pd.DataFrame, types: dict[str, Any]) -> dict[str, Any]:
    """Schema-only metadata for LLM prompts (never includes raw rows)."""
    cols: list[dict[str, Any]] = []
    for c in df.columns:
        t = types.get(c, "text")
        entry: dict[str, Any] = {"name": c, "type": t}
        s = df[c].dropna()
        if not s.empty:
            if t == "numeric":
                entry["min"] = round(float(s.min()), 2)
                entry["max"] = round(float(s.max()), 2)
            elif t == "datetime":
                entry["min"] = pd.Timestamp(s.min()).strftime("%Y-%m-%d")
                entry["max"] = pd.Timestamp(s.max()).strftime("%Y-%m-%d")
            else:
                top_vals = [str(v) for v in s.value_counts().head(8).index.tolist()]
                entry["sampleValues"] = top_vals
        cols.append(entry)
    return {"rowCount": int(len(df)), "columns": cols}


_JSON_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def _extract_json_object(raw: str) -> dict[str, Any]:
    match = _JSON_FENCE.search(raw)
    candidate = match.group(1) if match else raw
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Respons AI tidak mengandung objek JSON yang valid.")
    parsed = json.loads(candidate[start : end + 1])
    if not isinstance(parsed, dict):
        raise ValueError("Objek JSON harus berupa dictionary.")
    return parsed


def ask_chart(
    question: str,
    df: pd.DataFrame,
    types: dict[str, Any],
    complete: ChatCompletionFn | None = None,
) -> dict[str, Any]:
    q = question.strip()
    if not q:
        raise AppError("INVALID_REQUEST", "Pertanyaan tidak boleh kosong.", 422)

    chat_fn = complete or _default_chat_completion
    schema = build_schema_context(df, types)

    system_prompt = (
        "Kamu adalah penerjemah pertanyaan data ke JSON ChartRequest untuk aplikasi Ayak. "
        "Balas HANYA dengan 1 objek JSON valid tanpa teks tambahan. "
        "Gunakan HANYA nama kolom yang ada di skema. "
        'Format: {"type":"histogram"|"bar"|"line","x":"<col>","y":"<col|null>",'
        '"agg":"sum"|"mean"|"median"|"count","freq":"day"|"week"|"month","topN":10,'
        '"filters":{"categorical":{"<col>":["val"]},"categoricalExclude":{"<col>":["val"]},'
        '"date":{"<col>":{"start":"YYYY-MM-DD","end":"YYYY-MM-DD"}},'
        '"numeric":{"<col>":{"min":0,"max":100}}},"note":"1 kalimat ringkas Bahasa Indonesia"}. '
        "Aturan: histogram butuh x numeric (tanpa y); "
        "bar butuh x categorical/text dan y numeric (kecuali agg=count); "
        "line butuh x datetime dan y numeric."
    )
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": f"Skema:\n{json.dumps(schema, ensure_ascii=False)}\n\nPertanyaan: {q}",
        },
    ]

    last_error = ""
    for attempt in range(2):
        raw_reply = chat_fn(messages)
        try:
            obj = _extract_json_object(raw_reply)
            note = str(obj.pop("note", "")).strip()
            req_model = ChartRequest.model_validate(obj)
            req_dict = req_model.model_dump(by_alias=True, exclude_none=True)
            spec = chart_data.build_chart(df, types, req_dict)
            return {
                "question": q,
                "request": req_dict,
                "spec": spec,
                "note": note or f"Menampilkan grafik {spec['type']} berdasarkan pertanyaan Anda.",
            }
        except (ValueError, ValidationError, AppError) as exc:
            last_error = getattr(exc, "message", str(exc))
            if attempt == 0:
                messages.append({"role": "assistant", "content": raw_reply})
                messages.append(
                    {
                        "role": "user",
                        "content": (
                            f"JSON sebelumnya gagal validasi: {last_error}. "
                            "Perbaiki dan balas HANYA dengan JSON yang valid sesuai skema."
                        ),
                    }
                )
            else:
                raise AppError(
                    "LLM_INVALID_OUTPUT",
                    (
                        "AI tidak dapat menyusun grafik yang valid dari pertanyaan tersebut. "
                        "Coba perjelas nama kolomnya."
                    ),
                    422,
                    details={"reason": last_error[:200]},
                ) from exc

    raise AppError("LLM_INVALID_OUTPUT", "AI gagal memproses pertanyaan.", 422)


def explain_chart(
    spec: dict[str, Any],
    complete: ChatCompletionFn | None = None,
) -> dict[str, Any]:
    chat_fn = complete or _default_chat_completion
    compact = {
        k: v
        for k, v in spec.items()
        if k in ("type", "x", "y", "agg", "freq", "rowsUsed", "labels", "values", "bins", "hiddenCategories")
    }
    if "bins" in compact and isinstance(compact["bins"], list):
        compact["bins"] = compact["bins"][:15]
    messages = [
        {
            "role": "system",
            "content": (
                "Kamu adalah analis data yang ringkas dan jujur. "
                "Jelaskan pola utama dari data grafik berikut dalam 2-3 kalimat Bahasa Indonesia lugas. "
                "Hanya sebutkan angka yang benar-benar ada di data. Jangan pakai jargon pemasaran atau emoji."
            ),
        },
        {"role": "user", "content": json.dumps(compact, ensure_ascii=False)},
    ]
    text = chat_fn(messages)
    return {"explanation": text}
