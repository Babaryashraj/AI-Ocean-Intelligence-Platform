
import os
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from pymongo import ASCENDING, DESCENDING
from storage import get_mongo_database

from illegal_fishing import analyze_fishing_events

router = APIRouter(
    prefix="/api/v1/illegal-fishing",
    tags=["Illegal Fishing MongoDB"]
)

class FishingEventsRequest(BaseModel):
    events: list[dict[str, Any]] = Field(min_length=1)

def get_collection():
    collection = get_mongo_database()["illegal_fishing_assessments"]

    collection.create_index(
        [("event_id", ASCENDING)],
        unique=True
    )

    return collection

@router.post("/save")
def save_fishing_assessments(request: FishingEventsRequest):
    try:
        analysis = analyze_fishing_events(request.events)
        records = analysis.get("results", [])

        if not records:
            raise HTTPException(
                status_code=422,
                detail="No assessment records were produced."
            )

        collection = get_collection()
        inserted = 0
        updated = 0
        skipped = 0

        for item in records:
            event_id = item.get("event_id")

            if not event_id:
                skipped += 1
                continue

            now = datetime.now(timezone.utc)

            document = {
                **item,
                "event_id": event_id,
                "data_provider": "Global Fishing Watch",
                "saved_at": now
            }

            result = collection.update_one(
                {"event_id": event_id},
                {
                    "$set": document,
                    "$setOnInsert": {
                        "first_saved_at": now
                    }
                },
                upsert=True
            )

            if result.upserted_id:
                inserted += 1
            elif result.modified_count:
                updated += 1

        return {
            "status": "success",
            "total_assessed": len(records),
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
            "total_documents": collection.count_documents({}),
            "illegal_activity_confirmed": False,
            "notice": (
                "Risk-screening results are not proof of illegal activity."
            )
        }

    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Assessment save failed: {type(exc).__name__}: {str(exc)[:300]}"
        )

@router.get("/history")
def get_fishing_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100)
):
    try:
        collection = get_collection()

        total = collection.count_documents({})
        skip = (page - 1) * page_size

        documents = list(
            collection.find(
                {},
                {"_id": 0}
            )
            .sort("saved_at", DESCENDING)
            .skip(skip)
            .limit(page_size)
        )

        # Convert MongoDB datetime values into JSON-safe strings.
        for doc in documents:
            for key, value in list(doc.items()):
                if isinstance(value, datetime):
                    doc[key] = value.isoformat()

        return {
            "status": "success",
            "page": page,
            "page_size": page_size,
            "total_documents": total,
            "total_pages": (total + page_size - 1) // page_size,
            "records": documents
        }

    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"History retrieval failed: {type(exc).__name__}: {str(exc)[:300]}"
        )
