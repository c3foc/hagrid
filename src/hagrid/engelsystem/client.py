from datetime import datetime, timedelta

import requests
from django.conf import settings
from django.utils import timezone

# shifts stay available for a while after they started, to print lists for late check-ins
VISIBLE_AFTER_START = timedelta(minutes=30)


class EngelsystemError(Exception):
    """The Engelsystem request failed. The message is safe to show to users."""


def get_current_shifts():
    """Fetch upcoming and recently started shifts of the configured types, soonest first."""
    if not settings.ENGELSYSTEM_API_KEY:
        raise EngelsystemError("ENGELSYSTEM_API_KEY is not configured.")

    earliest_start = timezone.now() - VISIBLE_AFTER_START
    # keyed by id, so a shift returned for several shift types is only listed once
    shifts = {
        shift["id"]: _parse_shift(shift)
        for shift_type_id in settings.ENGELSYSTEM_SHIFT_TYPE_IDS
        for shift in _fetch_shifts(shift_type_id)
    }
    return sorted(
        (shift for shift in shifts.values() if shift["starts_at"] > earliest_start),
        key=lambda shift: (shift["starts_at"], shift["name"].casefold()),
    )


def _fetch_shifts(shift_type_id):
    url = f"{settings.ENGELSYSTEM_URL}/api/v0-beta/shifttypes/{shift_type_id}/shifts"
    headers = {"Authorization": f"Bearer {settings.ENGELSYSTEM_API_KEY}"}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code in {401, 403}:
            raise EngelsystemError(
                "Engelsystem rejected the API key. Is it correct and is its account allowed to use the API?"
            )
        response.raise_for_status()
        return response.json()["data"]
    except requests.RequestException as e:
        raise EngelsystemError("Could not load shifts from Engelsystem.") from e


def _parse_shift(shift):
    angel_types = [
        {
            "name": needed["angel_type"]["name"],
            "needs": needed["needs"],
            "angels": sorted(
                (entry["user"]["name"] for entry in needed["entries"]), key=str.casefold
            ),
        }
        for needed in shift["needed_angel_types"]
    ]
    return {
        "id": shift["id"],
        "name": shift["name"] or shift["shift_type"]["name"],
        "shift_type": shift["shift_type"]["name"],
        "location": shift["location"]["name"],
        "starts_at": datetime.fromisoformat(shift["starts_at"]),
        "ends_at": datetime.fromisoformat(shift["ends_at"]),
        "angel_types": sorted(angel_types, key=lambda angel_type: angel_type["name"].casefold()),
        "angel_count": sum(len(angel_type["angels"]) for angel_type in angel_types),
    }
