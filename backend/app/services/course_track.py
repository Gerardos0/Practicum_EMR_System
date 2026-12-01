"""Which kind of chart a course uses. Each track gets its own clinical workflow in the UI."""

PHARMACY = "pharmacy"
NURSING = "nursing"
PHYSICAL_THERAPY = "physical_therapy"
TRACKS = {PHARMACY, NURSING, PHYSICAL_THERAPY}


def track_for_code(code: str | None) -> str | None:
    token = (code or "").strip().upper()
    if token.startswith("PHAR"):
        return PHARMACY
    if token.startswith("PHYT"):
        return PHYSICAL_THERAPY
    if token.startswith("NURS"):
        return NURSING
    return None


def course_track(course) -> str | None:
    stored = getattr(course, "track", None) if course is not None else None
    if stored in TRACKS:
        return stored
    return track_for_code(getattr(course, "code", None) if course is not None else None)
