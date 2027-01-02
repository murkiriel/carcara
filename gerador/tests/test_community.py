"""Os arquivos de comunidade: os formulários não podem calar o robô, e os links e comandos que eles citam existem."""
import re
import unittest
from pathlib import Path

from carcara import alert, catalog

REPO = Path(__file__).resolve().parent.parent.parent
TEMPLATES = REPO / ".github" / "ISSUE_TEMPLATE"


class IssueFormsTest(unittest.TestCase):
    def forms(self):
        return [path for path in sorted(TEMPLATES.glob("*.yml")) if path.name != "config.yml"]

    def test_form_titles_never_collide_with_the_issues_of_the_robot(self):
        robot = {alert.GENERATION.title, alert.STALE.title, alert.BROKEN.title}
        self.assertEqual(2, len(self.forms()))
        for path in self.forms():
            title = re.search(r'(?m)^title: "(.*)"$', path.read_text(encoding="utf-8")).group(1).strip()
            self.assertFalse([other for other in robot if title.startswith(other) or other.startswith(title)], path.name)

    def test_forms_ask_for_no_label_that_may_not_exist(self):
        for path in self.forms():
            self.assertNotRegex(path.read_text(encoding="utf-8"), r"(?m)^labels:")


class CommandsTest(unittest.TestCase):
    def test_the_contributing_commands_are_the_ones_of_the_tests_workflow(self):
        workflow = (REPO / ".github" / "workflows" / "testes.yml").read_text(encoding="utf-8")
        guide = (REPO / "CONTRIBUTING.md").read_text(encoding="utf-8")
        for command in ("python -m unittest discover -s tests -t .", "python -m ruff check --config ruff.toml . ../exemplos",
                        "python -m mypy",
                        "pip install --require-hashes -r requirements-dev.txt"):
            self.assertIn(command, workflow)
            self.assertIn(command, guide)


def anchors(text: str) -> set:
    """As âncoras que o GitHub cria para os títulos de um documento."""
    headings = re.findall(r"(?m)^#{1,6} +(.+?) *$", re.sub(r"(?ms)^ *```.*?^ *```", "", text))
    found = {re.sub(r"[^\w\- ]", "", re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title).lower()).replace(" ", "-")
             for title in headings}
    return found | set(re.findall(r'<a (?:id|name)="([^"]+)"', text))


class LinksTest(unittest.TestCase):
    """O README foi reorganizado: link para arquivo ou título do próprio repositório não pode ficar quebrado."""

    def documents(self):
        return [*REPO.glob("*.md"), *REPO.glob("docs/*.md"), *REPO.glob("gerador/*.md")]

    def test_relative_links_and_anchors_exist(self):
        broken = []
        for path in self.documents():
            text = path.read_text(encoding="utf-8")
            for target in re.findall(r"\]\(([^()\s]+)\)", text):
                if re.match(r"[a-z]+:", target):
                    continue
                name, _, anchor = target.partition("#")
                other = (path.parent / name).resolve() if name else path
                if not other.exists():
                    broken.append(f"{path.name}: {target}")
                elif anchor and other.suffix == ".md" and anchor not in anchors(other.read_text(encoding="utf-8")):
                    broken.append(f"{path.name}: {target}")
        self.assertEqual([], broken)

    def test_the_anchors_the_generator_writes_in_the_readme_exist(self):
        readme = (REPO / "README.md").read_text(encoding="utf-8")
        for anchor in re.findall(r"\]\(#([^)]+)\)", Path(catalog.__file__).read_text(encoding="utf-8")):
            self.assertIn(anchor, anchors(readme))

    def test_the_cover_image_is_light(self):
        self.assertLess((REPO / "docs" / "img" / "mapa.png").stat().st_size, 300_000)


if __name__ == "__main__":
    unittest.main()
