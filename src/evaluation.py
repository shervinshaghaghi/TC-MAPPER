from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document

from .loaders import load_pdf_text
from .parsing import normalize_case_id


# -----------------------------
# Normalization helpers
# -----------------------------

REQ_RE = re.compile(r"\bR\s*(\d{1,2})\b", re.IGNORECASE)
CASE_TOKEN_RE = re.compile(r"\bTC[\s_\-]*[A-Za-z0-9_]+\b", re.IGNORECASE)


def normalize_student_name(name: str) -> str:
    s = (name or "").strip()
    s = s.replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s)
    return s.upper()


def normalize_case_id_eval(case_id: str) -> str:
    c = normalize_case_id(case_id or "")
    c = c.replace(" ", "")
    c = re.sub(r"[-]+", "-", c)
    return c


def normalize_requirement_tokens(value: str) -> list[str]:
    """
    Turns strings like:
      'R1'
      'r1 + r2 + r3'
      'MIX: R3+R1'
      'c1 + c2'
      'OOB'
    into a canonical sorted list, for example:
      ['R1']
      ['R1', 'R2', 'R3']
      ['OOB']
    """
    raw = (value or "").strip().upper()
    raw = raw.replace("\xa0", " ")
    raw = re.sub(r"\s+", " ", raw)

    if not raw:
        return []

    if "OOB" in raw:
        return ["OOB"]

    # Accept C1 and R1 formats from older documents.
    raw = re.sub(r"\bC\s*(\d{1,2})\b", r"R\1", raw, flags=re.IGNORECASE)

    nums = [int(x) for x in re.findall(r"\bR\s*(\d{1,2})\b", raw, flags=re.IGNORECASE)]
    if not nums:
        return []

    out: list[str] = []
    seen = set()
    for n in sorted(nums):
        rid = f"R{n}"
        if rid not in seen:
            seen.add(rid)
            out.append(rid)
    return out


def requirement_tokens_to_text(tokens: list[str]) -> str:
    if not tokens:
        return ""
    if tokens == ["OOB"]:
        return "OOB"
    if len(tokens) == 1:
        return tokens[0]
    return " + ".join(tokens)


# -----------------------------
# Raw row normalization
# -----------------------------

