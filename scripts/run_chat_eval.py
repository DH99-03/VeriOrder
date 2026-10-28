"""챗봇 평가 실행: 질문 20개의 값·근거·거부·되묻기를 정답과 비교해 표로 낸다(spec FR-530).

사용: py -3.11 -m uv run python scripts/run_chat_eval.py [--live-model]
--live-model은 실제 Claude 분류기로 돌린다(.env의 LLM_API_KEY, LLM_MODEL 필요). 질문·합의는 모두 가상 자료다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vibecoding_project.adapters.graphs.chat_eval import main  # noqa: E402

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # Windows 콘솔(cp949)에서도 한글이 깨지지 않게
    raise SystemExit(main())
