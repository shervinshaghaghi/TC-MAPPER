from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from src.config import LLMConfig
from src.mapper import run_mapping


def safe_name(s: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "_", (s or "").strip()).strip("_") or "STUDENT"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--student", required=True)
    ap.add_argument("--student-file", required=True)
    ap.add_argument("--spec-path", required=True)
    ap.add_argument("--prompt-path", required=True)
    ap.add_argument("--run-out", required=True)
    ap.add_argument("--backend", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--url", default="")
    ap.add_argument("--timeout-sec", required=True, type=int)
    ap.add_argument("--result-path", required=True)
    args = ap.parse_args()

    run_out = Path(args.run_out)
    result_path = Path(args.result_path)
    run_out.mkdir(parents=True, exist_ok=True)

    cfg = LLMConfig(
        backend=args.backend,
        model=args.model,
        url=args.url or None,
        timeout_sec=args.timeout_sec,
        api_key=os.getenv("GEMINI_API_KEY"),
    )

    payload: dict[str, object]
    try:
        _, out_docx, out_xlsx = run_mapping(
            student=args.student,
            student_file=Path(args.student_file),
            spec_path=Path(args.spec_path),
            prompt_path=Path(args.prompt_path),
            out_dir=run_out,
            llm_cfg=cfg,
        )
        payload = {
            "ok": True,
            "docx": str(out_docx),
            "xlsx": str(out_xlsx),
            "run_out": str(run_out),
            "safe_student": safe_name(args.student),
            "error": "",
        }
    except Exception as e:
        payload = {
            "ok": False,
            "docx": None,
            "xlsx": None,
            "run_out": str(run_out),
            "safe_student": safe_name(args.student),
            "error": repr(e),
        }

    result_path.write_text(json.dumps(payload), encoding="utf-8")


if __name__ == "__main__":
    main()
