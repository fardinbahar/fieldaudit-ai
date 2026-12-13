"""On-demand Places API (New) access. No review cache or persistence."""
import calendar
import re
from datetime import datetime
from access import reserve

import requests
from settings import setting

from standards import ADDRESS, LOCATION, PLACE_ID, ZONE

ATLANTA = ZONE
BASE = "https://places.googleapis.com/v1/places"
FIELDS = ("id", "displayName", "formattedAddress", "googleMapsUri", "attributions", "reviews", "rating", "userRatingCount", "reviewSummary")


class PlacesError(Exception):
    pass


def normalize(value):
    words = re.findall(r"[a-z0-9]+", value.lower())
    aliases = {"road": "rd", "southwest": "sw", "georgia": "ga"}
    return [aliases.get(w, w) for w in words if w != "usa"]


def fetch_place(place_id=PLACE_ID):
    key = setting("GOOGLE_MAPS_API_KEY")
    if not key:
        raise PlacesError("Set GOOGLE_MAPS_API_KEY in Streamlit Secrets or .env.")
    prefix = "" if place_id else "places."
    headers = {"X-Goog-Api-Key": key, "X-Goog-FieldMask": ",".join(prefix + f for f in FIELDS)}
    reserve("Google Places", PlacesError)
    try:
        if place_id:
            response = requests.get(f"{BASE}/{place_id}", headers=headers, timeout=12, allow_redirects=False)
        else:
            response = requests.post(BASE + ":searchText", headers=headers, timeout=12,
                                     json={"textQuery": f"{LOCATION}, {ADDRESS}", "pageSize": 2},
                                     allow_redirects=False)
        if response.status_code != 200:
            message = {
                400: "Check GOOGLE_MAPS_API_KEY and the Places request configuration.",
                403: "Check API restrictions, billing and Places API (New) access.",
                404: "The configured Place ID could not be found.",
                429: "Places quota reached. Check project limits before retrying.",
            }.get(response.status_code, "Please try again later.")
            raise PlacesError(f"Google Places error {response.status_code}. {message}")
        data = response.json()
        candidates = [data] if place_id else data.get("places", [])
        matches = [p for p in candidates if p.get("id") and (not place_id or p["id"] == place_id)
                   and normalize(p["displayName"]["text"]) == normalize(LOCATION)
                   and normalize(p["formattedAddress"]) == normalize(ADDRESS)]
        if len(matches) != 1:
            raise PlacesError("Could not verify one matching club name and street address. Reviews withheld.")
        return matches[0]
    except requests.RequestException:
        raise PlacesError("Google Places could not be reached. Please retry later.") from None
    except (KeyError, TypeError, ValueError, AttributeError):
        raise PlacesError("Google Places returned an unreadable location.") from None


def review_window(today=None):
    today = today or datetime.now(ATLANTA).date()
    year, month = divmod(today.year * 12 + today.month - 4, 12)
    cutoff = today.replace(year=year, month=month+1,
                           day=min(today.day, calendar.monthrange(year, month+1)[1]))
    return cutoff, today


def recent_reviews(place, today=None):
    cutoff, today = review_window(today)
    recent = []
    try:
        for review in place.get("reviews", []):
            day = datetime.fromisoformat(review["publishTime"]).astimezone(ATLANTA).date()
            if cutoff <= day <= today:
                recent.append((day, review))
    except (ValueError, KeyError, TypeError):
        raise PlacesError("Review publication dates could not be verified.") from None
    return recent


if __name__ == "__main__":
    try:
        place = fetch_place()
        recent = recent_reviews(place)
        print("Verified Place ID:", place["id"])
        print("Sample:", len(place.get("reviews", [])), "Recent:", len(recent),
              "Recent at or below 3 stars:", sum(r["rating"] <= 3 for _, r in recent))
    except PlacesError as error:
        raise SystemExit(str(error))
