"""Refresh the profile's static and animated solved.ac tier cards."""

import re
import sys
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from xml.sax.saxutils import escape


SCRIPT_DIR = Path(__file__).resolve().parent
HANDLE = "Pirite"
BADGE_URL = "https://mazassumnida.wtf/api/pastel/generate_badge"
MAX_BADGE_BYTES = 64 * 1024
SVG = "{http://www.w3.org/2000/svg}"
ROMAN_DIVISIONS = ("I", "II", "III", "IV", "V")
MOTION_STYLE = """
    .dot { animation: ps-sweep 255ms ease-in-out var(--delay) 1; }

    @keyframes ps-sweep {
      0%, 100% { opacity: .34; transform: scale(1); }
      38% { opacity: 1; transform: scale(1.38); }
    }
"""


def parse_badge(body: bytes, content_type: str, cache_control: str) -> str:
    if content_type.partition(";")[0].strip().lower() != "image/svg+xml":
        raise ValueError("The badge source did not return an SVG")

    directives = {}
    for item in cache_control.split(","):
        name, _, value = item.partition("=")
        directives[name.strip().lower()] = value.strip().strip('"')

    # The source marks both fallback and stale SVGs as no-store, even with HTTP 200.
    if "no-store" in directives or not re.fullmatch(r"0*[1-9][0-9]*", directives.get("max-age", "")):
        raise ValueError("The badge source did not return a fresh profile")

    try:
        badge = ElementTree.fromstring(body)
    except ElementTree.ParseError as error:
        raise ValueError("The badge source returned malformed SVG") from error
    if badge.tag != f"{SVG}svg":
        raise ValueError("The response is not an SVG document")

    handles = badge.findall(f".//{SVG}text[@class='boj-handle']")
    if len(handles) != 1 or handles[0].text != HANDLE:
        raise ValueError(f"The badge did not identify the expected account {HANDLE}")

    tiers = badge.findall(f".//{SVG}text[@class='tier-text']")
    if len(tiers) != 1 or tiers[0].text is None:
        raise ValueError("The badge did not report a tier")

    raw_tier = tiers[0].text
    if raw_tier in ("Master", "Unrated"):
        return raw_tier
    match = re.fullmatch(r"(Bronze|Silver|Gold|Platinum|Diamond|Ruby)([1-5])", raw_tier)
    if match is None:
        raise ValueError("The badge reported an unknown or invalid tier")
    family, division = match.groups()
    return f"{family} {ROMAN_DIVISIONS[int(division) - 1]}"


def fetch_tier() -> str:
    query = urlencode({"handle": HANDLE})
    request = Request(f"{BADGE_URL}?{query}", headers={"Accept": "image/svg+xml"})
    with urlopen(request, timeout=15) as response:
        if response.status != 200:
            raise ValueError(f"The badge source returned HTTP {response.status}")
        body = response.read(MAX_BADGE_BYTES + 1)
        if len(body) > MAX_BADGE_BYTES:
            raise ValueError("The badge source returned an unexpectedly large response")
        return parse_badge(body, response.headers.get("Content-Type", ""), response.headers.get("Cache-Control", ""))


def render_card(template: Template, tier: str, *, motion: bool) -> str:
    shield = {"Master": "M", "Unrated": "–"}.get(tier, tier.rsplit(" ", 1)[-1])
    dots = []
    for index in range(13):
        x = round(20 + index * 188 / 12, 1)
        delay = f' style="--delay: {index * 68}ms"' if motion else ""
        dots.append(f'    <circle class="dot" cx="{x:g}" cy="58" r="2"{delay}/>')
    return template.substitute(
        handle=escape(HANDLE), tier=escape(tier), shield=escape(shield),
        animation=MOTION_STYLE if motion else "", dots="\n".join(dots),
    )


def update_cards(assets_dir: Path, tier: str) -> bool:
    template = Template((SCRIPT_DIR / "ps-tier-card.svg.tmpl").read_text(encoding="utf-8"))
    variants = (("ps-tier-card.svg", False), ("ps-tier-card-motion.svg", True))
    changes = {}
    for filename, motion in variants:
        path = assets_dir / filename
        svg = render_card(template, tier, motion=motion)
        if not path.exists() or path.read_text(encoding="utf-8") != svg:
            changes[path] = svg
    if not changes:
        return False

    # Stage the complete render before replacing tracked files.
    with TemporaryDirectory(prefix=".ps-tier-", dir=assets_dir) as directory:
        staging = Path(directory)
        for path, svg in changes.items():
            (staging / path.name).write_text(svg, encoding="utf-8", newline="\n")
        for path in changes:
            (staging / path.name).replace(path)
    return True


def main() -> int:
    try:
        tier = fetch_tier()
        changed = update_cards(SCRIPT_DIR.parent / "assets", tier)
    except (OSError, ValueError) as error:
        print(f"PS tier update failed: {error}", file=sys.stderr)
        return 1

    action = "Updated both PS tier cards to" if changed else "PS tier cards already show"
    print(f"{action} {tier}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
