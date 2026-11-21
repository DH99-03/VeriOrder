"""챗봇 평가(spec FR-530, SC-501·511). 질문 20개를 그래프에 넣어 값·근거·거부·되묻기가 정답과 같은지 표로 낸다.

기본은 정답 분류(고정 표)를 쓰는 **규칙 층 평가**이고, `--live-model`은 실제 Claude 분류기로 같은 질문을 돌린다(키가 있을 때만).
질문·합의·정답은 모두 가상 자료이며 실제 현업 성과가 아니다."""

import argparse
import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from vibecoding_project.adapters.catalog_json import load_catalog
from vibecoding_project.adapters.env_file import read_setting
from vibecoding_project.adapters.graphs.chat_graph import ChatGraph
from vibecoding_project.adapters.memory_agreement_reader import MemoryAgreementReader
from vibecoding_project.domain.chat import AgreementFact, AgreementKind, ChatIntent, ChatTurn, Classification

ROOT = Path(__file__).resolve().parents[4]
EVAL_FILE = ROOT / "fixtures" / "chat" / "eval_questions.json"


@dataclass(frozen=True)
class EvalCase:
    id: str
    category: str
    question: str
    classification: Classification  # 이상적인 분류기가 낼 결과(규칙 층 평가에 쓴다)
    expected: dict


@dataclass(frozen=True)
class CaseResult:
    case_id: str
    category: str
    passed: bool
    failures: tuple[str, ...]
    intent: str
    duration_ms: float


class TableClassifier:
    """질문 문자열 → 정답 분류를 고정한 표. 모델 없이 규칙 층(조회·거부·되묻기)만 평가한다."""

    def __init__(self, cases: Sequence[EvalCase]) -> None:
        self._table = {c.question: c.classification for c in cases}

    def classify(self, question: str, history: Sequence[ChatTurn]) -> Classification:
        return self._table.get(question, Classification(ChatIntent.UNCLEAR))


