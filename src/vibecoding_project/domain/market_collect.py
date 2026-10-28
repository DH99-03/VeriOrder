from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Protocol

from vibecoding_project.domain.market import MarketReading, ReadStatus, StoredReading


class SourceError(Exception):
    """바깥 서비스를 못 읽었다. reason에는 사용자에게 보일 수 있는 짧은 설명만 넣는다(키·주소 금지)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class Target:
    """수집할 품목 하나. unit은 못 읽어도 줄에 남길 단위다."""

    item_code: str
    unit: str


class MarketSource(Protocol):
    """바깥 시세 서비스 하나. 실제 연결(KAMIS 등)은 이 약속을 지킨다."""

    name: str

    def targets(self) -> Sequence[Target]: ...

    def fetch(self, target: Target) -> Sequence[MarketReading]:
        """읽은 날짜들의 줄을 돌려준다. 값이 하나도 없으면 빈 목록, 못 읽으면 SourceError."""
        ...


class MarketStore(Protocol):
    """시세 저장소. 못 읽음·내용 없음이 이미 읽은 값을 덮어쓰면 안 된다(FR-034)."""

    def save(self, reading: MarketReading) -> StoredReading: ...


@dataclass
class CollectReport:
    saved: int = 0
    empty: int = 0
    failed: list[str] = field(default_factory=list)  # 못 읽은 '출처:품목' 목록


def collect(sources: Sequence[MarketSource], store: MarketStore, *, today: date) -> CollectReport:
    """모든 출처의 모든 품목을 받아 저장한다. 하나가 실패해도 나머지는 계속한다."""
    report = CollectReport()
    for source in sources:
        for target in source.targets():
            _collect_one(source, target, store, today, report)
    return report


def _collect_one(source: MarketSource, target: Target, store: MarketStore, today: date, report: CollectReport) -> None:
    try:
        readings = source.fetch(target)
    except SourceError as error:
        # 못 읽은 날도 줄로 남겨야 화면이 "지난 값 + 못 읽었습니다"를 보일 수 있다
        store.save(_placeholder(source, target, today, ReadStatus.FAILED, error.reason))
        report.failed.append(f"{source.name}:{target.item_code}")
        return
    if not readings:
        store.save(_placeholder(source, target, today, ReadStatus.EMPTY, "자료 없음"))
        report.empty += 1
        return
    for reading in readings:
        store.save(reading)
        report.saved += 1


def _placeholder(source: MarketSource, target: Target, today: date, status: ReadStatus, reason: str) -> MarketReading:
    return MarketReading(source.name, target.item_code, today, status, None, target.unit, {"reason": reason})