def group_rows_to_cases(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Input rows may have repeated student+case rows:
      Daniel | TC01 | R1
      Daniel | TC01 | R2
      Daniel | TC01 | R3

    Output becomes one grouped case:
      Daniel | TC01 | [R1,R2,R3]
    """
    grouped: dict[tuple[str, str], dict[str, Any]] = {}

    for row in rows:
        student_display = (row.get("student") or "").strip()
        student_norm = normalize_student_name(student_display)
        case_id = normalize_case_id_eval(str(row.get("case_id", "") or ""))
        req_tokens = row.get("requirement_tokens") or []

        if not student_norm or not case_id or not req_tokens:
            continue

        key = (student_norm, case_id)
        if key not in grouped:
            grouped[key] = {
                "student": student_display or student_norm,
                "student_norm": student_norm,
                "case_id": case_id,
                "requirement_tokens": [],
                "requirement_text": "",
            }

        seen = set(grouped[key]["requirement_tokens"])
        for tok in req_tokens:
            if tok not in seen:
                grouped[key]["requirement_tokens"].append(tok)
                seen.add(tok)

    out: list[dict[str, Any]] = []
    for item in grouped.values():
        toks = item["requirement_tokens"]
        if toks != ["OOB"]:
            toks = sorted([t for t in toks if t != "OOB"], key=lambda x: int(x[1:]))
        item["requirement_tokens"] = toks
        item["requirement_text"] = requirement_tokens_to_text(toks)
        out.append(item)

    out.sort(key=lambda x: (x["student_norm"], x["case_id"]))
    return out


# -----------------------------
# DOCX parsing
# -----------------------------

def _cell_text(cell) -> str:
    return re.sub(r"\s+", " ", (cell.text or "").replace("\xa0", " ")).strip()


def _is_mapping_header(cells: list[str]) -> bool:
    low = [c.lower().strip() for c in cells]
    joined = " | ".join(low)
    has_student = "student" in joined
    has_case = ("case#" in joined) or ("caseid" in joined) or ("case id" in joined) or ("case #" in joined)
    has_req = ("requirementid" in joined) or ("requirement id" in joined)
    return has_student and has_case and has_req


def _parse_docx_tables(path: Path) -> list[dict[str, Any]]:
    doc = Document(str(path))
    rows: list[dict[str, Any]] = []

    for table in doc.tables:
        all_rows = [[_cell_text(c) for c in row.cells] for row in table.rows]
        if not all_rows:
            continue

        header = all_rows[0]
        if not _is_mapping_header(header):
            continue

        for raw in all_rows[1:]:
            if len(raw) < 3:
                continue

            student = raw[0].strip()
            case_id = raw[1].strip()
            req_text = raw[2].strip()

            req_tokens = normalize_requirement_tokens(req_text)
            if not student or not case_id or not req_tokens:
                continue

            rows.append(
                {
                    "student": student,
                    "case_id": case_id,
                    "requirement_tokens": req_tokens,
                    "source": "docx_table",
                }
            )

    return rows


# -----------------------------
# Text parsing fallback
# Handles loose DOCX/PDF text blocks.
# -----------------------------

STUDENT_LINE_RE = re.compile(
    r"\(?\s*Student\s*:\s*([^)]+?)\s*\)?\s*$",
    re.IGNORECASE,
)

ROW_INLINE_RE = re.compile(
    r"^\s*([A-ZÁÉÍÓÚÜÑ' .,-]+?)\s*\|\s*([A-Za-z0-9_\- ]+)\s*\|\s*([A-Za-z0-9+ :,]+)\s*$",
    re.IGNORECASE,
)

CASE_REQ_LINE_RE = re.compile(
    r"^\s*(TC[\w\-_ ]+)\s*[-—–:]\s*(.+?)\s*$",
    re.IGNORECASE,
)


def _parse_text_mapping_rows(text: str) -> list[dict[str, Any]]:
    """
    Fallback parser for paragraph-style content.

    Supports patterns like:
      Student | Case# | RequirementID
      NAME | TC01 | R1

    and also student-section lines like:
      (Student: DANIEL ...)
      TC01 - OOB
      TC03 — MIX: R1+R2
    """
    lines = [re.sub(r"\s+", " ", (x or "").replace("\xa0", " ")).strip() for x in (text or "").splitlines()]
    lines = [x for x in lines if x]

    rows: list[dict[str, Any]] = []
    current_student = ""

    in_pipe_block = False

    for line in lines:
        m_student = STUDENT_LINE_RE.search(line)
        if m_student:
            current_student = m_student.group(1).strip(" )(")
            in_pipe_block = False
            continue

        low = line.lower()
        if ("student" in low) and (("case#" in low) or ("caseid" in low) or ("case id" in low)) and ("requirement" in low):
            in_pipe_block = True
            continue

        if in_pipe_block and "|" in line:
            m_pipe = ROW_INLINE_RE.match(line)
            if m_pipe:
                student = m_pipe.group(1).strip() or current_student
                case_id = m_pipe.group(2).strip()
                req_text = m_pipe.group(3).strip()
                req_tokens = normalize_requirement_tokens(req_text)
                if student and case_id and req_tokens:
                    rows.append(
                        {
                            "student": student,
                            "case_id": case_id,
                            "requirement_tokens": req_tokens,
                            "source": "text_pipe_row",
                        }
                    )
                continue

        if current_student:
            m_case = CASE_REQ_LINE_RE.match(line)
            if m_case:
                case_id = m_case.group(1).strip()
                rest = m_case.group(2).strip()

                req_tokens = normalize_requirement_tokens(rest)
                if req_tokens:
                    rows.append(
                        {
                            "student": current_student,
                            "case_id": case_id,
                            "requirement_tokens": req_tokens,
                            "source": "text_case_line",
                        }
                    )
                    continue

                # handle lines like "TC03 - 8" from old docs
                nums = [int(x) for x in re.findall(r"\b(\d{1,2})\b", rest)]
                if nums:
                    req_tokens = [f"R{n}" for n in sorted(set(nums))]
                    rows.append(
                        {
                            "student": current_student,
                            "case_id": case_id,
                            "requirement_tokens": req_tokens,
                            "source": "text_case_line_numeric",
                        }
                    )

    return rows


# -----------------------------
# Public file parsers
# -----------------------------

def parse_reference_mapping_file(path: Path) -> list[dict[str, Any]]:
    """
    Returns grouped rows:
      {
        "student": "...",
        "student_norm": "...",
        "case_id": "TC01",
        "requirement_tokens": ["R1","R2"],
        "requirement_text": "R1 + R2",
      }
    """
    path = Path(path)
    ext = path.suffix.lower()

    raw_rows: list[dict[str, Any]] = []

    if ext == ".docx":
        raw_rows.extend(_parse_docx_tables(path))

        # Parse paragraph text to catch OOB/MIX notes outside tables.
        doc = Document(str(path))
        parts: list[str] = []
        for p in doc.paragraphs:
            t = (p.text or "").strip()
            if t:
                parts.append(t)
        raw_rows.extend(_parse_text_mapping_rows("\n".join(parts)))

    elif ext == ".pdf":
        pdf_text = load_pdf_text(path)
        raw_rows.extend(_parse_text_mapping_rows(pdf_text))

    else:
        raise ValueError(f"Unsupported mapping file type: {ext}")

    return group_rows_to_cases(raw_rows)


def extract_student_names(path: Path) -> list[str]:
    rows = parse_reference_mapping_file(path)
    names = sorted({r["student"] for r in rows if r.get("student")})
    return names


# -----------------------------
# Build grouped cases from fresh app result
# -----------------------------

def build_cases_from_mapping_result(result: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Converts current app output from run_mapping(...) into the same grouped shape
    used by parse_reference_mapping_file(...).
    """
    student = (result.get("student") or "").strip() or "STUDENT"
    rows_in = result.get("rows") or []

    raw_rows: list[dict[str, Any]] = []
    for row in rows_in:
        case_id = str(row.get("case_id", "") or "").strip()
        req_text = str(row.get("requirement_id", "") or "").strip()
        req_tokens = normalize_requirement_tokens(req_text)

        if not case_id or not req_tokens:
            continue

        raw_rows.append(
            {
                "student": student,
                "case_id": case_id,
                "requirement_tokens": req_tokens,
                "source": "app_result",
            }
        )

    return group_rows_to_cases(raw_rows)


# -----------------------------
# Student filtering
# -----------------------------

def find_student_rows(rows: list[dict[str, Any]], selected_student: str) -> list[dict[str, Any]]:
    wanted = normalize_student_name(selected_student)
    return [r for r in rows if r.get("student_norm") == wanted]


# -----------------------------
# Comparison
# -----------------------------

def compare_student_results(
    app_cases: list[dict[str, Any]],
    reference_cases: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Compares by case_id only, because student is already selected before this step.

    Scoring rule:
    - exact same set => MATCH, score 1.0
    - some overlap => PARTIAL, score = |intersection| / |union|
    - no overlap => MISMATCH, score 0.0

    This penalizes both:
    - missing requirements
    - extra requirements
    """
    app_by_case = {r["case_id"]: r for r in app_cases}
    ref_by_case = {r["case_id"]: r for r in reference_cases}

    all_case_ids = sorted(set(app_by_case) | set(ref_by_case))

    matches = 0
    partials = 0
    mismatches = 0
    only_in_app = 0
    only_in_reference = 0
    total_score = 0.0
    details: list[dict[str, Any]] = []

    def sort_key(x):
        if isinstance(x, str) and x.startswith("R") and x[1:].isdigit():
            return (0, int(x[1:]))
        return (1, str(x))

    for case_id in all_case_ids:
        app_row = app_by_case.get(case_id)
        ref_row = ref_by_case.get(case_id)

        if app_row and ref_row:
            app_tokens = app_row["requirement_tokens"]
            ref_tokens = ref_row["requirement_tokens"]

            app_set = set(app_tokens)
            ref_set = set(ref_tokens)

            intersection = sorted(app_set & ref_set, key=sort_key)
            union = sorted(app_set | ref_set, key=sort_key)

            case_score = (len(intersection) / len(union)) if union else 0.0
            total_score += case_score

            missing_from_app = [x for x in ref_tokens if x not in app_set]
            extra_in_app = [x for x in app_tokens if x not in ref_set]

            if app_set == ref_set:
                matches += 1
                status = "MATCH"
            elif intersection:
                partials += 1
                status = "PARTIAL"
            else:
                mismatches += 1
                status = "MISMATCH"

            details.append(
                {
                    "case_id": case_id,
                    "status": status,
                    "app_requirement": app_row["requirement_text"],
                    "reference_requirement": ref_row["requirement_text"],
                    "missing_from_app": " + ".join(missing_from_app),
                    "extra_in_app": " + ".join(extra_in_app),
                    "case_score_pct": round(case_score * 100, 2),
                }
            )

        elif app_row and not ref_row:
            only_in_app += 1
            details.append(
                {
                    "case_id": case_id,
                    "status": "ONLY_IN_APP",
                    "app_requirement": app_row["requirement_text"],
                    "reference_requirement": "",
                    "missing_from_app": "",
                    "extra_in_app": "",
                    "case_score_pct": 0.0,
                }
            )

        elif ref_row and not app_row:
            only_in_reference += 1
            details.append(
                {
                    "case_id": case_id,
                    "status": "ONLY_IN_REFERENCE",
                    "app_requirement": "",
                    "reference_requirement": ref_row["requirement_text"],
                    "missing_from_app": "",
                    "extra_in_app": "",
                    "case_score_pct": 0.0,
                }
            )

    compared_cases = matches + partials + mismatches
    accuracy_pct = round((total_score / compared_cases) * 100, 2) if compared_cases else 0.0

    return {
        "summary": {
            "compared_cases": compared_cases,
            "matches": matches,
            "partials": partials,
            "mismatches": mismatches,
            "only_in_app": only_in_app,
            "only_in_reference": only_in_reference,
            "accuracy_pct": accuracy_pct,
            "total_score": round(total_score, 4),
        },
        "details": details,
    }
