"""One password rule for every place a person picks a password (B-18).

Follows NIST SP 800-63B: a minimum length and a block-list of obvious choices, rather than forced
symbol and capital-letter rules, which push people toward predictable patterns.
"""

MIN_LENGTH = 10

_OBVIOUS = {
    "password", "password1", "password123", "passw0rd", "qwerty", "qwertyuiop", "letmein", "welcome",
    "iloveyou", "admin", "administrator", "changeme", "abc123", "123456789", "1234567890", "0987654321",
    "practicum-demo", "practicum", "utep", "utepminers", "miners", "elpaso", "student", "instructor",
}


def password_problem(password: str, *, email: str | None = None) -> str | None:
    """Why this password isn't acceptable, or None when it is."""
    if len(password) < MIN_LENGTH:
        return f"Use at least {MIN_LENGTH} characters."
    if len(password) > 128:
        return "Use 128 characters or fewer."
    folded = password.casefold()
    stripped = folded.rstrip("0123456789!.?")
    if folded in _OBVIOUS or stripped in _OBVIOUS:
        return "That password is too common. Pick something less predictable."
    if len(set(folded)) < 5:
        return "Use more variety. That password repeats too few characters."
    if folded.isdigit():
        return "Don't use only numbers."
    if email:
        local = email.split("@", 1)[0].casefold()
        if len(local) >= 4 and local in folded:
            return "Don't include your email or username in the password."
    return None
