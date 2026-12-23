"""Every region ADORA publishes, read from the catalogue file.

A region is a tourism cluster, not an administrative unit: it names the province its areas belong
to, and a province can hold several regions. Screens, the survey, the planner and the assistant all
derive their region lists, labels and limits from here.

- `journey_ready`: the planner fills every day up to `max_days` with checked sights.
- `discovery_ready`: the region has checked sights to read about, but no itinerary is offered.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any, Literal

from app.modules.demo_planning.dataset import verified_document

Status = Literal["journey_ready", "discovery_ready"]


@dataclass(frozen=True)
class Area:
    """One day of sightseeing stays inside one area."""

    key: str
    label: str
    province_code: str
    region: str
    mountain: bool


@dataclass(frozen=True)
class Region:
    key: str
    slug: str
    name: str
    part: Literal["north", "central", "highlands", "south"]
    status: Status
    max_days: int
    recommended_days: int
    hub: str | None
    areas: tuple[Area, ...]
    province_code: str
    province_name: str
    aliases: tuple[str, ...]
    stay_anchor: str
    stay_note: str
    text: dict[str, Any]

    @property
    def journey_ready(self) -> bool:
        return self.status == "journey_ready"


def fold(text: str) -> str:
    """Lower-case Vietnamese without accents, single spaces."""
    plain = unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
    letters = "".join(c if c.isalnum() else " " for c in plain if not unicodedata.combining(c))
    return " ".join(letters.split())


def _region(row: dict[str, Any]) -> Region:
    return Region(
        key=row["key"],
        slug=row["slug"],
        name=row["name"],
        part=row["part"],
        status=row["status"],
        max_days=row["max_days"],
        recommended_days=row["recommended_days"],
        hub=row["hub"],
        areas=tuple(
            Area(a["key"], a["label"], a["province_code"], row["key"], a["mountain"])
            for a in row["areas"]
        ),
        province_code=row["province_code"],
        province_name=row["province_name"],
        aliases=tuple(row["aliases"]),
        stay_anchor=row["stay_anchor"],
        stay_note=row["stay_note"],
        text=row["text"],
    )


REGIONS: dict[str, Region] = {row["key"]: _region(row) for row in verified_document()["regions"]}
READY: dict[str, Region] = {key: r for key, r in REGIONS.items() if r.journey_ready}
AREAS: dict[str, Area] = {a.key: a for r in REGIONS.values() for a in r.areas}
# The regions older catalogues and their saved journeys know.
ORIGINAL = ("hanoi", "dalat", "danang-hoian")
DISCOVERY_ONLY = "discovery-only"

CLUSTER_HUB: dict[str, str | None] = {key: r.hub for key, r in READY.items()}
CLUSTER_LABELS: dict[str, str] = {key: r.name for key, r in REGIONS.items()}
AREA_LABELS: dict[str, str] = {a.key: a.label for a in AREAS.values()}
# Labels for documents, where a stop can carry either an area or a region key.
PLACE_LABELS: dict[str, str] = {**CLUSTER_LABELS, **AREA_LABELS}


def check_cluster(value: str) -> str:
    """Validator behind every API field that names a planning region."""
    if value not in REGIONS:
        raise ValueError("unknown_region")
    return value


def check_cluster_or_discovery(value: str) -> str:
    return value if value == DISCOVERY_ONLY else check_cluster(value)


def destination_id(cluster: str) -> str:
    return f"cluster:{cluster}"


def cluster_of_destination(identifier: str | None) -> str | None:
    """Planning region behind a survey destination ID, or None for anything else."""
    key = (identifier or "").removeprefix("cluster:")
    return key if identifier and identifier.startswith("cluster:") and key in READY else None


def present(clusters: Iterable[str]) -> list[str]:
    """Published regions that a loaded catalogue really covers, in catalogue order."""
    covered = set(clusters)
    return [key for key in REGIONS if key in covered or key in ORIGINAL]


def ready(clusters: Iterable[str]) -> list[str]:
    return [key for key in present(clusters) if key in READY]


def spoken_names() -> list[tuple[str, str]]:
    """(accent-free words, region) pairs, longest first; also typed without the space."""
    names: dict[str, str] = {}
    for region in REGIONS.values():
        for word in (region.name, *(a.label for a in region.areas), *region.aliases):
            for part in (fold(word), *(fold(p) for p in re.split(r"[–,(]", word))):
                if len(part) < 3:
                    continue
                names.setdefault(part, region.key)
                if part.count(" ") == 1 and len(part) > 5:
                    names.setdefault(part.replace(" ", ""), region.key)
    return sorted(names.items(), key=lambda pair: (-len(pair[0]), pair[0]))


_PATTERNS = [(key, re.compile(rf"\b{re.escape(word)}\b")) for word, key in spoken_names()]


# Streets, people and flowers that contain a region name once the accents are gone.
_OTHER_MEANINGS = re.compile(r"\b(nguyen hue|hoa hue)\b")


def _accents(word: str) -> tuple[str, ...]:
    """Accent marks of a word in any order; hỏi and ngã count as one, they are often swapped."""
    marks = [c for c in unicodedata.normalize("NFD", word.casefold()) if unicodedata.combining(c)]
    return tuple("\u0303" if c == "\u0309" else c for c in marks) + ("đ",) * word.count("đ")


def _spellings() -> dict[str, set[tuple[str, ...]]]:
    """Accent-free name -> the correctly accented words it stands for."""
    found: dict[str, set[tuple[str, ...]]] = {}
    for region in REGIONS.values():
        for label in (region.name, *(a.label for a in region.areas), *region.aliases):
            for part in (label, *re.split(r"[–,(]", label)):
                words = tuple(re.findall(r"\w+", unicodedata.normalize("NFC", part).casefold()))
                if words:
                    found.setdefault(fold(part), set()).add(words)
    return found


_SPELLINGS = _spellings()
_LONGEST = max(len(name.split()) for name in _SPELLINGS)


def _spelled_otherwise(typed: list[str], name: tuple[str, ...]) -> bool:
    """Whether accents someone typed rule this name out: "giá lại" is not Gia Lai.

    Missing accents never do. One wrong accent in a longer name is read as a typing slip.
    """
    wrong = [bool(set(_accents(t)) - set(_accents(n))) for t, n in zip(typed, name, strict=True)]
    return any(wrong) if sum(map(len, name)) <= 6 else all(wrong)


def without_lookalikes(text: str) -> str:
    """The same sentence with words that only resemble a region name, once unaccented, removed."""
    text = unicodedata.normalize("NFC", text)
    words = [(m.group().casefold(), m.start(), m.end()) for m in re.finditer(r"\w+", text)]
    drop: list[tuple[int, int]] = []
    at = 0
    while at < len(words):
        step = 1
        for size in range(min(_LONGEST, len(words) - at), 0, -1):
            typed = [w for w, _, _ in words[at : at + size]]
            known = [s for s in _SPELLINGS.get(fold(" ".join(typed)), ()) if len(s) == size]
            if known:
                if all(_spelled_otherwise(typed, name) for name in known):
                    drop.append((words[at][1], words[at + size - 1][2]))
                step = size
                break
        at += step
    for start, end in reversed(drop):
        text = f"{text[:start]}…{text[end:]}"
    return text


def mentioned(text: str) -> list[str]:
    """Regions a sentence names, in the order they appear; longer names win over shorter ones."""
    folded = _OTHER_MEANINGS.sub(lambda m: "_" * len(m.group()), fold(without_lookalikes(text)))
    found: dict[str, int] = {}
    for key, pattern in _PATTERNS:
        for match in pattern.finditer(folded):
            found[key] = min(found.get(key, match.start()), match.start())
        folded = pattern.sub(lambda m: "_" * len(m.group()), folded)
    return sorted(found, key=found.__getitem__)
