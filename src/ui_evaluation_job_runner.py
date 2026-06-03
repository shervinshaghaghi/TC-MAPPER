from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from src.config import LLMConfig
from src.evaluation import (
    build_cases_from_mapping_result,
    compare_student_results,
    find_student_rows,
    parse_reference_mapping_file,
)
from src.mapper import run_mapping


def write_status(status_path: Path, step: int, total_steps: int, message: str) -> None:
    status_path.write_text(
        json.dumps(
            {
                "step": step,
                "total_steps": total_steps,
                "message": message,
            }
        ),
        encoding="utf-8",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mapping-student", required=True)
    ap.add_argument("--selected-student", required=True)
    ap.add_argument("--student-file", required=True)
    ap.add_argument("--reference-file", required=True)
    ap.add_argument("--spec-path", required=True)
    ap.add_argument("--prompt-path", required=True)
    ap.add_argument("--run-out", required=True)
    ap.add_argument("--backend", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--url", default="")
    ap.add_argument("--timeout-sec", required=True, type=int)
    ap.add_argument("--status-path", required=True)
    ap.add_argument("--result-path", required=True)
    args = ap.parse_args()

    run_out = Path(args.run_out)
    status_path = Path(args.status_path)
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
        write_status(status_path, 1, 3, "Generating mapping from the student file...")
        result, out_docx, out_xlsx = run_mapping(
            student=args.mapping_student,
            student_file=Path(args.student_file),
            spec_path=Path(args.spec_path),
            prompt_path=Path(args.prompt_path),
            out_dir=run_out,
            llm_cfg=cfg,
        )

        write_status(status_path, 2, 3, "Reading and matching the reference file...")
        app_cases = build_cases_from_mapping_result(result)
        reference_rows = parse_reference_mapping_file(Path(args.reference_file))
        student_reference = find_student_rows(reference_rows, args.selected_student)

        write_status(status_path, 3, 3, "Comparing generated results with the reference...")
        comparison = compare_student_results(app_cases, student_reference)

        payload = {
            "ok": True,
            "summary": comparison["summary"],
            "details": comparison["details"],
            "out_docx": str(out_docx) if out_docx else "",
            "out_xlsx": str(out_xlsx) if out_xlsx else "",
            "run_out": str(run_out),
            "error": "",
        }
    except Exception as e:
        payload = {
            "ok": False,
            "summary": None,
            "details": None,
            "out_docx": "",
            "out_xlsx": "",
            "run_out": str(run_out),
            "error": repr(e),
        }

    result_path.write_text(json.dumps(payload), encoding="utf-8")


if __name__ == "__main__":
    main()
