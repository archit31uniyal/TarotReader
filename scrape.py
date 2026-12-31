"""Collect the 78 Marseilles card pages from tarotx.net, for personal study.

    pip install requests beautifulsoup4 pillow openpyxl
    python tarot_scrape.py --limit 1     # try one card first
    python tarot_scrape.py               # all 78 (about 3-5 minutes)

Output, in ./tarot_cards/: cards.csv, cards.xlsx (pictures embedded), images/
"""
import argparse
import csv
import io
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup
from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from PIL import Image

BASE = "https://tarotx.net/tarot-card-meanings/marseilles/"

MAJOR = """the-fool-le-mat the-magician-le-bateleur the-high-priestess-la-papesse
the-empress-limperatrice-tarot the-emperor-lempereur-marseille the-pope-le-pape-tarot
the-lovers-lamoureux-tarot le-chariot-tarot la-justice-tarot lhermite-tarot
the-wheel-of-fortune-la-roue-de-fortune-tarot the-strength-la-force-tarot
the-hanged-man-le-pendu-tarot the-death-la-mort-tarot temperance-tarot
the-devil-le-diable-tarot the-tower-la-maison-dieu-tarot the-star-letoile-tarot
the-moon-la-lune-tarot the-sun-le-soleil-tarot le-jugement-tarot
the-world-le-monde-tarot"""

WANDS = """as-de-baton 2-de-baton 3-de-baton-tarot 4-de-baton 5-de-baton 6-de-baton
7-de-baton 8-de-baton 9-de-baton 10-de-baton valet-de-baton cavalier-de-baton
reine-de-baton roi-de-baton"""

CUPS = """as-de-coupe 2-de-coupe-tarot 3-de-coupe-tarot 4-de-coupe-tarot
5-de-coupe-tarot 6-de-coupe-tarot 7-de-coupe-tarot 8-de-coupe-tarot
9-de-coupe-tarot 10-de-coupe-tarot valet-de-coupe cavalier-de-coupe
reine-de-coupe roi-de-coupe"""

SWORDS = """as-depee 2-depee 3-depee 4-depee 5-depee 6-depee 7-depee 8-depee
9-depee-tarot 10-depee valet-depee cavalier-depee reine-depee-tarot roi-depee"""

PENTACLES = """as-de-denier 2-de-deniers 3-de-deniers 4-de-deniers 5-de-deniers
6-de-deniers 7-de-deniers 8-de-deniers 9-de-deniers 10-de-deniers valet-de-deniers
cavalier-de-deniers reine-de-deniers roi-de-deniers"""

CARDS = [(suit, slug)
         for suit, block in [("Major Arcana", MAJOR), ("Wands", WANDS), ("Cups", CUPS),
                             ("Swords", SWORDS), ("Pentacles", PENTACLES)]
         for slug in block.split()]

# column name -> words that identify its heading (checked in this order)
SECTIONS = {
    "overview": "overview of",
    "keywords": "keywords of",
    "traditional": "traditional interpretation",
    "interpretation": "interpretation of",
    "speaks_up": "speaks up",
    "symbolism": "symbolism and iconography",
    "mythology": "mythology",
    "empowerment": "personal empowerment",
    "numerology": "numerology",
    "development": "personal development",
    "upright_meaning": "upright meaning",
    "reversed_meaning": "reversed meaning",
}

FIELDS = ["suit", "name", "image_file", "image_description", *SECTIONS, "other_sections",
          "sections_found", "url"]

session = requests.Session()
session.headers["User-Agent"] = "personal-tarot-study-script/1.0"


def get(url):
    for attempt in range(3):
        try:
            r = session.get(url, timeout=30)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5)


def clean(tag):
    return re.sub(r"\s+", " ", tag.get_text()).strip()


TEXT_TAGS = {"p", "ul", "ol", "h4", "blockquote", "table"}


def section_key(heading):
    text = clean(heading).lower()
    return next((k for k, words in SECTIONS.items() if words in text), None)


