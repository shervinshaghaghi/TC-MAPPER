import sys
import csv
import io
import json
import time
import subprocess
from pathlib import Path
from datetime import datetime

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="Evaluation",
    layout="wide",
    initial_sidebar_state="expanded",
)

BASE_DIR = Path(__file__).resolve().parents[2]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.evaluation import (
    extract_student_names,
)

from ui.common import (
    _build_llm_cfg,
    _load_local_tasks,
    safe_name,
    display_student,
    default_model_for_backend,
)


DETAILS_COLUMN_LABELS = {
    "case_id": "Test Case ID",
    "status": "Evaluation Result",
    "app_requirement": "LLM-Generated Mapping",
    "reference_requirement": "Manually Evaluated Mapping",
    "missing_from_app": "Requirements Missed by LLM",
    "extra_in_app": "Extra Requirements Assigned by LLM",
    "case_score_pct": "Match Score (%)",
}


if "evaluation_job" not in st.session_state:
    st.session_state.evaluation_job = None

if "evaluation_job_error" not in st.session_state:
    st.session_state.evaluation_job_error = None

if "evaluation_job_notice" not in st.session_state:
    st.session_state.evaluation_job_notice = None

if "last_evaluation_result" not in st.session_state:
    st.session_state.last_evaluation_result = None

