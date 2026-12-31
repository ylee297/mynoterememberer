"""Synthetic demo notes so a fresh install can be tried without touching real notes."""
from __future__ import annotations

from datetime import datetime, timezone

from noterem.store import db

THEMES = [
    ("운동", "오늘 {n}번째로 러닝을 했다. 숨이 차지만 기분이 좋다. 꾸준히 하는 게 목표다."),
    ("이직 고민", "회사를 계속 다녀야 할지 고민이다. 성장하고 있는지 모르겠다. 다른 팀 이야기를 들어봤다."),
    ("독서", "책을 읽다가 인상 깊은 문장을 만났다. 천천히 읽는 습관을 들이고 싶다."),
    ("Side project", "Worked on my side project tonight. Shipping something small every week feels right."),
    ("가족", "주말에 가족과 저녁을 먹었다. 바쁘다는 핑계로 연락을 미뤘던 게 마음에 걸린다."),
]
FIRST_YEAR, YEARS = 2022, 3


def synthetic_notes() -> list[db.Note]:
    notes = []
    for i in range(30):
        theme, body = THEMES[i % len(THEMES)]
        year = FIRST_YEAR + (i // 10)
        month = 1 + (i * 5) % 12
        t = datetime(year, month, 1 + i % 27, 3, tzinfo=timezone.utc)
        title = f"{theme} #{i + 1}"
        text = body.format(n=i + 1)
        notes.append(db.Note(f"demo-{i}", title, "Demo", t, t, text, db.hash_note(title, text)))
    return notes
