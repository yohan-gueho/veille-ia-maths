"""Publish a veille digest to Notion through the Notion connector."""

from __future__ import annotations

import datetime as _dt
import json
import re
import uuid

from mistralai.workflows.plugins.mistralai.connectors import ConnectorClient

from worker.veille.digest import VeilleDigest, render_markdown

DATABASE_TITLE = "Veille IA & Maths"
DATABASE_SCHEMA = 'CREATE TABLE ("Titre" TITLE, "Semaine" DATE, "Synthèse" RICH_TEXT)'
_COLLECTION_RE = re.compile(r"collection://[0-9a-fA-F-]+")
_URL_RE = re.compile(r"https?://[^\s\"'<>)]+")


async def publish(
    client: ConnectorClient,
    digest: VeilleDigest,
    window_start: _dt.date,
    parent_url: str | None,
) -> str:
    """Create the weekly page in the veille database and return its URL."""
    data_source_id, known_schema = await _resolve_data_source(client, parent_url)
    properties: dict[str, object] = {"Titre": digest.titre}
    if known_schema:
        properties["date:Semaine:start"] = window_start.isoformat()
    content = render_markdown(digest, window_start, window_start + _dt.timedelta(days=6))
    result = await client.call_tool(
        "notion-create-pages",
        {
            "parent": {"type": "data_source_id", "data_source_id": data_source_id},
            "pages": [{"properties": properties, "content": content}],
        },
    )
    page_url = _first_page_url(_tool_text(result))
    if not page_url:
        raise RuntimeError(f"publication Notion : URL de la page créée introuvable dans la réponse {_tool_text(result)[:400]!r}")
    return page_url


async def _resolve_data_source(client: ConnectorClient, parent_url: str | None) -> tuple[str, bool]:
    """Return (data source id, whether the veille schema is known)."""
    if parent_url:
        known = parent_url.startswith("collection://")
        data_source = parent_url if known else await _data_source_of(client, parent_url)
        if data_source is None:
            raise RuntimeError(f"cible Notion illisible : aucune data source trouvée pour {parent_url!r}")
        return data_source.removeprefix("collection://"), known

    existing = await _find_database(client, DATABASE_TITLE)
    if existing is not None:
        data_source = await _data_source_of(client, existing)
        if data_source is not None:
            return data_source.removeprefix("collection://"), False
        raise RuntimeError(f"la base Notion {existing!r} n'expose aucune data source")

    created = await client.call_tool(
        "notion-create-database",
        {"title": DATABASE_TITLE, "schema": DATABASE_SCHEMA},
    )
    database_url = _first_page_url(_tool_text(created))
    if not database_url:
        raise RuntimeError(f"création de la base Notion : URL introuvable dans la réponse {_tool_text(created)[:400]!r}")
    data_source = await _data_source_of(client, database_url)
    if data_source is None:
        raise RuntimeError(f"la base Notion créée {database_url!r} n'expose aucune data source")
    return data_source.removeprefix("collection://"), True


async def _find_database(client: ConnectorClient, title: str) -> str | None:
    result = await client.call_tool("notion-search", {"query": title, "page_size": 10})
    data = _tool_json(result)
    if data is None:
        return None
    for url in _collect_urls(data):
        if "notion.so" in url:
            return url
    return None


async def _data_source_of(client: ConnectorClient, url: str) -> str | None:
    result = await client.call_tool("notion-fetch", {"id": url})
    text = _tool_text(result)
    match = _COLLECTION_RE.search(text)
    if match:
        return match.group(0)
    data = _tool_json(result)
    if data is None:
        return None
    for url in _collect_urls(data):
        if url.startswith("collection://"):
            return url
    return None


def _tool_text(result: object) -> str:
    if isinstance(result, dict):
        content = result.get("content")
        if isinstance(content, list):
            return "\n".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
    return str(result)


def _tool_json(result: object) -> object | None:
    text = _tool_text(result).strip()
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None


def _collect_urls(data: object) -> list[str]:
    urls: list[str] = []
    stack = [data]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            for key, value in current.items():
                if key in ("url", "id") and isinstance(value, str):
                    if value.startswith(("http", "collection://")):
                        urls.append(value)
                    elif key == "id" and _looks_like_uuid(value):
                        urls.append(value)
                stack.append(value)
        elif isinstance(current, list):
            stack.extend(current)
    return urls


def _looks_like_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except (ValueError, AttributeError):
        return False
    return True


def _first_page_url(text: str) -> str | None:
    data = None
    try:
        data = json.loads(text.strip())
    except (json.JSONDecodeError, ValueError):
        pass
    candidates = _collect_urls(data) if data is not None else []
    for candidate in candidates:
        if candidate.startswith("collection://"):
            continue
        return candidate
    match = _URL_RE.search(text)
    return match.group(0) if match else None
