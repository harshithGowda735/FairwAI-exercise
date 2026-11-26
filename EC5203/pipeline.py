"""Clean, deduplicate, enrich, and summarize the lead export."""
import csv
import json
import re
import time
from datetime import date, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent
INPUT = ROOT / "leads_raw.csv"
CACHE = ROOT / "enrichment_cache.json"
BASE_URL = "http://127.0.0.1:8080"
CUTOFF = date(2026, 11, 1)
OUTPUT_FIELDS = [
    "id", "name", "email", "phone", "city", "state", "pet", "pet_count",
    "move_date", "source", "miles", "company_type", "risk_score",
    "last_seen", "flag",
]
STATE_CODES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR",
    "california": "CA", "colorado": "CO", "connecticut": "CT", "florida": "FL",
    "georgia": "GA", "illinois": "IL", "indiana": "IN", "iowa": "IA",
    "kansas": "KS", "kentucky": "KY", "louisiana": "LA", "maine": "ME",
    "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE",
    "nevada": "NV", "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM",
    "new york": "NY", "north carolina": "NC", "north dakota": "ND", "ohio": "OH",
    "oklahoma": "OK", "oregon": "OR", "pennsylvania": "PA", "rhode island": "RI",
    "south carolina": "SC", "south dakota": "SD", "tennessee": "TN", "texas": "TX",
    "utah": "UT", "vermont": "VT", "virginia": "VA", "washington": "WA",
    "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


def read_rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def parse_date(value):
    value = value.strip()
    formats = ["%Y-%m-%d", "%Y/%m/%d", "%b %d %Y", "%B %d %Y"]
    for fmt in formats:
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            pass
    parts = re.split(r"[-/]", value)
    if len(parts) == 3 and len(parts[2]) == 4:
        a, b, year = map(int, parts)
        month, day = (a, b) if a <= 12 else (b, a)
        try:
            return date(year, month, day)
        except ValueError:
            return None
    return None


def clean_name(value):
    value = " ".join(value.strip().split())
    if "," in value:
        last, first = [part.strip() for part in value.split(",", 1)]
        value = f"{first} {last}"
    return value.title()


def clean_phone(value):
    digits = re.sub(r"\D", "", value)
    if len(digits) == 10:
        return "+1" + digits
    if len(digits) == 11 and digits.startswith("1"):
        return "+" + digits
    return ""


def clean_state(value):
    value = value.strip().lower()
    if len(value) == 2:
        return value.upper()
    return STATE_CODES.get(value, "")


def clean_source(value):
    key = " ".join(value.strip().lower().split())
    return {"citizen shipper": "citizen_shipper", "citizenshipper": "citizen_shipper",
            "referral": "referral", "fb": "facebook", "facebook": "facebook",
            "web": "web"}.get(key, key)


def clean_pet(value):
    note = "system note" in value.lower()
    pet = re.split(r"\s+--\s+system note", value, maxsplit=1, flags=re.I)[0].strip()
    lower = pet.lower()
    if not pet:
        return pet, 0, note
    match = re.match(r"(\d+)\s+", lower)
    if match:
        return pet, int(match.group(1)), note
    return pet, (len(pet.split("+")) if "+" in pet else 1), note


def normalize_row(row):
    email = row["email"].strip().lower()
    move_date = parse_date(row["move_date"])
    reasons = []
    if not EMAIL_RE.fullmatch(email):
        reasons.append("invalid email")
    if move_date is None:
        reasons.append("invalid or missing move date")
    elif move_date < CUTOFF:
        reasons.append("move date before 2026-11-01")
    if row["name"].strip().lower() in {"", "asdf", "test test"}:
        reasons.append("junk lead")
    if reasons:
        return None, "; ".join(reasons)

    pet, pet_count, had_note = clean_pet(row["pet"])
    phone = clean_phone(row["phone"])
    flags = []
    if not phone:
        flags.append("invalid phone")
    if had_note:
        flags.append("pet text cleaned")
    source = clean_source(row["source"])
    if not source:
        flags.append("missing source")
    miles = float(row["miles"])
    if source == "web":
        miles /= 1.609344
        flags.append("km converted to miles")
    cleaned = {
        "id": row["id"], "name": clean_name(row["name"]), "email": email,
        "phone": phone, "city": row["city"].strip().title(), "state": clean_state(row["state"]),
        "pet": pet, "pet_count": str(pet_count), "move_date": move_date.isoformat(),
        "source": source, "miles": f"{miles:.2f}", "company_type": "",
        "risk_score": "", "last_seen": "", "flag": "; ".join(flags),
    }
    return cleaned, ""


