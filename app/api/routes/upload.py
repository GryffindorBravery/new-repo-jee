"""POST /api/upload/cutoffs — Replace the cutoffs reference dataset.

This is an admin/data-management endpoint: it accepts a CSV/XLSX in the
JEE cutoffs shape (Institute, Academic Program Name, Quota, Seat Type,
Gender, Opening Rank, Closing Rank — see app/core/data_loader.py), validates
it, backs up the current dataset, replaces data/JEE_2025_Cutoffs.xlsx, and
hot-reloads the in-memory DataBundle so /predict immediately uses the new
data.

Column matching is hybrid (static alias/fuzzy matching, with an LLM fallback
for anything ambiguous) — see app/core/cutoffs_resolver.py.

This endpoint does NOT run predictions itself. Predictions always go through
POST /predict, which already implements the three-tier pipeline:
  - algorithm only            (ENABLE_LLM=false, ENABLE_WEB_SEARCH=false)
  - algorithm + LLM            (ENABLE_LLM=true,  ENABLE_WEB_SEARCH=false)
  - algorithm + LLM + search   (ENABLE_LLM=true,  ENABLE_WEB_SEARCH=true)
"""
from __future__ import annotations

import io
import logging
import shutil
from datetime import datetime, timezone

import pandas as pd
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.config import settings
from app.core.cutoffs_resolver import (
    ColumnResolution,
    rename_to_canonical,
    resolve_cutoffs_columns,
)
from app.core.data_loader import reload_data

router = APIRouter()
logger = logging.getLogger(__name__)

MAX_ROWS = 50_000  # sanity cap; the bundled dataset is ~2.4k rows
BACKUP_DIR_NAME = "_cutoffs_backups"


def _resolution_payload(resolution: ColumnResolution) -> dict:
    return {
        "mapping": resolution.mapping,
        "method": resolution.method,
        "llm_used": resolution.llm_used,
        "llm_source": resolution.llm_source,
        "notes": resolution.notes,
    }


def _validate_row_quality(df: pd.DataFrame) -> list[str]:
    """Sanity checks beyond column presence. Returns a list of warnings (non-fatal)."""
    warnings: list[str] = []

    opening = pd.to_numeric(df["Opening Rank"], errors="coerce")
    closing = pd.to_numeric(df["Closing Rank"], errors="coerce")

    n_bad_opening = opening.isna().sum()
    n_bad_closing = closing.isna().sum()
    if n_bad_opening:
        warnings.append(f"{n_bad_opening} row(s) have a non-numeric Opening Rank (will be treated as 0).")
    if n_bad_closing:
        warnings.append(f"{n_bad_closing} row(s) have a non-numeric Closing Rank (will be treated as 0).")

    valid_mask = opening.notna() & closing.notna()
    inverted = (opening[valid_mask] > closing[valid_mask]).sum()
    if inverted:
        warnings.append(f"{inverted} row(s) have Opening Rank > Closing Rank — double-check these.")

    for col in ("Institute", "Academic Program Name"):
        n_blank = df[col].astype(str).str.strip().eq("").sum()
        if n_blank:
            warnings.append(f"{n_blank} row(s) have a blank '{col}'.")

    return warnings


@router.post("/upload/cutoffs")
async def upload_cutoffs(file: UploadFile = File(...)):
    """Validate + replace the cutoffs reference dataset used by /predict.

    Column names don't need to match exactly — see cutoffs_resolver for the
    static + LLM-assisted matching strategy. Any unresolved required field
    results in a 400 with a specific, actionable message. If a per-student
    rank file is uploaded by mistake, a friendly redirect message is returned
    instead.
    """
    content = await file.read()
    filename = file.filename or ""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if ext not in ("csv", "xlsx", "xls"):
        raise HTTPException(400, "Only CSV or XLSX files are supported.")

    try:
        if ext == "csv":
            df = pd.read_csv(io.BytesIO(content))
        else:
            df = pd.read_excel(io.BytesIO(content))
    except Exception as e:
        raise HTTPException(400, f"Could not parse file: {e}")

    if df.empty or len(df.columns) == 0:
        raise HTTPException(400, "The uploaded file has no data.")

    if len(df) > MAX_ROWS:
        raise HTTPException(400, f"File has {len(df)} rows — the limit is {MAX_ROWS}.")

    # ── Hybrid static + dynamic column resolution ──────────────────────────
    resolution = resolve_cutoffs_columns(df)

    if resolution.is_student_file:
        raise HTTPException(
            400,
            "This looks like a per-student rank list (jee_mains_rank / "
            "gender / home_state), not a cutoffs reference file. This page "
            "updates the institute cutoffs dataset — for a student's college "
            "predictions, use the Predict page instead.",
        )

    if resolution.unresolved_required:
        detail = {
            "message": (
                "Couldn't confidently match column(s) for: "
                f"{', '.join(resolution.unresolved_required)}. "
                "Expected something like: Institute, Academic Program Name, "
                "Quota, Seat Type, Gender, Opening Rank, Closing Rank."
            ),
            "unresolved_required": resolution.unresolved_required,
            "available_columns": [str(c) for c in df.columns],
            "resolution": _resolution_payload(resolution),
        }
        raise HTTPException(400, detail)

    # ── Normalize to canonical column names + validate row quality ────────
    canonical_df = rename_to_canonical(df, resolution)
    quality_warnings = _validate_row_quality(canonical_df)

    # ── Backup current dataset, then write the new one ─────────────────────
    target_path = settings.cutoffs_xlsx
    backup_path = None
    try:
        if target_path.exists():
            backup_dir = target_path.parent / BACKUP_DIR_NAME
            backup_dir.mkdir(exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            backup_path = backup_dir / f"{target_path.stem}.{stamp}{target_path.suffix}"
            shutil.copy2(target_path, backup_path)

        canonical_df.to_excel(target_path, index=False)
    except Exception as e:
        logger.error("Failed to write new cutoffs file: %s", e, exc_info=True)
        raise HTTPException(500, f"Failed to save the new dataset: {e}")

    # ── Hot-reload the in-memory DataBundle so /predict uses it immediately ─
    try:
        bundle = reload_data()
    except Exception as e:
        logger.error("Failed to reload data after upload: %s", e, exc_info=True)
        # Best-effort rollback so the app isn't left in a broken state.
        if backup_path is not None:
            shutil.copy2(backup_path, target_path)
            reload_data()
        raise HTTPException(
            500,
            f"The new dataset failed to load ({e}) — reverted to the previous dataset.",
        )

    return {
        "status": "success",
        "rows_loaded": len(bundle.cutoffs),
        "institutes": len({r.institute for r in bundle.cutoffs}),
        "programs": len({r.program for r in bundle.cutoffs}),
        "backup_created": str(backup_path) if backup_path else None,
        "column_resolution": _resolution_payload(resolution),
        "quality_warnings": quality_warnings,
    }
