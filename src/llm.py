from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import requests

from .config import LLMConfig


_LLAMA_CPP_CACHE: Dict[Tuple[str, int, int, int, bool], Any] = {}


def _safe_write_text(path: Path, text: str) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text or "", encoding="utf-8", errors="ignore")
    except Exception:
        pass


def _safe_write_json(path: Path, obj: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(obj, indent=2, ensure_ascii=False),
            encoding="utf-8",
            errors="ignore",
        )
    except Exception:
        pass


def _ollama_chat(
    system: str,
    user: str,
    cfg: LLMConfig,
    force_json: bool = False,
    *,
    num_predict: int = 2048,
) -> Tuple[str, Dict[str, Any]]:
    url = f"{cfg.url.rstrip('/')}/api/chat"

    payload = {
        "model": cfg.model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "options": {
            "temperature": float(cfg.temperature),
            "seed": int(cfg.seed),
            "num_predict": int(num_predict),
        },
    }

    if force_json:
        payload["format"] = "json"

    t0 = time.time()
    try:
        r = requests.post(url, json=payload, timeout=cfg.timeout_sec)
    except requests.RequestException as e:
        raise RuntimeError(f"Failed to reach Ollama at {url}: {e}") from e
    t1 = time.time()

    if not r.ok:
        body = (r.text or "").strip()
        if len(body) > 2000:
            body = body[:2000] + " ...[truncated]"
        raise RuntimeError(f"Ollama error {r.status_code} from {url}: {body}")

    data = r.json()

    text = ""
    msg = data.get("message")
    if isinstance(msg, dict) and isinstance(msg.get("content"), str):
        text = msg["content"]
    elif isinstance(data.get("response"), str):
        text = data["response"]

    meta = {
        "backend": "ollama",
        "host": cfg.url,
        "model": cfg.model,
        "force_json": bool(force_json),
        "num_predict": int(num_predict),
        "temperature": float(cfg.temperature),
        "seed": int(cfg.seed),
        "elapsed_sec": round(t1 - t0, 4),
    }

    return text, meta


def _gemini_chat(
    system: str,
    user: str,
    cfg: LLMConfig,
    force_json: bool = False,
    *,
    num_predict: int = 4096,
) -> Tuple[str, Dict[str, Any]]:
    if not cfg.api_key:
        raise ValueError("LLMConfig.api_key is required when backend='gemini'.")

    model = (cfg.model or "").strip() or "gemini-2.5-flash"
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={cfg.api_key}"
    )

    guard = "Respond with final answer only. Do not output hidden reasoning."
    sys_final = ((system or "").strip() + "\n\n" + guard).strip()

    if force_json:
        sys_final += (
            "\n\nReturn ONLY valid JSON."
            "\nDo not use markdown."
            "\nDo not use code fences."
            "\nDo not include explanations before or after the JSON."
        )

    payload = {
        "systemInstruction": {
            "parts": [{"text": sys_final}]
        },
        "contents": [
            {
                "role": "user",
                "parts": [{"text": user}],
            }
        ],
        "generationConfig": {
            "temperature": float(cfg.temperature),
            "maxOutputTokens": int(num_predict),
        },
    }

    t0 = time.time()
    try:
        r = requests.post(url, json=payload, timeout=cfg.timeout_sec)
    except requests.RequestException as e:
        raise RuntimeError(f"Failed to reach Gemini API: {e}") from e
    t1 = time.time()

    if not r.ok:
        body = (r.text or "").strip()
        if len(body) > 2000:
            body = body[:2000] + " ...[truncated]"
        raise RuntimeError(f"Gemini error {r.status_code}: {body}")

    data = r.json()

    text = ""
    candidates = data.get("candidates") or []
    if candidates:
        content = (candidates[0] or {}).get("content") or {}
        parts = content.get("parts") or []
        texts = []
        for part in parts:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                texts.append(part["text"])
        text = "\n".join(texts).strip()

    meta = {
        "backend": "gemini",
        "model": model,
        "force_json": bool(force_json),
        "num_predict": int(num_predict),
        "temperature": float(cfg.temperature),
        "elapsed_sec": round(t1 - t0, 4),
    }

    return text, meta