def is_end(heading):
    """Related cards from other decks, or the comment form."""
    text = clean(heading).lower()
    return text.startswith("leave a reply") or bool(re.match(r"more .*cards", text))


def is_boundary(tag):
    # H3s are subsections and stay with their section, except "speaks up"
    return tag.name == "h2" or (tag.name == "h3" and section_key(tag) == "speaks_up")


def parse(html):
    soup = BeautifulSoup(html, "html.parser")
    h1 = soup.find("h1")
    found, intro, first = [], [], None
    parts = {k: [] for k in [*SECTIONS, "other_sections"]}

    for heading in filter(is_boundary, soup.find_all(["h2", "h3"])):
        if is_end(heading):
            break
        key = section_key(heading)
        if not key and not first:
            continue  # headings above the article
        first = first or heading
        found.append(clean(heading))
        if not key:
            key = "other_sections"
            parts[key].append(clean(heading))
        for sib in heading.find_next_siblings():
            if is_boundary(sib):
                break
            if sib.name in TEXT_TAGS | {"h3"} and clean(sib):
                parts[key].append(clean(sib))

    if first:
        for sib in reversed(first.find_previous_siblings()):
            if sib.name in TEXT_TAGS and clean(sib):
                intro.append(clean(sib))

    og = soup.find("meta", property="og:image")
    return {
        "name": clean(h1) if h1 else "",
        "image_url": og["content"] if og else "",
        # Intro text above the first section, if a page has any
        "image_description": "\n\n".join(intro),
        "sections_found": " | ".join(found),
        **{k: "\n\n".join(v) for k, v in parts.items()},
    }


def write_xlsx(rows, out):
    wb = Workbook()
    ws = wb.active
    ws.title = "Tarot"
    ws.append(["picture"] + FIELDS)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for col, width in enumerate([18, 13, 30, 28] + [60] * (len(FIELDS) - 3), start=1):
        ws.column_dimensions[get_column_letter(col)].width = width
    for i, row in enumerate(rows, start=2):
        ws.append([""] + [row[f] for f in FIELDS])
        for cell in ws[i]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[i].height = 180
        if row["image_file"]:
            pic = XLImage(str(out / row["image_file"]))
            scale = min(120 / pic.width, 230 / pic.height)
            pic.width, pic.height = pic.width * scale, pic.height * scale
            ws.add_image(pic, f"A{i}")
    ws.freeze_panes = "C2"
    wb.save(out / "cards.xlsx")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="only fetch the first N cards")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between cards")
    args = ap.parse_args()

    out = Path("tarot_cards")
    (out / "images").mkdir(parents=True, exist_ok=True)

    rows, problems = [], []
    cards = CARDS[:args.limit]
    for n, (suit, slug) in enumerate(cards, 1):
        url = f"{BASE}{slug}.html"
        print(f"[{n}/{len(cards)}] {slug}")
        try:
            data = parse(get(url).text)
        except requests.RequestException as e:
            problems.append(f"{slug}: page failed ({e})")
            continue

        image_file = ""
        image_url = data.pop("image_url")
        if image_url:
            try:
                picture = Image.open(io.BytesIO(get(image_url).content))
                image_file = f"images/{slug}.png"
                picture.convert("RGBA").save(out / image_file)
            except (requests.RequestException, OSError) as e:
                image_file = ""
                problems.append(f"{slug}: image failed ({e})")

        expected = (["overview", "keywords", "interpretation"] if suit == "Major Arcana"
                    else ["upright_meaning", "reversed_meaning"])
        missing = [k for k in expected if not data[k]]
        if not image_url:
            missing.append("image")
        if missing:
            problems.append(f"{slug}: missing {', '.join(missing)}")

        rows.append({"suit": suit, "image_file": image_file, "url": url, **data})
        time.sleep(args.delay)

    with open(out / "cards.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    write_xlsx(rows, out)

    print(f"\nSaved {len(rows)} cards to {out.resolve()}")
    if problems:
        print("Check these:\n  " + "\n  ".join(problems))


if __name__ == "__main__":
    main()