def load_eval(path: Path) -> tuple[list[AgreementFact], list[EvalCase]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    facts = [_fact(item) for item in raw["facts"]]
    cases = [EvalCase(q["id"], q["category"], q["question"], _classification(q["classification"]), q["expected"]) for q in raw["questions"]]
    return facts, cases


def build_graph(facts: Sequence[AgreementFact], cases: Sequence[EvalCase], classifier=None) -> ChatGraph:
    catalog = load_catalog(ROOT / "fixtures" / "catalog" / "products.json", ROOT / "fixtures" / "catalog" / "customers.json")
    return ChatGraph(classifier or TableClassifier(cases), MemoryAgreementReader(facts), catalog)


def run_cases(cases: Sequence[EvalCase], graph, timer: Callable[[], float] = time.perf_counter) -> list[CaseResult]:
    results = []
    for case in cases:
        begin = timer()
        result = graph.ask(case.question)
        elapsed_ms = (timer() - begin) * 1000
        failures = _judge(case.expected, result.answer)
        results.append(CaseResult(case.id, case.category, not failures, tuple(failures), result.answer.intent.value, elapsed_ms))
    return results


def summarize(results: Sequence[CaseResult]) -> dict:
    by_category: dict[str, tuple[int, int]] = {}
    for result in results:
        passed, total = by_category.get(result.category, (0, 0))
        by_category[result.category] = (passed + result.passed, total + 1)
    return {"total": len(results), "passed": sum(r.passed for r in results), "by_category": by_category,
            "mean_ms": sum(r.duration_ms for r in results) / len(results) if results else 0.0}


def render(results: Sequence[CaseResult], mode: str) -> str:
    summary = summarize(results)
    lines = [f"챗봇 평가 ({mode})", f"{'ID':4} {'종류':12} {'결과':5} {'의도':16} {'ms':>8}  사유"]
    for r in results:
        lines.append(f"{r.case_id:4} {r.category:12} {'PASS' if r.passed else 'FAIL':5} {r.intent:16} {r.duration_ms:8.1f}  {'; '.join(r.failures)}")
    lines.append("")
    lines.append(f"{summary['total']}개 중 {summary['passed']}개 통과")
    lines += [f"  {name}: {passed}/{total}" for name, (passed, total) in summary["by_category"].items()]
    lines.append(f"평균 소요 {summary['mean_ms']:.1f}ms (질문 처리 전체, 이 PC 로컬 1회)")
    lines.append("모델 호출 토큰·비용: 측정 안 함")
    lines.append("이 결과는 가상 자료(fixtures)로 잰 값이며 실제 현업 성과가 아니다. 정답은 한솔 확인 전의 가정이다(spec Q-26).")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="챗봇 평가: 질문의 값·근거·거부·되묻기를 정답과 비교한다")
    parser.add_argument("--live-model", action="store_true", help="실제 Claude 분류기로 돌린다(LLM_API_KEY, LLM_MODEL 필요)")
    parser.add_argument("--questions", type=Path, default=EVAL_FILE, help="질문·합의·정답 파일(기본: fixtures/chat/eval_questions.json)")
    parser.add_argument("--env-root", type=Path, default=ROOT, help=".env를 찾을 폴더")
    args = parser.parse_args(argv)
    if not args.questions.is_file():
        print(f"질문 파일을 열 수 없습니다: {args.questions}. 원인: 파일이 없습니다. 해결: --questions 경로를 확인해 주세요.")
        return 2
    facts, cases = load_eval(args.questions)
    classifier, mode = None, "고정 분류기: 규칙 층만"
    if args.live_model:
        key, model = read_setting("LLM_API_KEY", args.env_root), read_setting("LLM_MODEL", args.env_root)
        if not key or not model:
            print("실제 모델 평가를 할 수 없습니다. 원인: 환경변수 LLM_API_KEY 또는 LLM_MODEL이 없습니다. 해결: 강사님 키를 .env에 직접 넣은 뒤 다시 실행해 주세요.")
            return 2
        from vibecoding_project.adapters.llm_provider import build_classifier, provider_name

        provider = provider_name(read_setting("LLM_PROVIDER", args.env_root))
        classifier, mode = build_classifier(provider, key, model), f"실제 모델 분류기({provider}, {model})"
    results = run_cases(cases, build_graph(facts, cases, classifier))
    print(render(results, mode))
    return 0 if all(r.passed for r in results) else 1


def _judge(expected: dict, answer) -> list[str]:
    failures = []
    if answer.intent.value != expected["intent"]:
        failures.append(f"의도 {answer.intent.value}≠{expected['intent']}")
    failures += [f"'{text}' 없음" for text in expected["contains"] if text not in answer.text]
    failures += [f"'{text}' 있음" for text in expected["not_contains"] if text in answer.text]
    if answer.refused != expected["refused"]:
        failures.append(f"거부 {answer.refused}≠{expected['refused']}")
    if (answer.clarification is not None) != expected["clarification"]:
        failures.append("되묻기 여부 다름")
    if expected["sources"] is not None and [s.id for s in answer.sources] != expected["sources"]:
        failures.append(f"근거 {[s.id for s in answer.sources]}≠{expected['sources']}")
    return failures


def _classification(raw: dict) -> Classification:
    kind = raw.get("kind")
    return Classification(ChatIntent(raw["intent"]), raw.get("customer"), raw.get("product"), AgreementKind(kind) if kind else None)


def _fact(item: dict) -> AgreementFact:
    number, day = item.get("value_number"), item.get("value_date")
    return AgreementFact(
        item["id"], item["customer"], item.get("product"), AgreementKind(item["kind"]),
        Decimal(number) if number is not None else None, date.fromisoformat(day) if day else None,
        item.get("unit"), item.get("currency"), item["summary"], item["state"], item["mail"], None)