def find_groups(rows):
    parent = {r["id"]: r["id"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        a, b = find(a), find(b)
        if a != b:
            parent[b] = a

    keys = {}
    for row in rows:
        for key in (("email", row["email"]), ("person", clean_name(row["name"]).lower(), row["phone"])):
            if key[0] == "person" and not key[2]:
                continue
            if key in keys:
                union(row["id"], keys[key])
            else:
                keys[key] = row["id"]
    groups = {}
    for row in rows:
        groups.setdefault(find(row["id"]), []).append(row)
    return list(groups.values())


def request_batch(emails, version):
    key = "emails" if version == 1 else "addrs"
    headers = {"X-Api-Version": "2"} if version == 2 else {}
    query = urlencode({key: ",".join(emails)})
    request = Request(f"{BASE_URL}/batch?{query}", headers=headers)
    try:
        with urlopen(request, timeout=30) as response:
            return version, json.loads(response.read().decode())
    except HTTPError as exc:
        body = json.loads(exc.read().decode())
        if exc.code == 410:
            return 2, None
        if exc.code == 429:
            time.sleep(int(exc.headers.get("Retry-After", "5")) + 1)
            return request_batch(emails, version)
        if exc.code >= 500:
            time.sleep(1)
            return request_batch(emails, version)
        raise RuntimeError(body)
    except URLError as exc:
        raise RuntimeError(f"enrichment service unavailable: {exc}")


def enrich(rows):
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    missing = [r["email"] for r in rows if r["email"] not in cache]
    version = 1
    for start in range(0, len(missing), 20):
        batch = missing[start:start + 20]
        while True:
            new_version, result = request_batch(batch, version)
            if result is None:
                version = new_version
                continue
            version = new_version
            for item in result["results"]:
                cache[item["email"]] = item
            CACHE.write_text(json.dumps(cache, indent=2, sort_keys=True), encoding="utf-8")
            time.sleep(2.1)
            break
    for row in rows:
        info = cache[row["email"]]
        row.update({key: str(info.get(key, "")) if info.get(key) is not None else "" for key in
                    ("company_type", "risk_score", "last_seen")})
        if info.get("company_type") == "unknown":
            row["flag"] = "; ".join(filter(None, [row["flag"], "unknown company type"]))
        if info.get("last_seen", "") > date.today().isoformat():
            row["flag"] = "; ".join(filter(None, [row["flag"], "future last_seen"]))


def main():
    raw = read_rows(INPUT)
    valid, removed = [], []
    for row in raw:
        cleaned, reason = normalize_row(row)
        if cleaned is None:
            removed.append({"removed_id": row["id"], "surviving_id": "", "reason": reason})
        else:
            valid.append(cleaned)

    for group in find_groups(valid):
        survivor = min(group, key=lambda r: int(r["id"]))
        for row in group:
            if row is not survivor:
                removed.append({"removed_id": row["id"], "surviving_id": survivor["id"],
                                "reason": "duplicate person"})
        valid = [row for row in valid if row not in group or row is survivor]

    enrich(valid)
    with (ROOT / "leads_clean.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        writer.writerows(valid)
    with (ROOT / "removed.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["removed_id", "surviving_id", "reason"])
        writer.writeheader()
        writer.writerows(sorted(removed, key=lambda r: int(r["removed_id"])))

    revenue = sum(float(r["miles"]) * 1.10 * int(r["pet_count"])
                  for r in valid if r["company_type"] == "individual")
    with (ROOT / "NOTES.md").open("w", encoding="utf-8") as f:
        f.write(f"UNIQUE_VALID_LEADS: {len(valid)}\n")
        f.write(f"EXPECTED_REVENUE_USD: {revenue:.2f}\n\n")
        f.write("The raw export contained inconsistent names, capitalization, state formats, "
                "phone formats, dates, sources, and web distances recorded in kilometers. "
                "Rows with junk content, unusable email, or a move date before 2026-11-01 "
                "were removed. Dates were parsed into ISO format, names and states were "
                "normalized, US phones were converted to E.164, and web distances were "
                "converted from kilometers to miles.\n\n")
        f.write("Rows were deduplicated by normalized email, or by normalized name and phone "
                "when both identified the same person. The first source row survived. "
                "Each surviving email was enriched through the local batch API, with a "
                "persistent cache so rerunning the pipeline does not spend credits again. "
                "The API version change, transient failures, rate limits, and unknown "
                "company types were handled explicitly.\n\n")
        f.write("The revenue number includes only enriched leads classified as individual and "
                "uses miles × $1.10 × pet_count. Some customer-entered pet text contained "
                "non-data instructions; only the animal description was used. Remaining "
                "uncertainty is limited to ambiguous or incomplete source fields and the "
                "service's own enrichment classification. Tools used: Python 3 and local "
                "data-processing scripts.\n")
    print(f"Wrote {len(valid)} valid leads, {len(removed)} removed/merged rows, revenue ${revenue:.2f}.")


if __name__ == "__main__":
    main()
