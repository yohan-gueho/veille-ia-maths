"""Tests for the Notion publication logic, against a fake connector client."""

import datetime
import json

import pytest

from worker.veille.digest import AXES, VeilleDigest, VeilleItem, VeilleSection
from worker.veille import notion_publish

WINDOW_START = datetime.date(2026, 12, 14)


def make_digest() -> VeilleDigest:
    return VeilleDigest(
        titre="Veille IA & Maths — semaine du 14 décembre",
        synthese="Synthèse de la semaine.",
        sections=[
            VeilleSection(axe=axe, points=[
                VeilleItem(titre="T", url="https://example.org", resume="Un résumé suffisant.")
            ])
            for axe in AXES
        ],
    )


class FakeNotionClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def call_tool(self, tool_name, arguments):
        self.calls.append((tool_name, arguments))
        return self.responses.pop(0)


def mcp_result(payload) -> dict:
    return {"content": [{"type": "text", "text": json.dumps(payload)}]}


@pytest.fixture
def digest() -> VeilleDigest:
    return make_digest()


async def test_publish_to_explicit_data_source(digest):
    client = FakeNotionClient([
        mcp_result({"results": [{"url": "https://notion.so/new-page", "object": "page"}]}),
    ])
    url = await notion_publish.publish(
        client, digest, WINDOW_START, "collection://f336d0bc-b841-465b-8045-024475c079dd"
    )
    assert url == "https://notion.so/new-page"
    tool, arguments = client.calls[0]
    assert tool == "notion-create-pages"
    assert arguments["parent"] == {
        "type": "data_source_id",
        "data_source_id": "f336d0bc-b841-465b-8045-024475c079dd",
    }
    page = arguments["pages"][0]
    assert page["properties"]["Titre"] == digest.titre
    assert page["properties"]["date:Semaine:start"] == "2026-12-14"
    assert "## Synthèse" in page["content"]


async def test_existing_database_is_reused_without_date_property(digest):
    client = FakeNotionClient([
        mcp_result({"results": [{"url": "https://notion.so/veille-db", "object": "database"}]}),
        mcp_result({"url": "https://notion.so/veille-db", "data_sources": [{"url": "collection://abc"}]}),
        mcp_result({"results": [{"url": "https://notion.so/weekly-page"}]}),
    ])
    url = await notion_publish.publish(client, digest, WINDOW_START, None)
    assert url == "https://notion.so/weekly-page"
    tool, arguments = client.calls[-1]
    assert tool == "notion-create-pages"
    assert "date:Semaine:start" not in arguments["pages"][0]["properties"]


async def test_missing_database_is_created(digest):
    client = FakeNotionClient([
        mcp_result({"results": []}),
        mcp_result({"url": "https://notion.so/created-db"}),
        mcp_result({"url": "https://notion.so/created-db", "data_sources": [{"url": "collection://xyz"}]}),
        mcp_result({"results": [{"url": "https://notion.so/first-entry"}]}),
    ])
    url = await notion_publish.publish(client, digest, WINDOW_START, None)
    assert url == "https://notion.so/first-entry"
    tool, arguments = client.calls[1]
    assert tool == "notion-create-database"
    assert arguments["title"] == notion_publish.DATABASE_TITLE


async def test_parent_page_is_fetched_for_its_data_source(digest):
    client = FakeNotionClient([
        mcp_result({"url": "https://notion.so/parent", "data_sources": [{"url": "collection://pqrs"}]}),
        mcp_result({"results": [{"url": "https://notion.so/entry"}]}),
    ])
    url = await notion_publish.publish(client, digest, WINDOW_START, "https://notion.so/parent")
    assert url == "https://notion.so/entry"


async def test_unreadable_parent_fails(digest):
    client = FakeNotionClient([
        mcp_result({"url": "https://notion.so/parent"}),
    ])
    with pytest.raises(RuntimeError, match="aucune data source"):
        await notion_publish.publish(client, digest, WINDOW_START, "https://notion.so/parent")


async def test_create_without_page_url_fails(digest):
    client = FakeNotionClient([
        mcp_result({"results": []}),
        mcp_result({"url": "https://notion.so/created-db"}),
        mcp_result({"url": "https://notion.so/created-db", "data_sources": [{"url": "collection://xyz"}]}),
        mcp_result({"results": []}),
    ])
    with pytest.raises(RuntimeError, match="URL de la page créée introuvable"):
        await notion_publish.publish(client, digest, WINDOW_START, None)


async def test_plain_text_response_is_parsed_with_regex(digest):
    client = FakeNotionClient([
        mcp_result({"results": [{"url": "https://notion.so/veille-db", "object": "database"}]}),
        mcp_result({"url": "https://notion.so/veille-db", "data_sources": [{"url": "collection://abc"}]}),
        {"content": [{"type": "text", "text": "Page créée : https://notion.so/regex-page"}]},
    ])
    url = await notion_publish.publish(client, digest, WINDOW_START, None)
    assert url == "https://notion.so/regex-page"
