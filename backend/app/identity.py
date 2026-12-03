"""Local OneID fixture adapter. Only the backend reads the identity documents."""
import json
import re
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException
from pydantic import BaseModel, Field

from .config import settings
from .spoken_identity import PASSPORT_SERIES, birth_date, normalize, passport_number


class SpokenIdentity(BaseModel):
    full_name: str = Field(min_length=1, max_length=240)
    passport: str = Field(min_length=1, max_length=200)
    birth_date: str = Field(min_length=1, max_length=160)


@lru_cache(maxsize=1)
def read_registry(path: Path, mtime_ns: int):
    rows = json.loads(path.read_text(encoding="utf-8-sig"))["citizens"]
    index = {}
    for row in rows:
        doc, person = row["identity_document"], row["personal_data"]
        if doc is None:
            continue
        key = (str(doc["series"]).upper() + str(doc["number"]), person["date_of_birth"])
        if doc["series"] not in PASSPORT_SERIES or key in index or not all(person[k].strip() for k in ("first_name", "last_name")):
            raise ValueError("Invalid identity registry")
        index[key] = row
    if not index:
        raise ValueError("No verifiable identity documents in registry")
    return index


def same_registry_subject(record, stored_passport, personal_data):
    """Link an existing profile across a document change using both trusted registries."""
    path = settings.oneid_previous_registry_path
    person = record["personal_data"]
    if (not path or not stored_passport or personal_data.birth_date != person["date_of_birth"]
            or any(normalize(getattr(personal_data, field)) != normalize(person[field])
                   for field in ("first_name", "last_name"))):
        return False
    try:
        previous = read_registry(path, path.stat().st_mtime_ns).get((stored_passport, personal_data.birth_date))
    except (OSError, ValueError, KeyError, TypeError):
        return False
    if not previous:
        return False
    pin = str(record["identity_document"].get("pinfl_jshshir") or "")
    return (bool(record.get("user_id")) and record["user_id"] == previous.get("user_id")
            and len(pin) == 14 and pin.isdecimal()
            and pin == str(previous["identity_document"].get("pinfl_jshshir"))
            and previous["additional_demo_fields"]["phone"] == record["additional_demo_fields"]["phone"])


def verify(identity: SpokenIdentity):
    passport = passport_number(identity.passport)
    dob = birth_date(identity.birth_date)
    invalid = [key for key, parsed in (("passport", passport), ("birth_date", dob)) if not parsed]
    if invalid:
        raise HTTPException(422, {"invalid_fields": invalid})
    try:
        path = Path(settings.oneid_registry_path)
        row = read_registry(path, path.stat().st_mtime_ns).get((passport, dob))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Shaxsni tekshirish bazasi vaqtincha mavjud emas.") from exc
    if row:
        person = row["personal_data"]
        spoken = re.findall(r"[^\W\d_]+", normalize(identity.full_name))
        if normalize(person["first_name"]) in spoken or normalize(person["last_name"]) in spoken:
            return row
    raise HTTPException(422, "Ism yoki familiya, pasport va tug‘ilgan sana mos kelmadi.")