if "pending_page_switch" not in st.session_state:
    st.session_state.pending_page_switch = None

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

        div[role="dialog"] h1,
        div[role="dialog"] h2,
        div[role="dialog"] h3 {
            color: #ff4b4b;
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

        .section-note-with-help {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            color: #4b5563;
            font-size: 0.95rem;
            margin-top: -0.35rem;
            margin-bottom: 0.65rem;
        }

        .upload-label-with-help {
            display: inline-flex;
            align-items: center;
            gap: 0.45rem;
            color: #374151;
            font-size: 0.95rem;
            font-weight: 500;
            margin-bottom: 0.35rem;
        }

        .upload-help-icon {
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

        .upload-help-icon::after {
            content: attr(data-tooltip);
            position: absolute;
            left: 50%;
            bottom: calc(100% + 10px);
            transform: translateX(-50%);
            min-width: 320px;
            max-width: 520px;
            background: #ffffff;
            color: #111827;
            border: 1px solid #d1d5db;
            border-radius: 12px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.15);
            padding: 0.75rem 0.95rem;
            font-size: 0.95rem;
            font-weight: 500;
            line-height: 1.4;
            white-space: normal;
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.16s ease;
            z-index: 9999;
        }

        .upload-help-icon:hover::after {
            opacity: 1;
            visibility: visible;
        }

        .rich-help-trigger {
            position: relative;
            display: inline-flex;
            align-items: center;
        }

        .rich-help-panel {
            position: absolute;
            left: 50%;
            bottom: calc(100% + 10px);
            transform: translateX(-50%);
            min-width: 360px;
            max-width: 560px;
            background: #ffffff;
            color: #111827;
            border: 1px solid #d1d5db;
            border-radius: 12px;
            box-shadow: 0 8px 24px rgba(15, 23, 42, 0.15);
            padding: 0.85rem 1rem;
            white-space: normal;
            opacity: 0;
            visibility: hidden;
            pointer-events: none;
            transition: opacity 0.16s ease;
            z-index: 9999;
        }

        .rich-help-trigger:hover .rich-help-panel {
            opacity: 1;
            visibility: visible;
        }

        .rich-help-row {
            margin: 0;
            color: #111827;
            font-size: 0.95rem;
            font-weight: 500;
            line-height: 1.5;
        }

        .rich-help-row + .rich-help-row {
            margin-top: 0.35rem;
        }

        .rich-help-label {
            color: #407354;
            font-weight: 700;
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


def show_error_with_details(user_message: str, technical_error: str) -> None:
    st.error(user_message)
    with st.expander("Show technical details"):
        st.code(str(technical_error))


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
        if st.button("Leave page", key="confirm_page_switch_eval", use_container_width=True):
            target_path = pending_switch["target_path"]
            st.session_state.pending_page_switch = None
            st.switch_page(target_path)
    with col_cancel:
        if st.button("Stay on this page", key="cancel_page_switch_eval", use_container_width=True):
            st.session_state.pending_page_switch = None
            st.rerun()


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
                <div class="section-badge">{step}</div>
                <div>
                    <div class="section-title">{title}</div>
                    <p class="section-description">{note}</p>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _rows_to_csv_text(rows: list[dict[str, object]]) -> str:
    if not rows:
        return ""

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def start_evaluation_job(
    *,
    student_file,
    reference_file,
    selected_student: str,
    spec_path: Path,
    prompt_path: Path,
    backend: str,
    model_name: str,
) -> None:
    try:
        llm_cfg = _build_llm_cfg(
            backend=backend,
            model_name=model_name,
        )
    except Exception as e:
        st.session_state.evaluation_job_error = {
            "user_message": "The processing settings are incomplete or invalid.",
            "technical_error": str(e),
            "elapsed": None,
            "run_out": None,
        }
        st.rerun()
        return

    out_dir = BASE_DIR / "out_ui" / "_evaluation"
    out_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_out = out_dir / ts
    run_out.mkdir(parents=True, exist_ok=True)

    mapping_student = safe_name(display_student(selected_student))
    student_path = run_out / student_file.name
    student_path.write_bytes(student_file.getvalue())

    reference_path = run_out / reference_file.name
    reference_path.write_bytes(reference_file.getvalue())

    status_path = run_out / "job_status.json"
    result_path = run_out / "job_result.json"

    cmd = [
        sys.executable,
        "-m",
        "src.ui_evaluation_job_runner",
        "--mapping-student",
        mapping_student,
        "--selected-student",
        selected_student,
        "--student-file",
        str(student_path),
        "--reference-file",
        str(reference_path),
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
        "--status-path",
        str(status_path),
        "--result-path",
        str(result_path),
    ]

    if llm_cfg.url:
        cmd.extend(["--url", llm_cfg.url])

    try:
        proc = subprocess.Popen(cmd, cwd=str(BASE_DIR))
    except Exception as e:
        st.session_state.evaluation_job_error = {
            "user_message": "The comparison could not be started.",
            "technical_error": str(e),
            "elapsed": None,
            "run_out": str(run_out),
        }
        st.rerun()
        return

    st.session_state.last_evaluation_result = None
    st.session_state.evaluation_job_error = None
    st.session_state.evaluation_job_notice = None
    st.session_state.evaluation_job = {
        "process": proc,
        "status_path": str(status_path),
        "result_path": str(result_path),
        "run_out": str(run_out),
        "started_at": time.time(),
    }
    st.rerun()


def stop_evaluation_job() -> None:
    job = st.session_state.get("evaluation_job")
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

    st.session_state.evaluation_job = None
    st.session_state.evaluation_job_notice = {
        "level": "warning",
        "message": "Comparison stopped.",
    }
    st.rerun()


def poll_evaluation_job() -> None:
    job = st.session_state.get("evaluation_job")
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
            st.session_state.last_evaluation_result = {
                "summary": data["summary"],
                "details": data["details"],
                "out_docx": data["out_docx"],
                "out_xlsx": data["out_xlsx"],
                "run_out": data["run_out"],
                "elapsed": elapsed,
            }
            st.session_state.evaluation_job_notice = {
                "level": "success",
                "message": "Comparison completed.",
            }
            st.session_state.evaluation_job_error = None
        else:
            st.session_state.evaluation_job_error = {
                "user_message": "The comparison could not be completed.",
                "technical_error": data.get("error", "Unknown error"),
                "elapsed": elapsed,
                "run_out": data.get("run_out"),
            }
            st.session_state.evaluation_job_notice = None
    else:
        st.session_state.evaluation_job_error = {
            "user_message": "The comparison could not be completed.",
            "technical_error": f"Worker exited with code {proc.returncode} before writing a result file.",
            "elapsed": elapsed,
            "run_out": job.get("run_out"),
        }
        st.session_state.evaluation_job_notice = None

    st.session_state.evaluation_job = None
    st.rerun()


@st.fragment(run_every=1)
def render_evaluation_run_controls(
    *,
    student_file,
    reference_file,
    selected_student: str | None,
    spec_path: Path,
    prompt_path: Path,
    backend: str,
    model_name: str,
) -> None:
    poll_evaluation_job()
    job = st.session_state.get("evaluation_job")

    if job:
        elapsed = time.time() - job["started_at"]
        status_text = "Comparing generated output with the reference..."
        status_path = Path(job["status_path"])
        if status_path.exists():
            try:
                status_data = json.loads(status_path.read_text(encoding="utf-8"))
                step = status_data.get("step")
                total_steps = status_data.get("total_steps")
                message = status_data.get("message")
                if step and total_steps and message:
                    status_text = f"Step {step}/{total_steps}: {message}"
            except json.JSONDecodeError:
                pass

        st.info(status_text)
        st.caption(f"Running comparison... {elapsed:.0f}s elapsed")
        if st.button("Stop", type="primary", key="stop_evaluation_job"):
            stop_evaluation_job()
        return

    if st.button("Compare with reference", type="primary", key="start_evaluation_job"):
        if student_file is None:
            st.session_state.evaluation_job_error = {
                "user_message": "Please upload a student file.",
                "technical_error": "",
                "elapsed": None,
                "run_out": None,
            }
            st.rerun()
            return

        if reference_file is None:
            st.session_state.evaluation_job_error = {
                "user_message": "Please upload a reference mapping file.",
                "technical_error": "",
                "elapsed": None,
                "run_out": None,
            }
            st.rerun()
            return

        if not selected_student:
            st.session_state.evaluation_job_error = {
                "user_message": "Please select a student from the reference file.",
                "technical_error": "",
                "elapsed": None,
                "run_out": None,
            }
            st.rerun()
            return

        start_evaluation_job(
            student_file=student_file,
            reference_file=reference_file,
            selected_student=selected_student,
            spec_path=spec_path,
            prompt_path=prompt_path,
            backend=backend,
            model_name=model_name,
        )


def show_evaluation_results(result: dict[str, object]) -> None:
    summary = result["summary"]
    details = result["details"]

    st.markdown(
        """
        <div class="upload-label-with-help" style="margin-bottom: 0.85rem;">
            <span style="font-size: 2.25rem; font-weight: 700; line-height: 1.1;">Summary</span>
            <span class="rich-help-trigger">
                <span class="upload-help-icon">?</span>
                <span class="rich-help-panel">
                    <p class="rich-help-row"><span class="rich-help-label">Compared cases:</span> number of test cases that were compared.</p>
                    <p class="rich-help-row"><span class="rich-help-label">Matches:</span> generated mapping agrees with the reference.</p>
                    <p class="rich-help-row"><span class="rich-help-label">Mismatches:</span> generated mapping differs from the reference.</p>
                    <p class="rich-help-row"><span class="rich-help-label">Accuracy:</span> percentage of compared cases that matched.</p>
                </span>
            </span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Compared cases", summary["compared_cases"])
    col2.metric("Matches", summary["matches"])
    col3.metric("Mismatches", summary["mismatches"])
    col4.metric("Accuracy", f"{summary['accuracy_pct']} %")

    st.subheader("Case-by-case comparison")
    display_details = [
        {DETAILS_COLUMN_LABELS.get(key, key): value for key, value in row.items()}
        for row in details
    ]
    table_guide = (
        "Test Case ID: the test case being evaluated.\n"
        "Evaluation Result: whether the generated mapping matched or mismatched the reference.\n"
        "LLM-Generated Mapping: requirement(s) assigned by the system.\n"
        "Manually Evaluated Mapping: requirement(s) in the reference file.\n"
        "Requirements Missed by LLM: reference requirements not assigned by the system.\n"
        "Extra Requirements Assigned by LLM: requirements assigned by the system but not in the reference.\n"
        "Match Score (%): similarity score for that test case."
    )
    download_col1, download_col2, _ = st.columns([1, 1, 3])
    with download_col1:
        st.download_button(
            "Download comparison table",
            data=_rows_to_csv_text(display_details),
            file_name="comparison_table.csv",
            mime="text/csv",
            key="download_comparison_table",
            use_container_width=True,
        )
    with download_col2:
        st.download_button(
            "Download table guide",
            data=table_guide,
            file_name="table_guide.txt",
            mime="text/plain",
            key="download_table_guide",
            use_container_width=True,
        )
    st.dataframe(display_details, use_container_width=True)

    with st.expander("Show generated output files"):
        out_docx = result.get("out_docx")
        out_xlsx = result.get("out_xlsx")
        if out_docx:
            out_docx_path = Path(out_docx)
            if out_docx_path.exists():
                st.download_button(
                    "Download DOCX",
                    data=out_docx_path.read_bytes(),
                    file_name=out_docx_path.name,
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key=f"download_eval_docx_{out_docx_path.name}",
                )
            else:
                st.write(f"DOCX: {out_docx_path.name}")
        if out_xlsx:
            out_xlsx_path = Path(out_xlsx)
            if out_xlsx_path.exists():
                st.download_button(
                    "Download XLSX",
                    data=out_xlsx_path.read_bytes(),
                    file_name=out_xlsx_path.name,
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key=f"download_eval_xlsx_{out_xlsx_path.name}",
                )
            else:
                st.write(f"XLSX: {out_xlsx_path.name}")
        st.caption(f"Saved locally in: {result['run_out']}")


apply_ui_fixes()

with st.sidebar:
    st.header("Pages")
    if st.button("Analysis", use_container_width=True):
        st.session_state.pending_page_switch = {
            "target_path": "app.py",
            "target_label": "Analysis",
        }
        st.rerun()
    st.button("Evaluation", type="primary", use_container_width=True, disabled=True)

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

    backend = st.selectbox(
        "Backend",
        options=["ollama", "gemini"],
        index=0,
        key="eval_backend",
    )

    model_name = default_model_for_backend(backend)
    st.markdown(f"**Selected model:** `{model_name}`")


st.title("Evaluation")
st.markdown(
    "Generate a mapping for one student file and compare it with a **manually evaluated reference mapping**."
)

tasks = _load_local_tasks()

if not tasks:
    st.error("No tasks were found.")
    with st.expander("Show technical details"):
        st.code("Expected task folders with spec.docx and prompt.docx.")
    st.stop()

task_names = [t["task_name"] for t in tasks]
inject_sidebar_nav_metadata()

# ---------- 1. Task setup ----------
with st.container(border=True):
    render_section_heading("1", "Task setup", "Choose the task specification used for the mapping.")
    st.markdown(
        """
        <div class="upload-label-with-help">
            <span><strong>Task specification</strong></span>
            <span
                class="upload-help-icon"
                data-tooltip="Select the task you want to run. The system will automatically use that task&apos;s spec.docx and prompt.docx files from its folder. If you want to use different files, click Override and upload your own."
            >?</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    task_label = st.selectbox(
        "Task specification",
        task_names,
        index=0,
        label_visibility="collapsed",
        key="eval_task_label",
    )
selected_task = next(t for t in tasks if t["task_name"] == task_label)

spec_path = selected_task["spec_path"]
prompt_path = selected_task["prompt_path"]

# ---------- 2. Input files ----------
with st.container(border=True):
    render_section_heading("2", "Input files", "Upload the student test case file and the reference mapping file.")

    st.markdown("**Upload student test case file** (DOCX, PDF, or TXT)")
    student_file = st.file_uploader(
        "Upload student test case file (DOCX, PDF, or TXT)",
        type=["docx", "pdf", "txt"],
        label_visibility="collapsed",
        key="eval_student_file",
    )

    st.markdown(
        """
        <div class="upload-label-with-help">
            <span><strong>Upload reference mapping file</strong> (DOCX or PDF)</span>
            <span
                class="upload-help-icon"
                data-tooltip="The reference mapping file contains students and their test cases that have been evaluated manually."
            >?</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    reference_file = st.file_uploader(
        "Upload reference mapping file",
        type=["docx", "pdf"],
        label_visibility="collapsed",
        key="eval_reference_file",
    )

student_names = []
selected_student = None
tmp_path = None

pending_page_switch = st.session_state.get("pending_page_switch")
if pending_page_switch:
    confirm_page_switch_dialog()

# ---------- 3. Student selection ----------
if reference_file is not None:
    with st.container(border=True):
        render_section_heading("3", "Student selection", "Choose the reference student to compare against.")

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        tmp_dir = BASE_DIR / "tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)

        tmp_path = tmp_dir / f"{ts}_{reference_file.name}"
        tmp_path.write_bytes(reference_file.getvalue())

        try:
            student_names = extract_student_names(tmp_path)
        except Exception as e:
            show_error_with_details(
                "The reference file could not be read correctly.",
                e,
            )
            st.stop()

        if student_names:
            selected_student = st.selectbox(
                "Select student from reference file",
                student_names,
            )
        else:
            st.error("No students were detected in the reference file.")
            st.stop()

# ---------- 4. Run ----------
with st.container(border=True):
    render_section_heading(
        "3",
        "Run",
        "Run the mapping and compare the generated output with the selected reference student.",
        tone="action",
    )
    st.markdown(
        """
        <div class="section-note-with-help">
            <span>Use the selected task, backend, and model to generate the comparison result.</span>
            <span
                class="upload-help-icon"
                data-tooltip="This step generates a mapping for the uploaded student file using the selected task, backend, and model, then compares it with the chosen reference student to show matches, differences, and accuracy."
            >?</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_evaluation_run_controls(
        student_file=student_file,
        reference_file=reference_file,
        selected_student=selected_student,
        spec_path=spec_path,
        prompt_path=prompt_path,
        backend=backend,
        model_name=model_name,
    )

    evaluation_job_notice = st.session_state.get("evaluation_job_notice")
    if evaluation_job_notice:
        level = evaluation_job_notice["level"]
        message = evaluation_job_notice["message"]
        if level == "success":
            st.success(message)
        elif level == "warning":
            st.warning(message)

    evaluation_job_error = st.session_state.get("evaluation_job_error")
    if evaluation_job_error:
        if evaluation_job_error["technical_error"]:
            show_error_with_details(
                evaluation_job_error["user_message"],
                evaluation_job_error["technical_error"],
            )
        else:
            st.error(evaluation_job_error["user_message"])

        if evaluation_job_error["elapsed"] is not None:
            st.write(f"Elapsed time: {evaluation_job_error['elapsed']:.1f} seconds")

last_evaluation_result = st.session_state.get("last_evaluation_result")
if last_evaluation_result:
    show_evaluation_results(last_evaluation_result)
