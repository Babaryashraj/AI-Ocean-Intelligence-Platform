
import json
import os
from datetime import datetime, timezone

import gfw_api


def get_vessel_activity(start_date, end_date, flags=None, limit=100):
    response = gfw_api.get_fishing_events(
        start_date=start_date,
        end_date=end_date,
        flags=flags,
        limit=limit,
        offset=0
    )

    raw_events = response.get("entries", [])

    records = []

    for event in raw_events:
        vessel = gfw_api.normalize_fishing_event(event)
        screening = gfw_api.screen_fishing_risk(event)

        records.append({
            **vessel,
            "screening": screening
        })

    return {
        "source": "Global Fishing Watch",
        "dataset": response.get("metadata", {}).get("datasets"),
        "date_range": {
            "start": start_date,
            "end": end_date
        },
        "total_matching_events": response.get("total", 0),
        "events_retrieved": len(records),
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "records": records
    }


def save_vessel_activity(data, output_dir):
    os.makedirs(output_dir, exist_ok=True)

    path = os.path.join(
        output_dir, "gfw_activity_snapshot.json"
    )

    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=4)

    return path
