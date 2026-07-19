# utils/names.py - to display a name from the user's email in the profile section
import re

def display_name_from_email(email: str) -> str:
    if not email:
        return "User"
    local = email.split("@", 1)[0]
    # strip gmail-style +labels
    local = local.split("+", 1)[0]
    # replace separators with spaces
    local = re.sub(r"[._\-]+", " ", local)
    # collapse spaces and trim
    local = re.sub(r"\s+", " ", local).strip()
    # title case
    pretty = local.title() or "User"
    return pretty
