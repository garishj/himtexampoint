"""Pydantic request/response models shared across routers."""
from typing import List, Optional, Literal

from pydantic import BaseModel, Field, EmailStr, ConfigDict


class AdminLoginIn(BaseModel):
    email: EmailStr
    password: str


class AdminOut(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    email: str
    name: str


class BankSelection(BaseModel):
    bank_id: str
    count: int = 1


class TestIn(BaseModel):
    title: str
    description: str = ""
    question_count: int = 5
    ttr_seconds: int = 5
    answer_duration_seconds: int = 30
    total_duration_minutes: int = 30
    proctoring_enabled: bool = True
    batches: List[str] = []
    scheduled_start: Optional[str] = None  # ISO 8601 datetime (UTC)
    scheduled_end: Optional[str] = None
    question_selections: List[BankSelection] = []
    specific_question_ids: List[str] = []
    proctoring_config: dict = Field(default_factory=lambda: {
        "id_ocr": True,
        "env_scan_360": True,
        "webcam_recording": True,
        "screen_recording": True,
        "tab_switch_detection": True,
        "fullscreen_lockdown": True,
        "gaze_detection": True,
        "virtual_camera_detection": True,
        "audio_fingerprinting": True,
    })


class TestPatchIn(BaseModel):
    """Partial PATCH payload for `/admin/tests/{id}`. Every field is Optional —
    only the keys the client explicitly includes are persisted (`exclude_unset`),
    so PATCH never clobbers fields like `proctoring_config` back to defaults.
    `extra="ignore"` silently drops metadata fields the frontend may spread
    into the payload (id, created_by, attempts_count, …) so those don't 422.
    """
    model_config = ConfigDict(extra="ignore")

    title: Optional[str] = None
    description: Optional[str] = None
    question_count: Optional[int] = None
    ttr_seconds: Optional[int] = None
    answer_duration_seconds: Optional[int] = None
    total_duration_minutes: Optional[int] = None
    proctoring_enabled: Optional[bool] = None
    batches: Optional[List[str]] = None
    scheduled_start: Optional[str] = None
    scheduled_end: Optional[str] = None
    question_selections: Optional[List[BankSelection]] = None
    specific_question_ids: Optional[List[str]] = None
    proctoring_config: Optional[dict] = None


class QuestionBankIn(BaseModel):
    name: str
    description: str = ""


class QuestionIn(BaseModel):
    text: str
    key_concepts: List[str] = []
    ideal_answer: str = ""
    max_score: float = 10.0
    bank_id: Optional[str] = None


class InviteIn(BaseModel):
    email: EmailStr
    student_name: str
    batch: Optional[str] = None


class HumanGradeIn(BaseModel):
    scores: dict  # {answer_id: score}
    feedback: Optional[dict] = None  # {answer_id: text}
    # Optional AI-score overrides. When an admin corrects an AI score (e.g.,
    # the rubric got a fact wrong), we persist the new value + recompute
    # ai_total_score + final_score atomically so the ranksheet stays in
    # sync. Backwards-compatible: old clients that only send `scores` still
    # work exactly as before.
    ai_scores: Optional[dict] = None  # {answer_id: float}
    ai_feedback: Optional[dict] = None  # {answer_id: text}


class DisqualifyIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class ProctoringEventIn(BaseModel):
    type: Literal["tab_switch", "gaze_away", "secondary_voice", "virtual_camera", "fullscreen_exit", "window_blur"]
    severity: Literal["low", "medium", "high"] = "medium"
    details: str = ""
