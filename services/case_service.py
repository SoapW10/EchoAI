import json
import os
import uuid
import datetime
from typing import Optional

import numpy as np

from db.database import get_session
from db.models import Case, TuningSettings, AnalysisResult

# Directory where per-case mask arrays are stored as .npy files.
_MASKS_DIR = os.path.join(os.path.expanduser("~"), ".echoai", "masks")


def create_case(
    case_name: str,
    patient_first: str,
    patient_last: str,
    dob: str,
    physician: str,
    study_date: str,
    file_path: str,
    file_type: str,
    frame_count: int,
    fps: float,
    notes: str = "",
) -> Case:
    """Create a new case record and save it to the database."""
    now = datetime.datetime.utcnow().isoformat()
    case = Case(
        case_id=str(uuid.uuid4()),
        case_name=case_name,
        patient_first=patient_first,
        patient_last=patient_last,
        dob=dob,
        physician=physician,
        study_date=study_date,
        file_path=file_path,
        file_type=file_type,
        frame_count=frame_count,
        fps=fps,
        notes=notes,
        created_at=now,
        updated_at=now,
    )
    with get_session() as session:
        session.add(case)
        session.commit()
        session.refresh(case)
    return case


def get_case(case_id: str) -> Optional[Case]:
    """Return the Case with the given case_id, or None if not found."""
    with get_session() as session:
        case = session.query(Case).filter(Case.case_id == case_id).first()
    return case


def list_cases(search: str = "") -> list:
    """Return all cases ordered by created_at descending.

    If search is non-empty, filter to rows where case_name, patient_first,
    patient_last, or physician contains the search string (case-insensitive).
    """
    with get_session() as session:
        query = session.query(Case)
        if search:
            pattern = f"%{search}%"
            query = query.filter(
                Case.case_name.ilike(pattern)
                | Case.patient_first.ilike(pattern)
                | Case.patient_last.ilike(pattern)
                | Case.physician.ilike(pattern)
            )
        cases = query.order_by(Case.created_at.desc()).all()
    return cases


def update_case(case_id: str, **kwargs) -> Optional[Case]:
    """Update fields on an existing case.  Returns the updated Case or None."""
    with get_session() as session:
        case = session.query(Case).filter(Case.case_id == case_id).first()
        if case is None:
            return None
        for field, value in kwargs.items():
            setattr(case, field, value)
        case.updated_at = datetime.datetime.utcnow().isoformat()
        session.commit()
        session.refresh(case)
    return case


def delete_case(case_id: str) -> bool:
    """Delete a case and its associated tuning/analysis records.

    Cascade deletion assumes the ORM relationships are configured with
    cascade='all, delete-orphan', or we delete child records manually here.
    Returns True if a case was deleted, False if it was not found.
    """
    with get_session() as session:
        case = session.query(Case).filter(Case.case_id == case_id).first()
        if case is None:
            return False
        # Delete child records explicitly in case cascade is not configured.
        session.query(TuningSettings).filter(
            TuningSettings.case_id == case_id
        ).delete(synchronize_session=False)
        session.query(AnalysisResult).filter(
            AnalysisResult.case_id == case_id
        ).delete(synchronize_session=False)
        session.delete(case)
        session.commit()
    return True


def save_tuning(
    case_id: str,
    brightness: int,
    contrast: int,
    black_level: int,
    gamma: float,
    is_factory_default: bool = False,
) -> TuningSettings:
    """Persist a TuningSettings record and return it."""
    tuning = TuningSettings(
        case_id=case_id,
        brightness=brightness,
        contrast=contrast,
        black_level=black_level,
        gamma=gamma,
        is_factory_default=is_factory_default,
    )
    with get_session() as session:
        session.add(tuning)
        session.commit()
        session.refresh(tuning)
    return tuning


def get_tuning(case_id: str, factory_default: bool = False) -> Optional[TuningSettings]:
    """Return TuningSettings for a case.

    If factory_default is True, return the row where is_factory_default=True.
    Otherwise return the most recently added row where is_factory_default=False.
    Returns None when no matching record exists.
    """
    with get_session() as session:
        query = session.query(TuningSettings).filter(
            TuningSettings.case_id == case_id,
            TuningSettings.is_factory_default == factory_default,
        )
        if factory_default:
            tuning = query.first()
        else:
            # Most recent non-default: rely on auto-increment primary key
            # ordering if no explicit timestamp column exists on TuningSettings.
            tuning = query.order_by(TuningSettings.id.desc()).first()
    return tuning


def save_analysis(case_id: str, result: dict) -> AnalysisResult:
    """Persist an AnalysisResult derived from the result dict and return it.

    Expected result keys:
        lvef_mean, edv_mean, esv_mean, per_beat (list), lv_sizes (list),
        ed_frame_idx, es_frame_idx, model_version, confidence, is_a4c
    Optional result keys:
        lv_masks  : (N, H, W) bool ndarray — saved to disk as .npy if present
    """
    # Save lv_masks to disk if provided so they can be restored on case re-open.
    mask_path = None
    lv_masks = result.get("lv_masks")
    if lv_masks is not None:
        try:
            os.makedirs(_MASKS_DIR, exist_ok=True)
            mask_filename = f"{case_id}.npy"
            mask_path = os.path.join(_MASKS_DIR, mask_filename)
            np.save(mask_path, lv_masks.astype(np.bool_))
        except Exception:
            mask_path = None  # non-fatal — fall back to ellipse on reload

    analysis = AnalysisResult(
        case_id=case_id,
        lvef_mean=result["lvef_mean"],
        edv_mean=result["edv_mean"],
        esv_mean=result["esv_mean"],
        per_beat_json=json.dumps(result["per_beat"]),
        lv_sizes_json=json.dumps(result["lv_sizes"]),
        ed_frame_idx=result["ed_frame_idx"],
        es_frame_idx=result["es_frame_idx"],
        model_version=result["model_version"],
        confidence=result["confidence"],
        is_a4c=result["is_a4c"],
        mask_path=mask_path,
        created_at=datetime.datetime.utcnow().isoformat(),
    )
    with get_session() as session:
        session.add(analysis)
        session.commit()
        session.refresh(analysis)
    return analysis


def get_analysis(case_id: str) -> Optional[AnalysisResult]:
    """Return the most recent AnalysisResult for a case, or None."""
    with get_session() as session:
        analysis = (
            session.query(AnalysisResult)
            .filter(AnalysisResult.case_id == case_id)
            .order_by(AnalysisResult.id.desc())
            .first()
        )
    return analysis
