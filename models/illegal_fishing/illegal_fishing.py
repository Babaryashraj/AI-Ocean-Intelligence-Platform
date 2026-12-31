
def analyze_fishing_event(event):
    """
    Preliminary illegal-fishing risk screening.
    Indicators require independent verification.
    They do not prove illegal activity.
    """

    vessel = event.get("vessel") or {}
    fishing = event.get("fishing") or {}
    regions = event.get("regions") or {}

    indicators = []
    verification_required = []

    # 1. Provider risk indicator
    if fishing.get("potentialRisk") is True:
        indicators.append("GFW_POTENTIAL_RISK")

    # 2. Public authorization mismatch
    authorization = fishing.get(
        "vesselPublicAuthorizationStatus"
    )

    if authorization == "not_matching_relevant_public_authorization":
        indicators.append("AUTHORIZATION_MISMATCH")
        verification_required.append(
            "Check applicable fishing authorization records"
        )

    # 3. Protected-area association
    mpa = regions.get("mpa") or []
    no_take = regions.get("mpaNoTake") or []

    if mpa:
        indicators.append("MPA_REGION_ASSOCIATION")
        verification_required.append(
            "Verify event coordinates against official MPA boundaries"
        )

    if no_take:
        indicators.append("NO_TAKE_REGION_ASSOCIATION")
        verification_required.append(
            "Verify spatial overlap and applicable restrictions"
        )

    # 4. Missing or incomplete information
    if not vessel.get("ssvid"):
        verification_required.append("Verify vessel identity")

    if not event.get("position"):
        verification_required.append("Verify event coordinates")

    if indicators:
        status = "REVIEW_REQUIRED"
    else:
        status = "NO_FLAG_FROM_AVAILABLE_INDICATORS"

    return {
        "event_id": event.get("id"),
        "vessel": {
            "name": vessel.get("name"),
            "mmsi": vessel.get("ssvid"),
            "flag": vessel.get("flag")
        },
        "event_type": event.get("type"),
        "event_start": event.get("start"),
        "event_end": event.get("end"),
        "position": event.get("position"),
        "indicators": indicators,
        "verification_required": verification_required,
        "screening_status": status,
        "illegal_activity_confirmed": False,
        "assessment_note": (
            "Preliminary screening only. "
            "Indicators do not establish an offence."
        )
    }


def analyze_fishing_events(events):
    results = [
        analyze_fishing_event(event)
        for event in events
    ]

    return {
        "total_events": len(results),
        "review_required": sum(
            r["screening_status"] == "REVIEW_REQUIRED"
            for r in results
        ),
        "no_flag": sum(
            r["screening_status"] == "NO_FLAG_FROM_AVAILABLE_INDICATORS"
            for r in results
        ),
        "results": results
    }
