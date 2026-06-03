import sys
import re
import io
import os
import json
import html
import subprocess
from pathlib import Path
from datetime import datetime
import zipfile
import time

import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

# --- load .env ---
load_dotenv()

# --- page config ---
st.set_page_config(
    page_title="TestMap",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- make repo root importable ---
BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.config import LLMConfig
from src.mapper import run_mapping


# ---------- Paths ----------
UI_DIR = Path(__file__).resolve().parent
TASKS_DIR = BASE_DIR / "tasks"
STUDENTS_DIR = BASE_DIR / "students"
OUT_BASE = BASE_DIR / "out_ui"

# ---------- Default LLM settings ----------
OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_BACKEND = "ollama"
DEFAULT_MODEL_BY_BACKEND = {
    "ollama": "llama3.1:latest",
    "gemini": "gemini-2.5-flash",
}
DEFAULT_TIMEOUT_SEC = 900

PROCESSING_MODE_LABELS = {
    "Single": "Single (one student)",
    "Batch": "Batch (several students)",
}


# ---------- Styling ----------
def apply_ui_fixes() -> None:
    st.markdown(
        """
        <style>
        /* collapsed sidebar control */
        [data-testid="collapsedControl"] {
            position: relative;
            overflow: visible !important;
        }

        /* make collapsed icon bigger */
        [data-testid="collapsedControl"] svg {
            width: 28px !important;
            height: 28px !important;
        }

        /* show only this text when sidebar is collapsed */
        [data-testid="collapsedControl"]::after {
            content: " Show menu";
            font-size: 15px;
            font-weight: 600;
            color: #374151;
            margin-left: 8px;
            white-space: nowrap;
            position: relative;
            top: -1px;
        }

        /* expanded sidebar button: bigger icon, no text */
        [data-testid="stSidebarCollapseButton"] {
            position: relative;
            overflow: visible !important;
        }

        [data-testid="stSidebarCollapseButton"] svg {
            width: 24px !important;
            height: 24px !important;
        }

        [data-testid="stSidebarCollapseButton"]::after {
            content: "";
        }

        [data-testid="stSidebarNav"] {
            display: none;
        }

        /* small visual cleanup */
        .section-note {
            color: #4b5563;
            font-size: 0.95rem;
            margin-top: -0.35rem;
            margin-bottom: 0.65rem;
        }

        .section-shell {
            margin-bottom: 1rem;
            padding: 0.95rem 1rem;
            border: 1px solid #dbe4dc;
            border-radius: 18px;
            background:
                radial-gradient(circle at top right, rgba(64, 115, 84, 0.07), transparent 34%),
                linear-gradient(180deg, #f8fbf8 0%, #ffffff 78%);
        }

        .section-shell-muted {
            border-color: #e5e7eb;
            background:
                radial-gradient(circle at top right, rgba(148, 163, 184, 0.10), transparent 34%),
                linear-gradient(180deg, #fafaf9 0%, #ffffff 82%);
        }

        .section-shell-action {
            border-color: #bfdcc7;
            background:
                radial-gradient(circle at top right, rgba(64, 115, 84, 0.12), transparent 36%),
                linear-gradient(180deg, #f3fbf5 0%, #ffffff 82%);
        }

        .section-header-row {
            display: flex;
            align-items: flex-start;
            gap: 0.85rem;
            margin-bottom: 0.8rem;
        }

        .section-badge {
            width: 2rem;
            height: 2rem;
            min-width: 2rem;
            border-radius: 999px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            background: #1f2937;
            color: #ffffff;
            font-size: 0.92rem;
            font-weight: 700;
            letter-spacing: 0.01em;
            box-shadow: 0 10px 20px rgba(15, 23, 42, 0.10);
        }

        .section-shell-muted .section-badge {
            background: #6b7280;
        }

        .section-shell-action .section-badge {
            background: #407354;
        }

        .section-title {
            color: #111827;
            font-size: 1.12rem;
            font-weight: 700;
            line-height: 1.2;
            margin-bottom: 0.2rem;
        }

        .section-description {
            color: #4b5563;
            font-size: 0.95rem;
            line-height: 1.45;
            margin: 0;
        }

        .sidebar-label-with-help {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            color: #374151;
            font-size: 0.95rem;
            font-weight: 600;
            margin-bottom: 0.35rem;
        }

        .sidebar-help-icon {
            position: relative;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            width: 1.2rem;
            height: 1.2rem;
            border: 1.5px solid #ff4b4b;
            border-radius: 999px;
            color: #ff4b4b;
            font-size: 0.8rem;
            font-weight: 700;
            line-height: 1;
            cursor: help;
        }

        .sidebar-help-icon::after {
            content: attr(data-tooltip);
            position: absolute;
            left: 0;
            top: calc(100% + 10px);
            transform: none;
            min-width: 240px;
            max-width: 280px;
            background: #ffffff;
            color: #111827;
            border: 1px solid #d1d5db;
            border-radius: 12px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.15);
            padding: 0.75rem 0.95rem;
            font-size: 0.88rem;
            font-weight: 500;
            line-height: 1.45;
            white-space: normal;
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.16s ease;
            z-index: 9999;
        }

        .sidebar-help-icon:hover::after {
            opacity: 1;
            visibility: visible;
        }

        /* warning dialog styling */
        div[role="dialog"] h1,
        div[role="dialog"] h2,
        div[role="dialog"] h3 {
            color: #ff4b4b;
        }

        .workflow-dialog-divider {
            height: 4px;
            background: #ff4b4b;
            border-radius: 999px;
            margin: -0.1rem 0 1.15rem 0;
        }

        .workflow-dialog-message {
            margin: 0.15rem 0 1.1rem 0;
            line-height: 1.55;
            text-align: center;
        }

        div[role="dialog"] button {
            cursor: pointer;
            transition: background-color 0.16s ease, border-color 0.16s ease, color 0.16s ease;
        }

        div[role="dialog"] button[kind="primary"] {
            background-color: #ff4b4b;
            border-color: #ff4b4b;
            color: #ffffff;
        }

        div[role="dialog"] button[kind="primary"]:hover {
            background-color: #c93636;
            border-color: #c93636;
        }

        div[role="dialog"] button[kind="secondary"]:hover {
            background-color: #e5e7eb;
            border-color: #9ca3af;
            color: #1f2937;
        }

        div[role="dialog"] button[aria-label="Close"] {
            cursor: pointer;
        }

        div[role="dialog"] button[aria-label="Close"]:hover {
            background-color: rgba(255, 75, 75, 0.12);
            color: #c93636;
        }

        /* make Streamlit media toolbars larger and easier to read */
        button[aria-label="View fullscreen"],
        button[aria-label="Download image"],
        button[aria-label="Zoom in"],
        button[aria-label="Zoom out"],
        button[aria-label="Next"],
        button[aria-label="Previous"] {
            width: 2.85rem !important;
            height: 2.85rem !important;
            min-width: 2.85rem !important;
            min-height: 2.85rem !important;
            border-radius: 999px !important;
            background: rgba(255, 255, 255, 0.96) !important;
            border: 1px solid rgba(209, 213, 219, 0.95) !important;
            box-shadow: 0 6px 18px rgba(15, 23, 42, 0.16) !important;
        }

        button[aria-label="View fullscreen"] svg,
        button[aria-label="Download image"] svg,
        button[aria-label="Zoom in"] svg,
        button[aria-label="Zoom out"] svg,
        button[aria-label="Next"] svg,
        button[aria-label="Previous"] svg {
            width: 1.35rem !important;
            height: 1.35rem !important;
            color: #374151 !important;
            stroke-width: 2.2 !important;
        }

        button[aria-label="View fullscreen"]:hover,
        button[aria-label="Download image"]:hover,
        button[aria-label="Zoom in"]:hover,
        button[aria-label="Zoom out"]:hover,
        button[aria-label="Next"]:hover,
        button[aria-label="Previous"]:hover {
            background: #ffffff !important;
            border-color: #ff4b4b !important;
            box-shadow: 0 8px 24px rgba(255, 75, 75, 0.18) !important;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


apply_ui_fixes()

if "last_single_result" not in st.session_state:
    st.session_state.last_single_result = None

if "pending_app_settings" not in st.session_state:
    st.session_state.pending_app_settings = None

if "app_settings_epoch" not in st.session_state:
    st.session_state.app_settings_epoch = 0

if "sync_app_setting_drafts" not in st.session_state:
    st.session_state.sync_app_setting_drafts = False

if "sidebar_opened_once" not in st.session_state:
    st.session_state.sidebar_opened_once = False

if "single_job" not in st.session_state:
    st.session_state.single_job = None

if "single_job_error" not in st.session_state:
    st.session_state.single_job_error = None

if "single_job_notice" not in st.session_state:
    st.session_state.single_job_notice = None

if "pending_single_job_request" not in st.session_state:
    st.session_state.pending_single_job_request = None

if "pending_page_switch" not in st.session_state:
    st.session_state.pending_page_switch = None

# ---------- Helpers ----------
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


def iter_zip_student_docs(uploaded_zip) -> list[tuple[str, bytes, str]]:
    """
    Expects ZIP like:
      STUDENT_FOLDER_1/random.docx
      STUDENT_FOLDER_1/other.pdf
      STUDENT_FOLDER_2/something.docx

    Returns list of (student_name, file_bytes, original_filename)
    """
    z = zipfile.ZipFile(io.BytesIO(uploaded_zip.getvalue()))
    items: list[tuple[str, bytes, str]] = []

    for info in z.infolist():
        if info.is_dir():
            continue

        if info.filename.startswith("__MACOSX/"):
            continue
        if Path(info.filename).name.startswith("._"):
            continue

        parts = Path(info.filename).parts
        if len(parts) < 2:
            continue

        student_folder = parts[0]
        if student_folder == "__MACOSX":
            continue

        fname = parts[-1]
        if Path(fname).name.startswith("._"):
            continue

        ext = Path(fname).suffix.lower()
        if ext not in [".docx", ".pdf", ".txt"]:
            continue

        student_name = student_folder.replace("_", " ").strip() or "STUDENT"
        content = z.read(info.filename)
        items.append((student_name, content, fname))

    return items


def _validate_common(
    use_default_spec: bool,
    use_default_prompt: bool,
    spec_up,
    prompt_up,
) -> None:
    if (not use_default_spec) and (spec_up is None):
        st.error("Please upload a specification file, or keep the default specification enabled.")
        st.stop()

    if (not use_default_prompt) and (prompt_up is None):
        st.error("Please upload a prompt file, or keep the default prompt enabled.")
        st.stop()


def _resolve_spec_prompt(
    run_out: Path,
    spec_default: Path,
    prompt_default: Path,
    use_default_spec: bool,
    use_default_prompt: bool,
    spec_up,
    prompt_up,
) -> tuple[Path, Path]:
    uploads_dir = run_out / "_uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)

    if use_default_spec:
        spec_path = spec_default
    else:
        spec_path = uploads_dir / "spec.docx"
        spec_path.write_bytes(spec_up.getvalue())

    if use_default_prompt:
        prompt_path = prompt_default
    else:
        prompt_path = uploads_dir / "prompt.docx"
        prompt_path.write_bytes(prompt_up.getvalue())

    return spec_path, prompt_path


def _save_student_bytes(student_name: str, file_bytes: bytes, original_name: str, ts: str) -> Path:
    STUDENTS_DIR.mkdir(parents=True, exist_ok=True)
    safe_student = safe_name(student_name)
    in_path = STUDENTS_DIR / f"{safe_student}_{ts}_{safe_name(original_name)}"
    in_path.write_bytes(file_bytes)
    return in_path


def _build_llm_cfg(backend: str, model_name: str) -> LLMConfig:
    backend = (backend or "").strip().lower()
    model_name = (model_name or "").strip()

    if backend not in {"ollama", "gemini"}:
        raise ValueError(f"Unsupported backend: {backend}")

    if not model_name:
        raise ValueError("Model name is required.")

    api_key = os.getenv("GEMINI_API_KEY")

    if backend == "gemini" and not api_key:
        raise ValueError("GEMINI_API_KEY is missing in .env")

    return LLMConfig(
        backend=backend,
        model=model_name,
        url=OLLAMA_URL,
        timeout_sec=int(DEFAULT_TIMEOUT_SEC),
        api_key=api_key,
    )


def ensure_sidebar_open_once() -> None:
    if st.session_state.sidebar_opened_once:
        return

    components.html(
        """
        <script>
        const doc = window.parent.document;
        const collapsed = doc.querySelector('[data-testid="collapsedControl"]');
        if (collapsed) {
            collapsed.click();
        }
        </script>
        """,
        height=0,
        width=0,
    )
    st.session_state.sidebar_opened_once = True


def describe_processing_mode(mode: str) -> str:
    return PROCESSING_MODE_LABELS.get(mode, mode)


def inject_sidebar_nav_metadata() -> None:
    components.html(
        """
        <script>
        const applySidebarNavMetadata = () => {
            const doc = window.parent.document;
            const nav = doc.querySelector('[data-testid="stSidebarNav"]');
            if (!nav) {
                return false;
            }

            const tooltipByLabel = {
                analysis: "Generate requirement mappings for one student or several students.",
                evaluation: "Compare an LLM-generated mapping against a manually evaluated reference mapping."
            };

            const labelForLink = (link) => {
                const labelNode = link.querySelector("span");
                if (!labelNode) {
                    return "";
                }

                const rawLabel = (labelNode.textContent || "").trim().toLowerCase();
                if (rawLabel === "app" || rawLabel === "testmap") {
                    return "analysis";
                }
                if (rawLabel.includes("analysis")) {
                    return "analysis";
                }
                if (rawLabel.includes("evaluation")) {
                    return "evaluation";
                }
                return "";
            };

            const links = nav.querySelectorAll("a");
            links.forEach((link) => {
                const labelNode = link.querySelector("span");
                if (!labelNode) {
                    return;
                }

                const rawLabel = (labelNode.textContent || "").trim();
                const normalized = rawLabel.toLowerCase();

                if (normalized === "app" || normalized === "testmap") {
                    labelNode.textContent = "Analysis";
                    link.title = tooltipByLabel.analysis;
                    link.setAttribute("aria-label", "Analysis");
                } else if (normalized === "analysis") {
                    link.title = tooltipByLabel.analysis;
                    link.setAttribute("aria-label", "Analysis");
                } else if (normalized.includes("evaluation")) {
                    link.title = tooltipByLabel.evaluation;
                    link.setAttribute("aria-label", "Evaluation");
                }

            });

            return true;
        };

        if (!applySidebarNavMetadata()) {
            let attempts = 0;
            const interval = setInterval(() => {
                attempts += 1;
                if (applySidebarNavMetadata() || attempts > 20) {
                    clearInterval(interval);
                }
            }, 250);
        }
        </script>
        """,
        height=0,
        width=0,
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


def _run_one(
    student_name: str,
    file_bytes: bytes,
    original_name: str,
    run_out: Path,
    spec_default: Path,
    prompt_default: Path,
    use_default_spec: bool,
    use_default_prompt: bool,
    spec_up,
    prompt_up,
    llm_cfg: LLMConfig,
) -> dict:
    OUT_BASE.mkdir(parents=True, exist_ok=True)
    run_out.mkdir(parents=True, exist_ok=True)

    ts = run_out.name
    in_path = _save_student_bytes(student_name, file_bytes, original_name, ts)

    spec_path, prompt_path = _resolve_spec_prompt(
        run_out,
        spec_default,
        prompt_default,
        use_default_spec,
        use_default_prompt,
        spec_up,
        prompt_up,
    )

    try:
        result, out_docx, out_xlsx = run_mapping(
            student=student_name,
            student_file=in_path,
            spec_path=spec_path,
            prompt_path=prompt_path,
            out_dir=run_out,
            llm_cfg=llm_cfg,
        )
        return {
            "ok": True,
            "student": student_name,
            "safe_student": safe_name(student_name),
            "run_out": run_out,
            "docx": out_docx,
            "xlsx": out_xlsx,
            "result": result,
            "error": "",
        }
    except Exception as e:
        return {
            "ok": False,
            "student": student_name,
            "safe_student": safe_name(student_name),
            "run_out": run_out,
            "docx": None,
            "xlsx": None,
            "result": None,
            "error": repr(e),
        }


def start_single_job(
    *,
    selected_task: dict,
    task_key: str,
    use_default_spec: bool,
    use_default_prompt: bool,
    backend: str,
    model_name: str,
) -> None:
    epoch = st.session_state.app_settings_epoch
    student = st.session_state.get(f"student_name_{epoch}", "")
    uploaded = st.session_state.get(f"single_upload_{epoch}")
    spec_up = st.session_state.get(f"specu_{epoch}")
    prompt_up = st.session_state.get(f"promptu_{epoch}")
    student_name = (student or "").strip()

    st.session_state.single_job_error = None
    st.session_state.single_job_notice = None

    if not student_name:
        st.session_state.single_job_error = {
            "user_message": "Please enter the student name.",
            "technical_error": "",
            "elapsed": None,
            "run_out": None,
        }
        st.rerun()
        return

    if uploaded is None:
        st.session_state.single_job_error = {
            "user_message": "Please upload a student file.",
            "technical_error": "",
            "elapsed": None,
            "run_out": None,
        }
        st.rerun()
        return

    if (not use_default_spec) and (spec_up is None):
        st.session_state.single_job_error = {
            "user_message": "Please upload a specification file, or keep the default specification enabled.",
            "technical_error": "",
            "elapsed": None,
            "run_out": None,
        }
        st.rerun()
        return

    if (not use_default_prompt) and (prompt_up is None):
        st.session_state.single_job_error = {
            "user_message": "Please upload a prompt file, or keep the default prompt enabled.",
            "technical_error": "",
            "elapsed": None,
            "run_out": None,
        }
        st.rerun()
        return

    try:
        llm_cfg = _build_llm_cfg(backend=backend, model_name=model_name)
    except Exception as e:
        st.session_state.single_job_error = {
            "user_message": "The processing settings are incomplete or invalid.",
            "technical_error": str(e),
            "elapsed": None,
            "run_out": None,
        }
        st.rerun()
        return

    st.session_state.last_single_result = None
    st.session_state.pending_single_job_request = None

    safe_student = safe_name(student_name)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_out = OUT_BASE / task_key / safe_student / ts
    run_out.mkdir(parents=True, exist_ok=True)

    in_path = _save_student_bytes(
        student_name=display_student(student_name),
        file_bytes=uploaded.getvalue(),
        original_name=uploaded.name,
        ts=ts,
    )
    spec_path, prompt_path = _resolve_spec_prompt(
        run_out=run_out,
        spec_default=selected_task["spec_path"],
        prompt_default=selected_task["prompt_path"],
        use_default_spec=use_default_spec,
        use_default_prompt=use_default_prompt,
        spec_up=spec_up,
        prompt_up=prompt_up,
    )

    result_path = run_out / "job_result.json"
    cmd = [
        sys.executable,
        "-m",
        "src.ui_single_job_runner",
        "--student",
        display_student(student_name),
        "--student-file",
        str(in_path),
        "--spec-path",
        str(spec_path),
        "--prompt-path",
        str(prompt_path),
        "--run-out",
        str(run_out),
        "--backend",
        llm_cfg.backend,
        "--model",
        llm_cfg.model,
        "--timeout-sec",
        str(llm_cfg.timeout_sec),
        "--result-path",
        str(result_path),
    ]

    if llm_cfg.url:
        cmd.extend(["--url", llm_cfg.url])

    try:
        proc = subprocess.Popen(cmd, cwd=str(BASE_DIR))
    except Exception as e:
        st.session_state.single_job_error = {
            "user_message": "The mapping job could not be started.",
            "technical_error": str(e),
            "elapsed": None,
            "run_out": str(run_out),
        }
        st.rerun()
        return

    st.session_state.single_job_error = None
    st.session_state.single_job_notice = None
    st.session_state.single_job = {
        "process": proc,
        "result_path": str(result_path),
        "run_out": str(run_out),
        "started_at": time.time(),
    }
    st.rerun()


def request_single_job_start(
    *,
    selected_task: dict,
    task_key: str,
    use_default_spec: bool,
    use_default_prompt: bool,
    backend: str,
    model_name: str,
) -> None:
    request = {
        "selected_task": selected_task,
        "task_key": task_key,
        "use_default_spec": use_default_spec,
        "use_default_prompt": use_default_prompt,
        "backend": backend,
        "model_name": model_name,
    }

    if st.session_state.get("last_single_result"):
        st.session_state.pending_single_job_request = request
        st.rerun()
        return

    start_single_job(**request)


def stop_single_job() -> None:
    job = st.session_state.get("single_job")
    if not job:
        return

    proc = job["process"]
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2)

    st.session_state.single_job = None
    st.session_state.single_job_notice = {
        "level": "warning",
        "message": "Mapping stopped.",
    }
    st.rerun()


def poll_single_job() -> None:
    job = st.session_state.get("single_job")
    if not job:
        return

    proc = job["process"]
    if proc.poll() is None:
        return

    result_path = Path(job["result_path"])
    elapsed = time.time() - job["started_at"]

    if result_path.exists():
        data = json.loads(result_path.read_text(encoding="utf-8"))
        if data.get("ok"):
            st.session_state.last_single_result = {
                "docx": data["docx"],
                "xlsx": data["xlsx"],
                "run_out": data["run_out"],
                "elapsed": elapsed,
            }
            st.session_state.single_job_notice = None
            st.session_state.single_job_error = None
        else:
            st.session_state.single_job_error = {
                "user_message": "Mapping could not be completed.",
                "technical_error": data.get("error", "Unknown error"),
                "elapsed": elapsed,
                "run_out": data.get("run_out"),
            }
            st.session_state.single_job_notice = None
    else:
        st.session_state.single_job_error = {
            "user_message": "Mapping could not be completed.",
            "technical_error": f"Worker exited with code {proc.returncode} before writing a result file.",
            "elapsed": elapsed,
            "run_out": job.get("run_out"),
        }
        st.session_state.single_job_notice = None

    st.session_state.single_job = None
    st.rerun()


@st.fragment(run_every=1)
def render_single_run_controls(
    *,
    selected_task: dict,
    task_key: str,
    use_default_spec: bool,
    use_default_prompt: bool,
    backend: str,
    model_name: str,
) -> None:
    poll_single_job()
    job = st.session_state.get("single_job")

    if job:
        elapsed = time.time() - job["started_at"]
        st.caption(f"Generating mapping... {elapsed:.0f}s elapsed")
        if st.button("Stop", type="primary", key="stop_single_mapping"):
            stop_single_job()
        return

    if st.button("Generate mapping", type="primary", key="start_single_mapping"):
        request_single_job_start(
            selected_task=selected_task,
            task_key=task_key,
            use_default_spec=use_default_spec,
            use_default_prompt=use_default_prompt,
            backend=backend,
            model_name=model_name,
        )


def show_error_with_details(user_message: str, technical_error: str) -> None:
    st.error(user_message)
    with st.expander("Show technical details"):
        st.code(technical_error)


def show_debug_files(run_out: Path) -> None:
    debug_files = sorted(Path(run_out).glob("debug_*"))
    if not debug_files:
        return

    with st.expander("Show technical debug files"):
        for f in debug_files:
            st.write(f"- {f.name}")


def render_section_heading(step: str, title: str, note: str, tone: str = "default") -> None:
    tone_class = {
        "default": "",
        "muted": " section-shell-muted",
        "action": " section-shell-action",
    }.get(tone, "")

    st.markdown(
        f"""
        <div class="section-shell{tone_class}">
            <div class="section-header-row">
                <div class="section-badge">{html.escape(step)}</div>
                <div>
                    <div class="section-title">{html.escape(title)}</div>
                    <p class="section-description">{note}</p>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def sync_app_setting_drafts() -> None:
    settings = st.session_state.app_settings
    st.session_state.backend_draft = settings["backend"]
    st.session_state.task_label_draft = settings["task_label"]
    st.session_state.mode_draft = settings["mode"]
    st.session_state.use_default_spec_draft = settings["use_default_spec"]
    st.session_state.use_default_prompt_draft = settings["use_default_prompt"]
    st.session_state.batch_source_draft = settings["batch_source"]


def get_draft_app_settings() -> dict[str, object]:
    return {
        "backend": st.session_state.backend_draft,
        "task_label": st.session_state.task_label_draft,
        "mode": st.session_state.mode_draft,
        "use_default_spec": st.session_state.use_default_spec_draft,
        "use_default_prompt": st.session_state.use_default_prompt_draft,
        "batch_source": st.session_state.batch_source_draft,
    }


def changed_setting_labels(draft: dict[str, object], active: dict[str, object]) -> list[str]:
    labels = {
        "task_label": "task",
        "mode": "processing mode",
        "use_default_spec": "specification source",
        "use_default_prompt": "prompt source",
        "batch_source": "batch input type",
    }
    return [label for key, label in labels.items() if draft[key] != active[key]]


def apply_app_settings(settings: dict[str, object]) -> None:
    st.session_state.app_settings = dict(settings)
    st.session_state.pending_app_settings = None
    st.session_state.app_settings_epoch += 1
    st.session_state.sync_app_setting_drafts = True


def cancel_pending_app_settings() -> None:
    st.session_state.pending_app_settings = None
    st.session_state.sync_app_setting_drafts = True


def has_current_workflow_inputs(active_settings: dict[str, object]) -> bool:
    epoch = st.session_state.app_settings_epoch

    if active_settings["mode"] == "Single":
        student_name = st.session_state.get(f"student_name_{epoch}", "")
        uploaded = st.session_state.get(f"single_upload_{epoch}")
        return bool((student_name or "").strip() or uploaded is not None)

    if active_settings["batch_source"] == "Multiple files":
        uploaded_files = st.session_state.get(f"batch_files_{epoch}")
        return bool(uploaded_files)

    uploaded_zip = st.session_state.get(f"batch_zip_{epoch}")
    return uploaded_zip is not None


def handle_workflow_change_request() -> None:
    active_settings = st.session_state.app_settings
    draft_settings = get_draft_app_settings()
    changed_labels = changed_setting_labels(draft_settings, active_settings)

    if not changed_labels or st.session_state.get("pending_app_settings"):
        return

    if has_current_workflow_inputs(active_settings):
        st.session_state.pending_app_settings = dict(draft_settings)
        st.session_state.sync_app_setting_drafts = True
    else:
        apply_app_settings(draft_settings)


@st.dialog(
    "Apply workflow changes?",
    width="small",
    dismissible=True,
    on_dismiss=cancel_pending_app_settings,
    icon=":material/error:",
)
def confirm_workflow_changes_dialog() -> None:
    pending_settings = st.session_state.get("pending_app_settings")
    active_settings = st.session_state.get("app_settings")

    if not pending_settings or not active_settings:
        return

    st.markdown('<div class="workflow-dialog-divider"></div>', unsafe_allow_html=True)
    st.write("This change will reset the current inputs for this page.")

    col_confirm, col_cancel = st.columns(2)
    with col_confirm:
        if st.button("Confirm and reset inputs", key="confirm_workflow_changes"):
            apply_app_settings(pending_settings)
            st.rerun()
    with col_cancel:
        if st.button("Keep current workflow", key="cancel_workflow_changes"):
            cancel_pending_app_settings()
            st.rerun()


@st.dialog(
    "Replace current result?",
    width="small",
    dismissible=True,
    icon=":material/warning:",
)
def confirm_replace_single_result_dialog() -> None:
    pending_request = st.session_state.get("pending_single_job_request")
    if not pending_request:
        return

    st.write("Starting a new mapping will remove the previous student's result and download links.")

    col_confirm, col_cancel = st.columns(2)
    with col_confirm:
        if st.button("Start new mapping", key="confirm_replace_single_result"):
            start_single_job(**pending_request)
    with col_cancel:
        if st.button("Keep current result", key="cancel_replace_single_result"):
            st.session_state.pending_single_job_request = None
            st.rerun()


@st.dialog(
    "Leave current page?",
    width="small",
    dismissible=True,
    icon=":material/error:",
)
def confirm_page_switch_dialog() -> None:
    pending_switch = st.session_state.get("pending_page_switch")
    if not pending_switch:
        return

    st.markdown('<div class="workflow-dialog-divider"></div>', unsafe_allow_html=True)
    st.markdown(
        f'<div class="workflow-dialog-message">Switching to {pending_switch["target_label"]} will clear the current inputs.</div>',
        unsafe_allow_html=True,
    )

    col_confirm, col_cancel = st.columns(2, gap="large")
    with col_confirm:
        if st.button("Leave page", key="confirm_page_switch_analysis", use_container_width=True):
            target_path = pending_switch["target_path"]
            st.session_state.pending_page_switch = None
            st.switch_page(target_path)
    with col_cancel:
        if st.button("Stay on this page", key="cancel_page_switch_analysis", use_container_width=True):
            st.session_state.pending_page_switch = None
            st.rerun()


# ---------- Main UI ----------
st.title("Analysis")
st.markdown(
    "Generate requirement mappings from student test case files, either for **one student** or for **several students** in batch."
)

tasks = _load_local_tasks()

if not tasks:
    st.error("No local tasks were found.")
    with st.expander("Show technical details"):
        st.code("Expected task folders inside ./tasks, each containing spec.docx and prompt.docx.")
    st.stop()

task_names = [t["task_name"] for t in tasks]

if "app_settings" not in st.session_state:
    st.session_state.app_settings = {
        "backend": DEFAULT_BACKEND,
        "task_label": task_names[0],
        "mode": "Single",
        "use_default_spec": True,
        "use_default_prompt": True,
        "batch_source": "ZIP of student folders",
    }
elif st.session_state.app_settings["task_label"] not in task_names:
    st.session_state.app_settings["task_label"] = task_names[0]

if st.session_state.sync_app_setting_drafts:
    sync_app_setting_drafts()
    st.session_state.sync_app_setting_drafts = False
elif "backend_draft" not in st.session_state:
    sync_app_setting_drafts()

if st.session_state.app_settings["backend"] != st.session_state.backend_draft:
    st.session_state.app_settings["backend"] = st.session_state.backend_draft

active_settings = st.session_state.app_settings

ensure_sidebar_open_once()

# ---------- Sidebar ----------
with st.sidebar:
    st.header("Pages")
    st.button("Analysis", type="primary", use_container_width=True, disabled=True)
    if st.button("Evaluation", use_container_width=True):
        st.session_state.pending_page_switch = {
            "target_path": "pages/1_Evaluation.py",
            "target_label": "Evaluation",
        }
        st.rerun()

    st.markdown("")
    st.markdown(
        '<div style="color: rgba(49, 51, 63, 0.6); font-size: 0.875rem;"><strong style="color: #374151;">Analysis:</strong> generate requirement mappings for one student or several students.</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div style="color: rgba(49, 51, 63, 0.6); font-size: 0.875rem;"><strong style="color: #374151;">Evaluation:</strong> compare an LLM-generated mapping with a manually evaluated reference mapping.</div>',
        unsafe_allow_html=True,
    )
    st.header("Processing settings")

    st.markdown(
        """
        <div class="sidebar-label-with-help">
            <span>Backend</span>
            <span
                class="sidebar-help-icon"
                data-tooltip="Choose which large language model service generates the mapping. Ollama runs a local model on your machine, while Gemini uses Google&apos;s hosted model API."
            >?</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.selectbox(
        "Backend",
        options=["ollama", "gemini"],
        key="backend_draft",
        label_visibility="collapsed",
    )

    active_backend = active_settings["backend"]
    active_model_name = default_model_for_backend(active_backend)

    st.markdown(f"**Active model:** `{active_model_name}`")

    if active_backend == "ollama":
        st.caption(f"Ollama URL: {OLLAMA_URL}")
    st.caption(f"Timeout: {DEFAULT_TIMEOUT_SEC} seconds")

st.markdown("**Processing mode**")
st.radio(
    "Processing mode",
    ["Single", "Batch"],
    horizontal=True,
    format_func=describe_processing_mode,
    label_visibility="collapsed",
    key="mode_draft",
    on_change=handle_workflow_change_request,
)

# --- Section: Task setup ---
with st.container(border=True):
    render_section_heading("1", "Task setup", "Choose the task specification for this run.")
    st.markdown(
        """
        <div class="sidebar-label-with-help">
            <span>Task specification</span>
            <span
                class="sidebar-help-icon"
                data-tooltip="Select the task you want to run. The system will automatically use that task&apos;s spec.docx and prompt.docx files from its folder. If you want to use different files, click Override and upload your own."
            >?</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    task_label = st.selectbox(
        "Task specification",
        task_names,
        label_visibility="collapsed",
        key="task_label_draft",
        on_change=handle_workflow_change_request,
    )

# --- Section: Advanced options ---
spec_up = None
prompt_up = None

with st.container(border=True):
    render_section_heading(
        "2",
        "Advanced options",
        'Use the default task files unless you need to override the <strong style="color: #407354;">Specification</strong> or <strong style="color: #407354;">Prompt</strong>.',
        tone="muted",
    )
    with st.expander("Override default Specification or Prompt"):
        st.markdown(
            "**Specification** = the task requirements document.  \n"
            "**Prompt** = the instruction document used for the mapping."
        )

        col1, col2 = st.columns(2)

        with col1:
            use_default_spec = st.checkbox(
                "Use task default specification",
                key="use_default_spec_draft",
                on_change=handle_workflow_change_request,
            )

        with col2:
            use_default_prompt = st.checkbox(
                "Use task default prompt",
                key="use_default_prompt_draft",
                on_change=handle_workflow_change_request,
            )

        if not active_settings["use_default_spec"]:
            spec_up = st.file_uploader(
                "Upload specification file (DOCX)",
                type=["docx"],
                key=f"specu_{st.session_state.app_settings_epoch}",
            )

        if not active_settings["use_default_prompt"]:
            prompt_up = st.file_uploader(
                "Upload prompt file (DOCX)",
                type=["docx"],
                key=f"promptu_{st.session_state.app_settings_epoch}",
            )

pending_settings = st.session_state.get("pending_app_settings")
if pending_settings:
    confirm_workflow_changes_dialog()

pending_single_job_request = st.session_state.get("pending_single_job_request")
if pending_single_job_request:
    confirm_replace_single_result_dialog()

pending_page_switch = st.session_state.get("pending_page_switch")
if pending_page_switch:
    confirm_page_switch_dialog()

selected_task = next(t for t in tasks if t["task_name"] == active_settings["task_label"])
task_key = selected_task["task_key"]
task_label = active_settings["task_label"]
mode = active_settings["mode"]
backend = active_settings["backend"]
model_name = default_model_for_backend(backend)
use_default_spec = active_settings["use_default_spec"]
use_default_prompt = active_settings["use_default_prompt"]

# --- Section: Inputs ---
run_btn = None

with st.container(border=True):
    render_section_heading("3", "Input files", "Provide the student input file or batch input.")

    if mode == "Single":
        st.markdown("**Upload student test case file** (DOCX, PDF, or TXT)")
        uploaded = st.file_uploader(
            "Upload student test case file (DOCX, PDF, or TXT)",
            type=["docx", "pdf", "txt"],
            label_visibility="collapsed",
            key=f"single_upload_{st.session_state.app_settings_epoch}",
        )

        st.markdown("**Student name**")
        student = st.text_input(
            "Student name",
            placeholder='e.g., "John Cena"',
            label_visibility="collapsed",
            key=f"student_name_{st.session_state.app_settings_epoch}",
        )
        student_name = (student or "").strip()

        if not student:
            st.caption("Enter the student name that should appear in the output files.")
        elif not student_name:
            st.caption("Student name cannot be empty.")
        else:
            st.markdown(
                (
                    '<div style="font-size: 0.92rem;">'
                    '<span style="color: #6b7280;">Output student name:</span> '
                    f'<strong style="color: #407354; font-size: 1rem;">{student_name}</strong>'
                    "</div>"
                ),
                unsafe_allow_html=True,
            )
    else:
        st.radio(
            "Batch input type",
            ["Multiple files", "ZIP of student folders"],
            horizontal=True,
            key="batch_source_draft",
            on_change=handle_workflow_change_request,
        )
        batch_source = active_settings["batch_source"]

        uploaded_files = None
        uploaded_zip = None
        batch_names: list[str] = []

        if batch_source == "Multiple files":
            uploaded_files = st.file_uploader(
                "Upload multiple student files (DOCX, PDF, or TXT)",
                type=["docx", "pdf", "txt"],
                accept_multiple_files=True,
                key=f"batch_files_{st.session_state.app_settings_epoch}",
            )

            if uploaded_files:
                st.markdown("### Student names")
                st.caption("Review or edit the student names that will be used for the outputs.")
                batch_names = []
                for idx, up in enumerate(uploaded_files):
                    default_name = normalize_student_from_filename(up.name)
                    name = st.text_input(
                        label=up.name,
                        value=default_name,
                        key=f"batch_student_{st.session_state.app_settings_epoch}_{idx}_{up.name}",
                    )
                    batch_names.append(name)

        else:
            uploaded_zip = st.file_uploader(
                "Upload ZIP file (one folder per student)",
                type=["zip"],
                key=f"batch_zip_{st.session_state.app_settings_epoch}",
            )
            st.caption("Each student folder can contain files with any name. The folder name will be used as the student name.")

if mode == "Single":
    if student_name:
        run_note = (
            "Generate the mapping output files for "
            f'<strong style="color: #407354;">{html.escape(student_name)}</strong>.'
        )
    else:
        run_note = "Generate the mapping output files for this student."

    with st.container(border=True):
        render_section_heading("4", "Run", run_note, tone="action")
        st.caption("Outputs: DOCX and XLSX")
        render_single_run_controls(
            selected_task=selected_task,
            task_key=task_key,
            use_default_spec=use_default_spec,
            use_default_prompt=use_default_prompt,
            backend=backend,
            model_name=model_name,
        )

        single_job_notice = st.session_state.get("single_job_notice")
        if single_job_notice:
            level = single_job_notice["level"]
            message = single_job_notice["message"]
            if level == "warning":
                st.warning(message)

        single_job_error = st.session_state.get("single_job_error")
        if single_job_error:
            if single_job_error["technical_error"]:
                show_error_with_details(
                    single_job_error["user_message"],
                    single_job_error["technical_error"],
                )
            else:
                st.error(single_job_error["user_message"])

            if single_job_error["elapsed"] is not None:
                st.write(f"Elapsed time: {single_job_error['elapsed']:.1f} seconds")

            if single_job_error["run_out"]:
                show_debug_files(Path(single_job_error["run_out"]))

else:
    with st.container(border=True):
        render_section_heading("4", "Run", "Generate mapping outputs for all uploaded students.", tone="action")
        st.caption("Outputs: one ZIP file containing all DOCX, XLSX, and technical files.")
        run_btn = st.button("Generate mapping", type="primary")


if mode == "Batch" and run_btn:
    _validate_common(
        use_default_spec,
        use_default_prompt,
        spec_up,
        prompt_up,
    )

    try:
        llm_cfg = _build_llm_cfg(backend=backend, model_name=model_name)
    except Exception as e:
        show_error_with_details(
            "The processing settings are incomplete or invalid.",
            str(e),
        )
        st.stop()

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_out = OUT_BASE / task_key / f"_batch_{ts}"
    batch_out.mkdir(parents=True, exist_ok=True)

    spec_default = selected_task["spec_path"]
    prompt_default = selected_task["prompt_path"]

    items: list[tuple[str, bytes, str]] = []
    if uploaded_files:
        for up, name in zip(uploaded_files, batch_names):
            student_name = display_student(name)
            items.append((student_name, up.getvalue(), up.name))
    elif uploaded_zip is not None:
        items = iter_zip_student_docs(uploaded_zip)
    else:
        st.error("Please upload batch input files or a ZIP file.")
        st.stop()

    if not items:
        st.error("No usable DOCX, PDF, or TXT files were found in the batch input.")
        st.stop()

    results = []
    status_rows = []

    progress = st.progress(0.0)
    status_placeholder = st.empty()
    msg_placeholder = st.empty()

    total = len(items)
    t0_batch = time.time()

    with st.spinner(f"Generating batch mappings for task: {task_label}..."):
        for i, (student_name, file_bytes, original_name) in enumerate(items, start=1):
            safe_student = safe_name(student_name)
            run_out = batch_out / safe_student
            run_out.mkdir(parents=True, exist_ok=True)

            t0 = time.time()
            msg_placeholder.write(f"Running {i}/{total}: {student_name} ({original_name})")

            res = _run_one(
                student_name=display_student(student_name),
                file_bytes=file_bytes,
                original_name=original_name,
                run_out=run_out,
                spec_default=spec_default,
                prompt_default=prompt_default,
                use_default_spec=use_default_spec,
                use_default_prompt=use_default_prompt,
                spec_up=spec_up,
                prompt_up=prompt_up,
                llm_cfg=llm_cfg,
            )

            elapsed = time.time() - t0
            results.append(res)

            status_rows.append({
                "i": i,
                "student": student_name,
                "file": original_name,
                "status": "OK" if res["ok"] else "ERROR",
                "sec": round(elapsed, 1),
                "error": "" if res["ok"] else res["error"],
                "out_dir": str(run_out),
            })

            progress.progress(i / total)
            status_placeholder.dataframe(status_rows, use_container_width=True)
            msg_placeholder.write(
                f"Finished {i}/{total}: {student_name} -> "
                f"{status_rows[-1]['status']} ({elapsed:.1f}s)"
            )

    batch_elapsed = time.time() - t0_batch

    st.subheader(f"Batch status — completed in {batch_elapsed:.1f} seconds")
    st.dataframe(status_rows, use_container_width=True)

    zip_path = batch_out / "outputs.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for r in results:
            student_folder = r["safe_student"]
            run_folder = Path(r["run_out"])

            if r["docx"]:
                z.write(r["docx"], arcname=f"{student_folder}/{Path(r['docx']).name}")
            if r["xlsx"]:
                z.write(r["xlsx"], arcname=f"{student_folder}/{Path(r['xlsx']).name}")

            for f in sorted(run_folder.glob("debug_*")):
                z.write(f, arcname=f"{student_folder}/{f.name}")

            if (not r["ok"]) and r["error"]:
                err_path = run_folder / "error.txt"
                err_path.write_text(r["error"], encoding="utf-8")
                z.write(err_path, arcname=f"{student_folder}/error.txt")

    st.success("Batch mapping completed.")
    st.download_button(
        "Download ZIP (all outputs)",
        data=zip_path.read_bytes(),
        file_name=zip_path.name,
        mime="application/zip",
    )

    with st.expander("Show technical error details"):
        error_rows = [row for row in status_rows if row["status"] == "ERROR"]
        if error_rows:
            st.dataframe(error_rows, use_container_width=True)
        else:
            st.write("No technical errors were recorded.")

last_single = st.session_state.get("last_single_result")

if last_single:
    docx_path = Path(last_single["docx"])
    xlsx_path = Path(last_single["xlsx"])
    run_out = Path(last_single["run_out"])

    if docx_path.exists() or xlsx_path.exists():
        st.subheader("Last single-student mapping")
        st.success(f"Last mapping completed in {last_single['elapsed']:.1f} seconds.")
        st.write("Download the generated output files below.")

        if docx_path.exists():
            st.download_button(
                "Download DOCX",
                data=docx_path.read_bytes(),
                file_name=docx_path.name,
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                key="download_docx_last",
            )

        if xlsx_path.exists():
            st.download_button(
                "Download XLSX",
                data=xlsx_path.read_bytes(),
                file_name=xlsx_path.name,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="download_xlsx_last",
            )

        show_debug_files(run_out)
        st.caption(f"Saved locally in: {run_out}")
    else:
        st.session_state.last_single_result = None
