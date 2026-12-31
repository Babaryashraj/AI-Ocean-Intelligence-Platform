
def normalize_value(value):
    if value is None:
        return None
    text = str(value).strip()
    if text.upper() in ("", "NA", "N/A", "NIL", "NULL", "NONE"):
        return None
    return text

def warning_level(color):
    color = (normalize_value(color) or "").lower()

    levels = {
        "green": ("LOW", 0),
        "yellow": ("MODERATE", 1),
        "orange": ("HIGH", 2),
        "red": ("SEVERE", 3)
    }
    return levels.get(color, ("UNKNOWN", -1))

def process_station(record):
    if not isinstance(record, dict):
        return None

    days = []

    for day in range(1, 8):
        if day == 1:
            forecast = record.get("Todays_Forecast")
            maximum = record.get("Todays_Forecast_Max_Temp")
            minimum = record.get("Todays_Forecast_Min_temp")
        else:
            forecast = record.get(f"Day_{day}_Forecast")
            maximum = record.get(f"Day_{day}_Max_Temp")
            minimum = record.get(f"Day_{day}_Min_temp")

        warning = record.get(f"Day_{day}_Warning")
        color = record.get(f"Day_{day}_Warning_Color")

        level, severity = warning_level(color)

        days.append({
            "day": day,
            "maximum_temperature": normalize_value(maximum),
            "minimum_temperature": normalize_value(minimum),
            "forecast": normalize_value(forecast),
            "warning": normalize_value(warning),
            "warning_color": normalize_value(color),
            "risk_level": level
        })

    valid_levels = [
        warning_level(day["warning_color"])[1]
        for day in days
        if warning_level(day["warning_color"])[1] >= 0
    ]

    overall_severity = max(valid_levels) if valid_levels else -1

    overall = {
        0: "LOW",
        1: "MODERATE",
        2: "HIGH",
        3: "SEVERE"
    }.get(overall_severity, "UNKNOWN")

    return {
        "station": normalize_value(record.get("Station_Name")),
        "station_code": normalize_value(record.get("Station_Code")),
        "date": normalize_value(record.get("Date")),
        "overall_risk_level": overall,
        "forecast_days": days
    }

def process_forecast(data):
    if isinstance(data, dict):
        records = [data]
    elif isinstance(data, list):
        records = data
    else:
        raise ValueError("IMD response must be a dictionary or list")

    return [
        result
        for record in records
        if (result := process_station(record)) is not None
    ]

def find_station(data, station_name=None, station_code=None):
    results = process_forecast(data)

    for station in results:
        name_match = (
            station_name is not None
            and station["station"]
            and station["station"].lower() == station_name.lower()
        )
        code_match = (
            station_code is not None
            and station["station_code"] == str(station_code)
        )

        if name_match or code_match:
            return station

    return None
