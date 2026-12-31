"""MCP server exposing the four note tools over stdio."""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from noterem.agent.tools import Toolbox


def build_server(tb: Toolbox) -> FastMCP:
    mcp = FastMCP("noterem")

    @mcp.tool()
    def semantic_search(query: str, k: int = 8, start: str | None = None, end: str | None = None,
                        kind: str | None = None) -> str:
        """노트 의미+키워드 검색. kind='summary'(요약) 또는 'chunk'(원문 조각). 날짜는 YYYY-MM-DD."""
        return tb.call("semantic_search", {"query": query, "k": k, "start": start, "end": end, "kind": kind})

    @mcp.tool()
    def filter_notes(start: str | None = None, end: str | None = None, folder: str | None = None,
                     limit: int = 50) -> str:
        """기간/폴더로 노트 목록(id·제목·날짜)을 조회."""
        return tb.call("filter_notes", {"start": start, "end": end, "folder": folder, "limit": limit})

    @mcp.tool()
    def get_summary(level: str, period: str) -> str:
        """기간 요약. level: note|month|quarter|year|topic, period 예: 2024-03, 2024-Q1, 2024."""
        return tb.call("get_summary", {"level": level, "period": period})

    @mcp.tool()
    def get_note(note_id: str) -> str:
        """노트 원문 전체를 id로 조회."""
        return tb.call("get_note", {"note_id": note_id})

    return mcp
