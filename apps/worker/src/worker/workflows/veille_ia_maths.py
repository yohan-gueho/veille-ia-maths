"""Weekly AI & mathematics watch: research with an agent, publish to Notion."""

from __future__ import annotations

import datetime

import pydantic
import mistralai.workflows as workflows
from mistralai.workflows import Depends
from mistralai.workflows.plugins.mistralai.connectors import (
    ConnectorClient,
    connector,
    uses_connectors,
)

from worker.veille.digest import VeilleDigest, quality_warnings, validate_digest

notion = connector("notion", run_as="deployment")


class VeilleInput(pydantic.BaseModel):
    parent_url: str | None = None
    dry_run: bool = False
    window_days: int = 7


class VeilleOutput(pydantic.BaseModel):
    titre: str
    synthese: str
    page_url: str | None = None
    dry_run: bool
    warnings: list[str] = pydantic.Field(default_factory=list)


@workflows.activity(
    name="veille-run-agent",
    start_to_close_timeout=datetime.timedelta(minutes=30),
    retry_policy_max_attempts=2,
)
async def run_veille_agent_activity(
    window_start: str,
    window_end: str,
    feedback: str | None = None,
) -> VeilleDigest:
    from worker.veille import agent

    return await agent.run_veille_agent(window_start, window_end, feedback)


@workflows.activity(
    name="veille-publish-notion",
    start_to_close_timeout=datetime.timedelta(minutes=5),
    retry_policy_max_attempts=1,
)
async def publish_to_notion_activity(
    digest: VeilleDigest,
    window_start: str,
    parent_url: str | None = None,
    notion_client: ConnectorClient = Depends(notion),
) -> str:
    from worker.veille import notion_publish

    return await notion_publish.publish(
        notion_client,
        digest,
        datetime.date.fromisoformat(window_start),
        parent_url,
    )


@workflows.workflow.define(name="veille-ia-maths")
@uses_connectors(notion)
class VeilleIaMathsWorkflow:
    @workflows.workflow.entrypoint
    async def run(self, params: VeilleInput) -> VeilleOutput:
        window_end = workflows.workflow.now().date()
        window_start = window_end - datetime.timedelta(days=params.window_days)
        start_iso = window_start.isoformat()
        end_iso = window_end.isoformat()

        digest = await run_veille_agent_activity(start_iso, end_iso)
        errors = validate_digest(digest)
        if errors:
            feedback = "\n".join(f"- {error}" for error in errors)
            digest = await run_veille_agent_activity(start_iso, end_iso, feedback)
            errors = validate_digest(digest)
            if errors:
                raise workflows.WorkflowError(
                    f"la synthèse de l'agent reste invalide après une correction : {'; '.join(errors)}",
                    non_retryable=True,
                )

        page_url = None
        if not params.dry_run:
            page_url = await publish_to_notion_activity(digest, start_iso, params.parent_url)
        return VeilleOutput(
            titre=digest.titre,
            synthese=digest.synthese,
            page_url=page_url,
            dry_run=params.dry_run,
            warnings=quality_warnings(digest),
        )
