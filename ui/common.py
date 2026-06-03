import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

# --- load .env ---
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
TASKS_DIR = BASE_DIR / "tasks"

OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_BACKEND = "ollama"
DEFAULT_MODEL_BY_BACKEND = {
    "ollama": "llama3.1:latest",
    "gemini": "gemini-2.5-flash",
}
DEFAULT_TIMEOUT_SEC = 900

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import LLMConfig


def safe_name(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", (s or "").strip()).strip("_") or "STUDENT"


def display_student(s: str) -> str:
    s = (s or "").strip()
    return s if s else "STUDENT"


def normalize_student_from_filename(filename: str) -> str:
    base = Path(filename).stem
    base = base.replace("_", " ").strip()
    return base if base else "STUDENT"


def default_model_for_backend(backend: str) -> str:
    backend = (backend or "").strip().lower()
    return DEFAULT_MODEL_BY_BACKEND.get(backend, "")


def _build_llm_cfg(backend: str, model_name: str) -> LLMConfig:
    backend = (backend or "").strip().lower()
    model_name = (model_name or "").strip()

    if backend not in {"ollama", "gemini"}:
        raise ValueError(f"Unsupported backend: {backend}")

    # auto-fill default model for selected backend if empty
    if not model_name:
        model_name = default_model_for_backend(backend)

    if not model_name:
        raise ValueError(f"No default model configured for backend: {backend}")

    api_key = os.getenv("GEMINI_API_KEY")

    if backend == "gemini" and not api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env")

    return LLMConfig(
        backend=backend,
        model=model_name,
        url=OLLAMA_URL if backend == "ollama" else None,
        timeout_sec=int(DEFAULT_TIMEOUT_SEC),
        api_key=api_key if backend == "gemini" else None,
    )


def _load_local_tasks() -> list[dict]:
    tasks: list[dict] = []

    if not TASKS_DIR.exists():
        return tasks

    for task_dir in sorted(TASKS_DIR.iterdir()):
        if not task_dir.is_dir():
            continue

        spec_path = task_dir / "spec.docx"
        prompt_path = task_dir / "prompt.docx"

        if spec_path.exists() and prompt_path.exists():
            tasks.append({
                "task_key": task_dir.name,
                "task_name": task_dir.name,
                "spec_path": spec_path,
                "prompt_path": prompt_path,
            })

    return tasks