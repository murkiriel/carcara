"""Os arquivos de comunidade: os formulários não podem calar o robô, e os links e comandos que eles citam existem."""
import re
import unittest
from pathlib import Path

from carcara import alert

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


if __name__ == "__main__":
    unittest.main()
