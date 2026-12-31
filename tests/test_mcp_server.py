import asyncio
import json
from datetime import datetime, timezone

from noterem.store import db
from noterem.store.index import VectorIndex
from noterem.interfaces.mcp_server import build_server
from noterem.agent.tools import Toolbox


def test_four_tools_and_get_summary(tmp_path, fake_ollama):
    conn = db.connect(tmp_path / "a.db")
    conn.execute("INSERT INTO summaries VALUES('month:2024-03','month','2024-03','3월 요약','[\"n1\"]','now',0)")
    conn.commit()
    srv = build_server(Toolbox(conn, VectorIndex(tmp_path / "v", fake_ollama), "Asia/Seoul"))
    names = {t.name for t in asyncio.run(srv.list_tools())}
    assert names == {"semantic_search", "filter_notes", "get_summary", "get_note"}
    res = asyncio.run(srv.call_tool("get_summary", {"level": "month", "period": "2024-03"}))
    blob = json.dumps(res, default=lambda o: getattr(o, "text", str(o)), ensure_ascii=False)
    assert "3월 요약" in blob
