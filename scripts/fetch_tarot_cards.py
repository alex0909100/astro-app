"""Fetch the 78 public-domain RWS scans from the TaionWC Wikimedia Commons set."""

import json
import re
import urllib.parse
import urllib.request
from pathlib import Path


API = "https://commons.wikimedia.org/w/api.php"
CATEGORY = "Category:Rider-Waite-Smith tarot deck (TaionWC)"
DESTINATION = Path(__file__).resolve().parents[1] / "static" / "tarot"
HEADERS = {"User-Agent": "astrologNm_bot/1.0 (https://astro-app-production-5d0c.up.railway.app)"}
SUITS = {"Cups": "Кубки", "Pents": "Пентакли", "Swords": "Мечи", "Wands": "Жезлы"}
COURTS = {11: "Паж", 12: "Рыцарь", 13: "Королева", 14: "Король"}


def api(**params):
    url = API + "?" + urllib.parse.urlencode({"action": "query", "format": "json", **params})
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=30) as response:
        return json.load(response)


def card_id(title):
    filename = title.removeprefix("File:")
    if match := re.fullmatch(r"RWS Tarot (\d{2}) .+\.jpg", filename):
        number = int(match.group(1))
        return f"major-{22 if number == 0 else number}"
    if match := re.fullmatch(r"(Cups|Pents|Swords|Wands)(\d{2})\.jpg", filename):
        number = int(match.group(2))
        return f"minor-{SUITS[match.group(1)]}-{COURTS.get(number, number)}"
    raise ValueError(f"Unknown card: {title}")


def main():
    members = api(list="categorymembers", cmtitle=CATEGORY, cmtype="file", cmlimit="100")["query"]["categorymembers"]
    if len(members) != 78:
        raise RuntimeError(f"Expected 78 cards, got {len(members)}")
    titles = [item["title"] for item in members]
    records = {}
    for offset in range(0, len(titles), 40):
        batch = api(prop="imageinfo", iiprop="url|extmetadata", iiurlwidth="400", titles="|".join(titles[offset:offset + 40]))
        for page in batch["query"]["pages"].values():
            info = page["imageinfo"][0]
            license_name = info["extmetadata"]["LicenseShortName"]["value"]
            if license_name != "Public domain":
                raise RuntimeError(f"Unexpected license {license_name}: {page['title']}")
            key = card_id(page["title"])
            if key in records:
                raise RuntimeError(f"Duplicate card: {key}")
            records[key] = {"source": info["descriptionurl"], "thumbnail": info["thumburl"]}
    if len(records) != 78:
        raise RuntimeError(f"Expected 78 unique IDs, got {len(records)}")
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for key, record in sorted(records.items()):
        path = DESTINATION / f"{key}.jpg"
        if not path.exists():
            with urllib.request.urlopen(urllib.request.Request(record["thumbnail"], headers=HEADERS), timeout=30) as response:
                data = response.read()
            if not data.startswith(b"\xff\xd8"):
                raise RuntimeError(f"Invalid JPEG: {key}")
            path.write_bytes(data)
    (DESTINATION / "SOURCES.json").write_text(json.dumps({key: record["source"] for key, record in sorted(records.items())}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