def _llama_cpp_chat(
    system: str,
    user: str,
    cfg: LLMConfig,
    force_json: bool = False,
    *,
    num_predict: int = 2048,
) -> Tuple[str, Dict[str, Any]]:
    if not cfg.model_path:
        raise ValueError("LLMConfig.model_path is required when backend='llama_cpp'.")

    model_path = Path(cfg.model_path).expanduser()
    if not model_path.exists():
        raise FileNotFoundError(f"llama_cpp model file not found: {model_path}")

    try:
        from llama_cpp import Llama
    except ImportError as e:
        raise RuntimeError(
            "backend='llama_cpp' requires llama-cpp-python. "
            "Install it in the active environment before running the HPC/CLI workflow."
        ) from e

    key = (
        str(model_path.resolve()),
        int(cfg.n_ctx),
        int(cfg.n_gpu_layers),
        int(cfg.n_threads),
        bool(cfg.use_mlock),
    )

    llm = _LLAMA_CPP_CACHE.get(key)
    if llm is None:
        llm = Llama(
            model_path=str(model_path),
            n_ctx=int(cfg.n_ctx),
            n_gpu_layers=int(cfg.n_gpu_layers),
            n_threads=int(cfg.n_threads),
            use_mlock=bool(cfg.use_mlock),
            verbose=False,
        )
        _LLAMA_CPP_CACHE[key] = llm

    sys_final = (system or "").strip()
    if force_json:
        sys_final = (
            sys_final
            + "\n\nReturn ONLY valid JSON. Do not use markdown or code fences."
        ).strip()

    t0 = time.time()
    out = llm.create_chat_completion(
        messages=[
            {"role": "system", "content": sys_final},
            {"role": "user", "content": user},
        ],
        temperature=float(cfg.temperature),
        max_tokens=int(num_predict),
    )
    t1 = time.time()

    text = ""
    choices = out.get("choices") if isinstance(out, dict) else None
    if choices:
        msg = (choices[0] or {}).get("message") or {}
        if isinstance(msg.get("content"), str):
            text = msg["content"]
        elif isinstance((choices[0] or {}).get("text"), str):
            text = choices[0]["text"]

    meta = {
        "backend": "llama_cpp",
        "model_path": str(model_path),
        "force_json": bool(force_json),
        "num_predict": int(num_predict),
        "temperature": float(cfg.temperature),
        "n_ctx": int(cfg.n_ctx),
        "n_gpu_layers": int(cfg.n_gpu_layers),
        "n_threads": int(cfg.n_threads),
        "use_mlock": bool(cfg.use_mlock),
        "elapsed_sec": round(t1 - t0, 4),
    }

    return text, meta


def chat(
    system: str,
    user: str,
    cfg: LLMConfig,
    force_json: bool = False,
    *,
    num_predict: Optional[int] = None,
    debug_dir: Optional[Path] = None,
) -> str:
    backend = (cfg.backend or "").lower()

    if num_predict is None:
        if backend == "gemini":
            num_predict = 4096
        else:
            num_predict = 4096 if force_json else 2048

    if backend == "ollama":
        txt, meta = _ollama_chat(
            system=system,
            user=user,
            cfg=cfg,
            force_json=force_json,
            num_predict=int(num_predict),
        )

    elif backend == "gemini":
        txt, meta = _gemini_chat(
            system=system,
            user=user,
            cfg=cfg,
            force_json=force_json,
            num_predict=int(num_predict),
        )

    elif backend == "llama_cpp":
        txt, meta = _llama_cpp_chat(
            system=system,
            user=user,
            cfg=cfg,
            force_json=force_json,
            num_predict=int(num_predict),
        )

    else:
        raise ValueError(f"Unsupported backend: {cfg.backend}")

    if debug_dir is not None:
        raw_name = "debug_llm_json_raw.txt" if force_json else "debug_llm_raw.txt"
        meta_name = "debug_llm_json_meta.json" if force_json else "debug_llm_meta.json"
        _safe_write_text(debug_dir / raw_name, txt)
        _safe_write_json(debug_dir / meta_name, meta)

    return txt
