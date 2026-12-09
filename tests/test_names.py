"""Synthetic names must never look like, or contain, a real company name."""

import re
from pathlib import Path

from healthlab.demo import build_demo_html
from healthlab.generate import NAME_PREFIXES, NAME_SUFFIXES, generate_accounts

ROOT = Path(__file__).resolve().parent.parent

# Common words that real brands are built from. Coined names must contain none of them.
BRAND_WORDS = {
    "harbor", "freight", "general", "united", "national", "american", "first", "home",
    "depot", "best", "target", "delta", "apple", "amber", "cobalt", "juniper", "granite",
    "lumen", "maple", "orbit", "quartz", "saffron", "tidal", "willow", "copper", "fern",
    "indigo", "kestrel", "widgets", "analytics", "logistics", "foods", "robotics",
    "textiles", "studios", "bakery", "labs", "outfitters", "print", "global", "pacific",
    "atlantic", "summit", "pioneer", "liberty", "eagle", "star", "sun", "blue", "red",
    "green", "royal", "capital", "bank", "energy", "systems", "solutions", "tech", "data",
    "cloud", "micro", "soft", "net", "express", "air", "auto", "motor", "health", "care",
}
# Real company names that must never appear in the demo page or the README. Stored as
# word pairs and joined at run time, so the full names never sit in this repo's text.
REAL_COMPANIES = [
    " ".join(pair)
    for pair in [
        ("Harbor", "Freight"), ("Home", "Depot"), ("General", "Electric"), ("General", "Motors"),
        ("United", "Airlines"), ("Best", "Buy"), ("Delta", "Air"), ("Apple", "Inc"),
        ("Target", "Corp"), ("American", "Express"), ("National", "Grid"), ("First", "Solar"),
        ("Lumen", "Technologies"),
    ]
]
NAME_RE = re.compile(r"^[A-Z][a-z]+ \d{3}$")


def test_names_follow_coined_pattern():
    for a in generate_accounts():
        assert NAME_RE.match(a.name), a.name
        word = a.name.split()[0]
        assert any(word.startswith(p) for p in NAME_PREFIXES)
        assert any(word.endswith(s.lower()) for s in NAME_SUFFIXES)


def test_names_contain_no_brand_words():
    for a in generate_accounts():
        word = a.name.split()[0].lower()
        hits = [w for w in BRAND_WORDS if len(w) >= 4 and w in word] + [
            w for w in BRAND_WORDS if len(w) < 4 and word == w
        ]
        assert not hits, (a.name, hits)


def test_syllables_are_not_brand_words():
    for part in NAME_PREFIXES + NAME_SUFFIXES:
        assert part.lower() not in BRAND_WORDS


def test_demo_and_readme_name_no_real_company():
    texts = {
        "demo": build_demo_html(),
        "docs/index.html": (ROOT / "docs" / "index.html").read_text(encoding="utf-8"),
        "README.md": (ROOT / "README.md").read_text(encoding="utf-8"),
    }
    for where, text in texts.items():
        for company in REAL_COMPANIES:
            assert company.lower() not in text.lower(), (where, company)
