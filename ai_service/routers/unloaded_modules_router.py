"""Honest status endpoint for Module 9 (Coral Health / Disease).

Modules 5 (Coral Bleaching) and 10 (Marine Animals) are now loaded and served
directly in `ai_service/main.py`. Module 9 remains explicitly separate because
no standalone multi-class coral disease checkpoint is bundled or verified yet.
"""

from __future__ import annotations

from fastapi import APIRouter

from config import CORAL_HEALTH_MODEL_DIR

router = APIRouter(tags=["Pending Model Modules"])


@router.get("/api/v1/coral-health/health")
def coral_health_status():
    exists = CORAL_HEALTH_MODEL_DIR.exists() and any(CORAL_HEALTH_MODEL_DIR.iterdir())
    return {
        "module": "Coral Health / Condition Classification",
        "status": "assets_found" if exists else "model_not_selected",
        "directory": "models/coral_health/",
        "assets_present": exists,
        "note": (
            "Distinct from Coral Reef Segmentation (Module 4) and Coral Bleaching "
            "(Module 5, healthy vs bleached hard coral). No open, verified pretrained "
            "multi-class coral disease image classifier (e.g., black band, white band, "
            "SCTLD) is bundled. Existing overlapping binary bleaching checkpoints "
            "(such as prithivMLmods/Coral-Health) are intentionally NOT duplicated here, "
            "and segmentation outputs are NOT relabeled as disease classification."
        ),
    }
