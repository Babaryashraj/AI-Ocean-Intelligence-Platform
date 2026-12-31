
import requests

BASE_URL = "https://gateway.api.globalfishingwatch.org/v3"

def get_token():
    import os

    token = os.environ.get("GFW_API_TOKEN")

    if not token:
        try:
            from google.colab import userdata
            token = userdata.get("GFW_API_TOKEN")
        except Exception:
            token = None

    if not token:
        raise ValueError("GFW API token not configured")

    return token

def search_vessel(imo):
    url = f"{BASE_URL}/vessels/search"

    headers = {
        "Authorization": f"Bearer {get_token()}"
    }

    params = {
        "query": str(imo),
        "datasets[0]": "public-global-vessel-identity:latest"
    }

    response = requests.get(
        url, headers=headers, params=params, timeout=30
    )
    response.raise_for_status()
    return response.json()

def get_vessel_identity(imo):
    data = search_vessel(imo)
    entries = data.get("entries", [])

    if not entries:
        return None

    info = (entries[0].get("registryInfo") or [{}])[0]

    return {
        "name": info.get("shipname"),
        "mmsi": info.get("ssvid"),
        "imo": info.get("imo"),
        "flag": info.get("flag")
    }


def get_fishing_events(start_date, end_date, flags=None, limit=100, offset=0):
    """
    Retrieve fishing events from Global Fishing Watch.
    Dates use YYYY-MM-DD format.
    """
    if limit < 1 or offset < 0:
        raise ValueError("Invalid limit or offset")

    url = f"{BASE_URL}/events"

    headers = {
        "Authorization": f"Bearer {get_token()}",
        "Content-Type": "application/json"
    }

    payload = {
        "datasets": ["public-global-fishing-events:latest"],
        "startDate": start_date,
        "endDate": end_date
    }

    if flags:
        payload["flags"] = flags

    params = {
        "limit": limit,
        "offset": offset
    }

    response = requests.post(
        url,
        headers=headers,
        params=params,
        json=payload,
        timeout=60
    )

    response.raise_for_status()
    return response.json()


def normalize_fishing_event(event):
    """Convert a GFW fishing event into a consistent project record."""
    vessel = event.get("vessel") or {}
    position = event.get("position") or {}
    fishing = event.get("fishing") or {}

    return {
        "event_id": event.get("id"),
        "event_type": event.get("type"),
        "start": event.get("start"),
        "end": event.get("end"),
        "vessel_id": vessel.get("id"),
        "vessel_name": vessel.get("name"),
        "mmsi": vessel.get("ssvid"),
        "flag": vessel.get("flag"),
        "latitude": position.get("lat"),
        "longitude": position.get("lon"),
        "average_speed_knots": fishing.get("averageSpeedKnots"),
        "total_distance_km": fishing.get("totalDistanceKm"),
        "potential_risk": fishing.get("potentialRisk"),
        "authorization_status": fishing.get(
            "vesselPublicAuthorizationStatus"
        )
    }


def screen_fishing_risk(event):
    """
    Preliminary screening only.
    A risk indicator is not proof of illegal fishing.
    """
    fishing = event.get("fishing") or {}
    regions = event.get("regions") or {}

    potential_risk = fishing.get("potentialRisk")
    authorization = fishing.get("vesselPublicAuthorizationStatus")

    mpa_areas = regions.get("mpa", [])
    no_take_areas = regions.get("mpaNoTake", [])

    indicators = []

    if potential_risk is True:
        indicators.append("GFW potential-risk indicator")

    if authorization == "not_matching_relevant_public_authorization":
        indicators.append("No matching relevant public authorization")

    if mpa_areas:
        indicators.append("Fishing event associated with an MPA region")

    if no_take_areas:
        indicators.append("Fishing event associated with an MPA no-take region")

    if indicators:
        status = "REVIEW_REQUIRED"
    else:
        status = "NO_FLAG_FROM_AVAILABLE_INDICATORS"

    return {
        "event_id": event.get("id"),
        "vessel_name": (event.get("vessel") or {}).get("name"),
        "mmsi": (event.get("vessel") or {}).get("ssvid"),
        "screening_status": status,
        "risk_indicators": indicators,
        "is_illegal": None
    }
