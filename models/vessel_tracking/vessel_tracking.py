
from datetime import datetime

def normalize_ais_record(record):
    try:
        mmsi = str(record.get("MMSI", record.get("mmsi", ""))).strip()

        latitude = float(record.get("LAT", record.get("latitude")))
        longitude = float(record.get("LON", record.get("longitude")))

        speed = record.get("SOG", record.get("speed"))
        course = record.get("COG", record.get("course"))

        speed = float(speed) if speed is not None else None
        course = float(course) if course is not None else None

        if not mmsi.isdigit() or not (1 <= len(mmsi) <= 9):
            return None

        if not (-90 <= latitude <= 90):
            return None

        if not (-180 <= longitude <= 180):
            return None

        if speed is not None and not (0 <= speed <= 102.3):
            return None

        if course is not None and not (0 <= course <= 360):
            return None

        return {
            "mmsi": mmsi,
            "latitude": latitude,
            "longitude": longitude,
            "speed_knots": speed,
            "course_degrees": course,
            "timestamp": record.get("TIMESTAMP", record.get("timestamp"))
        }

    except (ValueError, TypeError):
        return None


def process_ais_records(records):
    vessels = {}

    for record in records:
        vessel = normalize_ais_record(record)

        if vessel is None:
            continue

        vessels[vessel["mmsi"]] = vessel

    return {
        "total_records": len(records),
        "valid_vessels": len(vessels),
        "vessels": list(vessels.values())
    }


import math

def calculate_distance_km(lat1, lon1, lat2, lon2):
    earth_radius = 6371

    lat1, lat2 = math.radians(lat1), math.radians(lat2)
    dlat = lat2 - lat1
    dlon = math.radians(lon2 - lon1)

    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(lat1) * math.cos(lat2)
        * math.sin(dlon / 2) ** 2
    )

    return 2 * earth_radius * math.asin(math.sqrt(a))


def compare_vessel_positions(previous, current):
    distance = calculate_distance_km(
        previous["latitude"], previous["longitude"],
        current["latitude"], current["longitude"]
    )

    return {
        "mmsi": current["mmsi"],
        "distance_moved_km": round(distance, 3),
        "previous_position": {
            "latitude": previous["latitude"],
            "longitude": previous["longitude"]
        },
        "current_position": {
            "latitude": current["latitude"],
            "longitude": current["longitude"]
        }
    }


from datetime import datetime

def calculate_movement_speed(previous, current):
    distance_km = calculate_distance_km(
        previous["latitude"], previous["longitude"],
        current["latitude"], current["longitude"]
    )

    previous_time = datetime.fromisoformat(previous["timestamp"])
    current_time = datetime.fromisoformat(current["timestamp"])

    elapsed_hours = (
        current_time - previous_time
    ).total_seconds() / 3600

    if elapsed_hours <= 0:
        return {
            "valid": False,
            "reason": "Invalid or non-increasing timestamps"
        }

    speed_kmh = distance_km / elapsed_hours
    speed_knots = speed_kmh / 1.852

    return {
        "valid": True,
        "distance_km": round(distance_km, 3),
        "elapsed_hours": round(elapsed_hours, 3),
        "speed_kmh": round(speed_kmh, 2),
        "speed_knots": round(speed_knots, 2)
    }


def validate_vessel_movement(previous, current, max_speed_knots=60):
    movement = calculate_movement_speed(previous, current)

    if not movement["valid"]:
        return {
            "status": "INVALID",
            "reason": movement["reason"]
        }

    if movement["speed_knots"] > max_speed_knots:
        return {
            "status": "REVIEW",
            "reason": "Reported movement exceeds configured speed threshold",
            "movement": movement
        }

    return {
        "status": "VALID",
        "movement": movement
    }


def build_vessel_history(records):
    history = {}

    for record in records:
        vessel = normalize_ais_record(record)

        if vessel is None:
            continue

        mmsi = vessel["mmsi"]
        history.setdefault(mmsi, []).append(vessel)

    for mmsi in history:
        history[mmsi].sort(
            key=lambda x: x["timestamp"] or ""
        )

    return history
