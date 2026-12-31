
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Any

from illegal_fishing import analyze_fishing_events

router = APIRouter(
    prefix="/api/v1/illegal-fishing",
    tags=["Illegal Fishing Detection"]
)

class FishingAnalysisRequest(BaseModel):
    events: list[dict[str, Any]]

@router.get("/health")
def illegal_fishing_health():
    return {
        "module": "Illegal Fishing Detection",
        "status": "available",
        "data_provider": "Global Fishing Watch",
        "assessment_type": "risk screening"
    }

@router.post("/analyze")
def analyze_illegal_fishing(request: FishingAnalysisRequest):
    try:
        if not request.events:
            raise HTTPException(
                status_code=400,
                detail="At least one fishing event is required."
            )

        results = analyze_fishing_events(request.events)

        return {
            "module": "Illegal Fishing Detection",
            "total_events": len(request.events),
            "results": results,
            "illegal_activity_confirmed": False,
            "notice": (
                "Risk-screening results are not proof of illegal activity. "
                "Further verification is required."
            )
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
