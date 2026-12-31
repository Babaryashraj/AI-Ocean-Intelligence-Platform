
from fastapi import APIRouter, HTTPException, Query
from vessel_service import get_vessel_activity

router = APIRouter(
    prefix="/api/v1/vessels",
    tags=["Vessel Intelligence"]
)


@router.get("/fishing-activity")
def fishing_activity(
    start_date: str = Query(..., description="YYYY-MM-DD"),
    end_date: str = Query(..., description="YYYY-MM-DD"),
    flag: str = Query(None),
    limit: int = Query(100, ge=1, le=1000)
):
    try:
        result = get_vessel_activity(
            start_date=start_date,
            end_date=end_date,
            flags=[flag] if flag else None,
            limit=limit
        )
        return result

    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Fishing activity provider error: {str(error)}"
        )


@router.get("/health")
def vessel_health():
    return {
        "module": "Vessel Detection and Tracking",
        "status": "available",
        "data_provider": "Global Fishing Watch"
    }
