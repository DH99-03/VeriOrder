"""층 규칙(의존은 안쪽으로만)을 자동으로 확인한다. 지금까지는 손으로 grep으로만 확인했다.

domain/은 프레임워크·모델·DB·네트워크 라이브러리와 바깥 층(adapters, entrypoints)을 가져오지 않는다."""
import ast
import unittest
from pathlib import Path

DOMAIN = Path(__file__).resolve().parents[1] / "src" / "vibecoding_project" / "domain"
FORBIDDEN = (
    "langgraph", "langchain", "langsmith", "anthropic", "openai", "httpx", "requests", "urllib", "supabase",
    "vibecoding_project.adapters", "vibecoding_project.entrypoints", "vibecoding_project.routes", "api",
)


def imports_of(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            found.add(node.module)
    return found


def is_forbidden(module: str) -> bool:
    return any(module == name or module.startswith(name + ".") for name in FORBIDDEN)


class DomainLayerTest(unittest.TestCase):
    def test_domain_files_exist(self):
        self.assertGreater(len(list(DOMAIN.glob("*.py"))), 20)

    def test_domain_imports_no_framework_model_db_network_or_outer_layer(self):
        broken = {
            path.name: sorted(m for m in imports_of(path) if is_forbidden(m))
            for path in sorted(DOMAIN.glob("*.py"))
            if any(is_forbidden(m) for m in imports_of(path))
        }
        self.assertEqual(broken, {}, "domain/이 바깥 층이나 외부 라이브러리를 가져왔습니다. 약속(Protocol)만 정의하고 구현은 adapters/에 두세요.")

    def test_the_checker_itself_catches_a_forbidden_import(self):
        self.assertTrue(is_forbidden("langgraph.graph"))
        self.assertTrue(is_forbidden("vibecoding_project.adapters.supabase_rest"))
        self.assertFalse(is_forbidden("vibecoding_project.domain.catalog"))
        self.assertFalse(is_forbidden("dataclasses"))


if __name__ == "__main__":
    unittest.main()
