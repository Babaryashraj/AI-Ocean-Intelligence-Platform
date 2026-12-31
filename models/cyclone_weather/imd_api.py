
import requests
import os

IMD_BASE_URL = "https://api.imd.gov.in/api/v1"

def fetch_city_forecast(jwt_token, api_key, station_id=None):
    url = f"{IMD_BASE_URL}/cityforecast"

    headers = {
        "Authorization": f"Bearer {jwt_token}",
        "X-API-Key": api_key,
        "Accept": "application/json"
    }

    params = {}
    if station_id:
        params["id"] = station_id

    response = requests.get(
        url,
        headers=headers,
        params=params,
        timeout=30
    )

    response.raise_for_status()
    return response.json()
