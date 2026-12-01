"""Medication-entry safety checks that need no outside license: allergy matches and duplicate therapy.

These mirror the alerts a real EMR raises when a medication is added (FR-26). Drug-drug interaction
checking is left to Lexicomp, which students open from the medication list. The class lists below are
deliberately short and limited to well-established groupings; an unmatched drug raises no alert.
"""

from collections.abc import Iterable

# Allergen word -> drugs that share the allergy (same drug or same class).
ALLERGY_CLASSES: dict[str, tuple[str, ...]] = {
    "penicillin": ("penicillin", "amoxicillin", "ampicillin", "piperacillin", "nafcillin", "oxacillin", "dicloxacillin"),
    "amoxicillin": ("amoxicillin", "ampicillin", "penicillin"),
    "sulfa": ("sulfamethoxazole", "sulfadiazine", "sulfasalazine"),
    "sulfonamide": ("sulfamethoxazole", "sulfadiazine", "sulfasalazine"),
    "cephalosporin": ("cephalexin", "cefazolin", "cefuroxime", "cefdinir", "ceftriaxone", "cefepime", "cefpodoxime"),
    "nsaid": ("ibuprofen", "naproxen", "ketorolac", "diclofenac", "meloxicam", "indomethacin", "celecoxib", "aspirin"),
    "aspirin": ("aspirin",),
    "codeine": ("codeine",),
    "morphine": ("morphine",),
    "statin": ("atorvastatin", "simvastatin", "rosuvastatin", "pravastatin", "lovastatin"),
    "ace inhibitor": ("lisinopril", "enalapril", "ramipril", "benazepril", "captopril", "quinapril"),
}

# Therapeutic classes where two active members are a duplicate-therapy alert.
DUPLICATE_CLASSES: dict[str, tuple[str, ...]] = {
    "ACE inhibitor": ("lisinopril", "enalapril", "ramipril", "benazepril", "captopril", "quinapril"),
    "angiotensin receptor blocker": ("losartan", "valsartan", "irbesartan", "olmesartan", "candesartan", "telmisartan"),
    "statin": ("atorvastatin", "simvastatin", "rosuvastatin", "pravastatin", "lovastatin"),
    "SSRI": ("sertraline", "fluoxetine", "citalopram", "escitalopram", "paroxetine"),
    "proton pump inhibitor": ("omeprazole", "pantoprazole", "esomeprazole", "lansoprazole", "rabeprazole"),
    "NSAID": ("ibuprofen", "naproxen", "ketorolac", "diclofenac", "meloxicam", "indomethacin", "celecoxib"),
    "sulfonylurea": ("glipizide", "glyburide", "glimepiride"),
    "benzodiazepine": ("lorazepam", "alprazolam", "diazepam", "clonazepam"),
}


def _folded(names: Iterable[str | None]) -> list[str]:
    return [name.casefold().strip() for name in names if name and name.strip()]


def allergy_flags(drug_names: Iterable[str | None], allergies: Iterable) -> list[dict[str, str]]:
    names = _folded(drug_names)
    if not names:
        return []
    flags: list[dict[str, str]] = []
    for allergy in allergies:
        if (getattr(allergy, "category", "medication") or "medication") != "medication":
            continue
        substance = (getattr(allergy, "substance", "") or "").casefold().strip()
        if not substance or substance in {"nkda", "nka", "none", "no known allergies"}:
            continue
        related = {substance}
        for key, members in ALLERGY_CLASSES.items():
            if key in substance:
                related.update(members)
        if any(word in name for name in names for word in related):
            reaction = getattr(allergy, "reaction", None)
            flags.append({
                "code": "allergy_match",
                "message": f"Allergy alert: the chart lists {allergy.substance}"
                + (f" ({reaction})" if reaction else "")
                + ". Confirm this medication is safe before saving.",
            })
    return flags


def _drug_class(names: list[str]) -> str | None:
    for label, members in DUPLICATE_CLASSES.items():
        if any(member in name for name in names for member in members):
            return label
    return None


def duplicate_flags(drug_names: Iterable[str | None], others: Iterable) -> list[dict[str, str]]:
    """`others` are the chart's other active medication rows."""
    names = _folded(drug_names)
    if not names:
        return []
    mine = _drug_class(names)
    flags: list[dict[str, str]] = []
    for row in others:
        if getattr(row, "status", "active") != "active":
            continue
        theirs = _folded([row.name, getattr(row, "generic_name", None), *(getattr(row, "brand_names", None) or [])])
        same_drug = any(a == b or a in b or b in a for a in names for b in theirs if len(a) > 3 and len(b) > 3)
        if same_drug:
            flags.append({"code": "duplicate_therapy", "message": f"Duplicate: {row.name} is already an active medication."})
        elif mine and _drug_class(theirs) == mine:
            flags.append({
                "code": "duplicate_therapy",
                "message": f"Duplicate therapy: {row.name} is also a {mine}.",
            })
    return flags
