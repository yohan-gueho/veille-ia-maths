"""Tests for the veille digest model: validation and Markdown rendering."""

import datetime

from worker.veille.digest import (
    AXES,
    VeilleDigest,
    VeilleItem,
    VeilleSection,
    quality_warnings,
    render_markdown,
    validate_digest,
)

WINDOW_START = datetime.date(2026, 12, 14)
WINDOW_END = datetime.date(2026, 12, 20)


def make_item(**overrides) -> VeilleItem:
    values = {
        "titre": "Un LLM résout un problème ouvert de combinatoire",
        "url": "https://arxiv.org/abs/2612.01234",
        "resume": "Un modèle de langage établit une borne nouvelle sur un problème de Ramsey, vérifiée dans Lean.",
        "date": "2026-12-16",
    }
    values.update(overrides)
    return VeilleItem(**values)


def make_digest() -> VeilleDigest:
    return VeilleDigest(
        titre="Veille IA & Maths — semaine du 14 décembre",
        synthese=(
            "Une semaine marquée par la vérification formelle d'un résultat de combinatoire "
            "par un LLM et par un débat animé sur l'usage des tuteurs IA dans l'enseignement."
        ),
        sections=[
            VeilleSection(axe=axe, points=[make_item(), make_item(url="https://example.org/a")])
            for axe in AXES
        ],
    )


class TestValidateDigest:
    def test_valid_digest_has_no_errors(self):
        assert validate_digest(make_digest()) == []

    def test_wrong_axis_order_is_rejected(self):
        digest = make_digest()
        digest.sections = list(reversed(digest.sections))
        errors = validate_digest(digest)
        assert any("ordre" in error for error in errors)

    def test_missing_section_is_rejected(self):
        digest = make_digest()
        digest.sections = digest.sections[:3]
        errors = validate_digest(digest)
        assert any("exactement" in error for error in errors)

    def test_invalid_url_is_rejected(self):
        digest = make_digest()
        digest.sections[0].points[0].url = "arxiv.org/abs/2612.01234"
        errors = validate_digest(digest)
        assert any("URL invalide" in error for error in errors)

    def test_too_short_summary_is_rejected(self):
        digest = make_digest()
        digest.sections[1].points[0].resume = "Court."
        errors = validate_digest(digest)
        assert any("résumé" in error for error in errors)

    def test_bad_date_format_is_rejected(self):
        digest = make_digest()
        digest.sections[2].points[0].date = "16/12/2026"
        errors = validate_digest(digest)
        assert any("date" in error for error in errors)

    def test_single_point_section_is_rejected(self):
        digest = make_digest()
        digest.sections[3].points = digest.sections[3].points[:1]
        errors = validate_digest(digest)
        assert any("au moins 2 points" in error for error in errors)


class TestQualityWarnings:
    def test_two_points_is_a_warning(self):
        digest = make_digest()
        for section in digest.sections[1:]:
            section.points.append(make_item(url="https://example.org/third"))
        digest.sections[0].points = digest.sections[0].points[:2]
        warnings = quality_warnings(digest)
        assert warnings == ["« Nouveaux résultats » ne compte que 2 points"]

    def test_five_points_is_not_a_warning(self):
        digest = make_digest()
        for section in digest.sections:
            section.points = [make_item(url=f"https://example.org/{i}") for i in range(5)]
        assert quality_warnings(digest) == []


class TestRenderMarkdown:
    def test_renders_every_axis_and_url(self):
        markdown = render_markdown(make_digest(), WINDOW_START, WINDOW_END)
        for axe in AXES:
            assert f"## {axe}" in markdown
        assert "https://arxiv.org/abs/2612.01234" in markdown
        assert "2026-12-14" in markdown and "2026-12-20" in markdown

    def test_renders_point_date(self):
        markdown = render_markdown(make_digest(), WINDOW_START, WINDOW_END)
        assert "*(2026-12-16)*" in markdown
