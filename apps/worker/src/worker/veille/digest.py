"""Veille IA & maths: digest models, validation and Notion Markdown rendering."""

from __future__ import annotations

import datetime as _dt
import re

import pydantic

AXES: tuple[str, ...] = (
    "Nouveaux résultats",
    "Opinions de scientifiques",
    "Directions de la recherche",
    "IA et enseignement des maths",
)

_URL_RE = re.compile(r"^https?://\S+$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_MIN_SYNTHESIS_CHARS = 80
_MIN_SUMMARY_CHARS = 30
_MIN_POINTS_PER_SECTION = 2


class VeilleItem(pydantic.BaseModel):
    titre: str
    url: str
    resume: str
    date: str | None = None


class VeilleSection(pydantic.BaseModel):
    axe: str
    points: list[VeilleItem]


class VeilleDigest(pydantic.BaseModel):
    titre: str
    synthese: str
    sections: list[VeilleSection]


def validate_digest(digest: VeilleDigest) -> list[str]:
    """Return every structural error that blocks publication; empty means valid."""
    errors: list[str] = []
    if not digest.titre.strip():
        errors.append("le titre de la synthèse est vide")
    if len(digest.synthese.strip()) < _MIN_SYNTHESIS_CHARS:
        errors.append(f"la synthèse fait moins de {_MIN_SYNTHESIS_CHARS} caractères")
    axes = [section.axe for section in digest.sections]
    if axes != list(AXES):
        errors.append(
            "les sections doivent être exactement, dans l'ordre : " + " | ".join(AXES)
        )
    for index, section in enumerate(digest.sections):
        label = section.axe or f"section {index + 1}"
        if len(section.points) < _MIN_POINTS_PER_SECTION:
            errors.append(
                f"« {label} » doit compter au moins {_MIN_POINTS_PER_SECTION} points"
            )
        for position, point in enumerate(section.points, start=1):
            prefix = f"« {label} » point {position}"
            if not point.titre.strip():
                errors.append(f"{prefix} : titre vide")
            if not _URL_RE.match(point.url.strip()):
                errors.append(f"{prefix} : URL invalide ({point.url!r})")
            if len(point.resume.strip()) < _MIN_SUMMARY_CHARS:
                errors.append(
                    f"{prefix} : résumé de moins de {_MIN_SUMMARY_CHARS} caractères"
                )
            if point.date is not None and not _DATE_RE.match(point.date):
                errors.append(f"{prefix} : date invalide ({point.date!r}), format AAAA-MM-JJ attendu")
    return errors


def quality_warnings(digest: VeilleDigest) -> list[str]:
    """Return non-blocking quality remarks about a valid digest."""
    warnings: list[str] = []
    for section in digest.sections:
        if len(section.points) < 3:
            warnings.append(f"« {section.axe} » ne compte que {len(section.points)} points")
    return warnings


def render_markdown(
    digest: VeilleDigest,
    window_start: _dt.date,
    window_end: _dt.date,
) -> str:
    """Render the two-level digest as Notion Markdown."""
    lines: list[str] = [
        f"> Période couverte : **{window_start.isoformat()}** au **{window_end.isoformat()}**",
        "",
        "## Synthèse",
        "",
        digest.synthese.strip(),
    ]
    for section in digest.sections:
        lines.append("")
        lines.append(f"## {section.axe}")
        lines.append("")
        for point in section.points:
            line = f"- **[{point.titre.strip()}]({point.url.strip()})** — {point.resume.strip()}"
            if point.date:
                line += f" *({point.date})*"
            lines.append(line)
    lines.append("")
    lines.append("---")
    lines.append("*Veille produite automatiquement par l'agent veille-ia-maths. Vérifiez les sources avant diffusion.*")
    return "\n".join(lines)
