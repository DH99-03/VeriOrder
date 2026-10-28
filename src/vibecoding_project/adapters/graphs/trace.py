"""단계 기록. 단계 이름·시각·소요·짧은 결과 요약만 남긴다. 키와 원문 전체는 넣지 않는다(spec FR-523, NFR-501)."""

import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

MAX_SUMMARY_CHARS = 120
_SECRET = re.compile(
    r"sk-[A-Za-z0-9_\-]{10,}"
    r"|eyJ[A-Za-z0-9_\-]{10,}(?:\.[A-Za-z0-9_\-]+)*"
    r"|sb_(?:secret|publishable)_[A-Za-z0-9]{6,}"
    r"|Bearer\s+[A-Za-z0-9._\-]{16,}"
)


@dataclass(frozen=True)
class StepRecord:
    name: str
    started_at: datetime
    duration_ms: float
    summary: str

    def as_dict(self) -> dict:
        return {"name": self.name, "started_at": self.started_at.isoformat(), "duration_ms": self.duration_ms,
                "summary": self.summary}


def safe_summary(text: str) -> str:
    """키처럼 보이는 문자열을 가리고 길면 자른다. 원문이 통째로 기록에 들어가는 것을 막는다."""
    masked = _SECRET.sub("***", text)
    return masked if len(masked) <= MAX_SUMMARY_CHARS else masked[:MAX_SUMMARY_CHARS] + "…"


def traced(
    name: str,
    fn: Callable[[Any], Mapping[str, Any]],
    summarize: Callable[[Mapping[str, Any]], str],
    *,
    clock: Callable[[], float] = time.perf_counter,
    now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> Callable[[Any], dict]:
    """노드를 감싸 한 번 실행할 때마다 기록 한 줄을 더한다. 노드가 실패하면 숨기지 않고 그대로 올린다."""

    def node(state: Any) -> dict:
        started, begin = now(), clock()
        update = dict(fn(state))
        duration_ms = (clock() - begin) * 1000
        return {**update, "steps": [StepRecord(name, started, duration_ms, safe_summary(summarize(update)))]}

    return node
