from typing import Optional

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Case(Base):
    __tablename__ = "cases"

    case_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_name: Mapped[str] = mapped_column(String(200))
    patient_first: Mapped[str] = mapped_column(String(100), default="")
    patient_last: Mapped[str] = mapped_column(String(100), default="")
    dob: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    physician: Mapped[str] = mapped_column(String(100), default="")
    study_date: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    file_path: Mapped[str] = mapped_column(Text, default="")
    file_type: Mapped[str] = mapped_column(String(20), default="")
    frame_count: Mapped[int] = mapped_column(Integer, default=0)
    fps: Mapped[float] = mapped_column(Float, default=0.0)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String(26), default="")
    updated_at: Mapped[str] = mapped_column(String(26), default="")


class TuningSettings(Base):
    __tablename__ = "tuning_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.case_id"))
    brightness: Mapped[int] = mapped_column(Integer, default=0)
    contrast: Mapped[int] = mapped_column(Integer, default=10)
    black_level: Mapped[int] = mapped_column(Integer, default=-5)
    gamma: Mapped[float] = mapped_column(Float, default=1.0)
    is_factory_default: Mapped[bool] = mapped_column(Boolean, default=False)
    saved_at: Mapped[str] = mapped_column(String(26), default="")


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(String(36), ForeignKey("cases.case_id"))
    lvef_mean: Mapped[float] = mapped_column(Float, default=0.0)
    edv_mean: Mapped[float] = mapped_column(Float, default=0.0)
    esv_mean: Mapped[float] = mapped_column(Float, default=0.0)
    per_beat_json: Mapped[str] = mapped_column(Text, default="[]")
    lv_sizes_json: Mapped[str] = mapped_column(Text, default="[]")
    ed_frame_idx: Mapped[int] = mapped_column(Integer, default=0)
    es_frame_idx: Mapped[int] = mapped_column(Integer, default=0)
    model_version: Mapped[str] = mapped_column(String(50), default="stub-v1")
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    is_a4c: Mapped[bool] = mapped_column(Boolean, default=True)
    mask_path: Mapped[Optional[str]] = mapped_column(String(512), nullable=True, default=None)
    created_at: Mapped[str] = mapped_column(String(26), default="")
