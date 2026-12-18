"""Workflow-level tests for the veille, with the agent's research stubbed out."""

import asyncio
from datetime import timedelta

import pytest
from mistralai.workflows.testing import create_test_worker

from worker.veille import agent as veille_agent_module
from worker.veille.digest import AXES, VeilleDigest, VeilleItem, VeilleSection
from worker.workflows.veille_ia_maths import (
    VeilleIaMathsWorkflow,
    publish_to_notion_activity,
    run_veille_agent_activity,
)

WORKFLOW_EXECUTION_TIMEOUT = timedelta(seconds=15)


def make_item(index: int = 0) -> VeilleItem:
    return VeilleItem(
        titre=f"Résultat {index}",
        url=f"https://arxiv.org/abs/2612.000{index}",
        resume=f"Résumé suffisamment long pour passer la validation du point {index}.",
        date="2026-12-16",
    )


def valid_digest() -> VeilleDigest:
    return VeilleDigest(
        titre="Veille IA & Maths — semaine du 14 décembre",
        synthese=(
            "Une semaine marquée par la vérification formelle d'un résultat de combinatoire "
            "par un LLM et par un débat animé sur l'usage des tuteurs IA dans l'enseignement."
        ),
        sections=[VeilleSection(axe=axe, points=[make_item(0), make_item(1)]) for axe in AXES],
    )


def invalid_digest() -> VeilleDigest:
    digest = valid_digest()
    digest.sections = list(reversed(digest.sections))
    return digest


async def test_dry_run_returns_valid_digest_without_publication(
    temporal_env, monkeypatch
) -> None:
    calls: list[tuple[str, str, str | None]] = []

    async def fake_agent(window_start, window_end, feedback=None):
        calls.append((window_start, window_end, feedback))
        return valid_digest()

    monkeypatch.setattr(veille_agent_module, "run_veille_agent", fake_agent)

    async with create_test_worker(
        temporal_env,
        workflows=[VeilleIaMathsWorkflow],
        activities=[run_veille_agent_activity, publish_to_notion_activity],
    ):
        handle = await temporal_env.client.start_workflow(
            "veille-ia-maths",
            {"dry_run": True},
            id="test-veille-dry-run",
            task_queue="test-task-queue",
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        result = await asyncio.wait_for(handle.result(), timeout=20)

    assert result["dry_run"] is True
    assert result["page_url"] is None
    assert result["titre"].startswith("Veille IA & Maths")
    assert len(calls) == 1
    assert calls[0][2] is None


async def test_invalid_digest_is_regenerated_once_with_feedback(
    temporal_env, monkeypatch
) -> None:
    calls: list[str | None] = []

    async def fake_agent(window_start, window_end, feedback=None):
        calls.append(feedback)
        return invalid_digest() if feedback is None else valid_digest()

    monkeypatch.setattr(veille_agent_module, "run_veille_agent", fake_agent)

    async with create_test_worker(
        temporal_env,
        workflows=[VeilleIaMathsWorkflow],
        activities=[run_veille_agent_activity, publish_to_notion_activity],
    ):
        handle = await temporal_env.client.start_workflow(
            "veille-ia-maths",
            {"dry_run": True},
            id="test-veille-retry",
            task_queue="test-task-queue",
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        result = await asyncio.wait_for(handle.result(), timeout=20)

    assert len(calls) == 2
    assert calls[0] is None
    assert "ordre" in calls[1]


async def test_invalid_digest_after_retry_fails_the_workflow(
    temporal_env, monkeypatch
) -> None:
    async def fake_agent(window_start, window_end, feedback=None):
        return invalid_digest()

    monkeypatch.setattr(veille_agent_module, "run_veille_agent", fake_agent)

    async with create_test_worker(
        temporal_env,
        workflows=[VeilleIaMathsWorkflow],
        activities=[run_veille_agent_activity, publish_to_notion_activity],
    ):
        handle = await temporal_env.client.start_workflow(
            "veille-ia-maths",
            {"dry_run": True},
            id="test-veille-invalid",
            task_queue="test-task-queue",
            execution_timeout=WORKFLOW_EXECUTION_TIMEOUT,
        )
        with pytest.raises(Exception):
            await asyncio.wait_for(handle.result(), timeout=20)
