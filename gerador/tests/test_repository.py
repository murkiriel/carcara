"""O que o repositório promete sobre si mesmo: licenças no lugar, dados gerados fora do git, e nenhum arquivo
rastreado com caminho de máquina local, e-mail pessoal ou o nome de quem usa os pacotes."""
import hashlib
import re
import subprocess
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent

# Caminhos de máquina e e-mails pessoais. Montados em pedaços para este arquivo não casar com as próprias regras.
LOCAL_PATTERNS = [
    re.compile(r"[A-Za-z]:" + r"\\" + r"(Users|RE)" + r"\\"),
    re.compile("/" + "Users" + "/"),
    re.compile("App" + "Data"),
    re.compile(r"@(g" + r"mail|hot" + r"mail|out" + r"look|ya" + r"hoo)\."),
]

# Nomes que não podem aparecer em arquivo nenhum, guardados só pelo sha256 da palavra em minúsculas e sem
# separadores: a lista não revela o que proíbe.
FORBIDDEN_WORD_HASHES = {
    "7d1f49f334d419f1ac95a46661c8b712c699b3486decc57377c4f89ec8f94c4b",
}


def tracked_files():
    done = subprocess.run(["git", "ls-files", "-z"], cwd=REPO, capture_output=True)
    if done.returncode != 0:
        return None
    return [REPO / name for name in done.stdout.decode("utf-8").split("\0") if name]


def words_and_pairs(text: str):
    """Cada palavra e cada par de palavras vizinhas, em minúsculas e colados ('Nome Composto' -> 'nomecomposto')."""
    words = re.findall(r"[a-zà-ÿ0-9]+", text.lower())
    yield from words
    for first, second in zip(words, words[1:]):
        yield first + second


def digest(word: str) -> str:
    return hashlib.sha256(word.encode("utf-8")).hexdigest()


class LicencesTest(unittest.TestCase):
    def test_data_licence_at_the_root(self):
        text = (REPO / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("Open Database License", text)

    def test_code_licence_in_the_generator(self):
        text = (REPO / "gerador" / "LICENSE").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("MIT License"))


class LockedRequirementsTest(unittest.TestCase):
    """Decisão D14: as dependências diretas ficam em requirements.in, e o requirements.txt, gerado dele, trava todas,
    transitivas incluídas, com versão exata e hash, para o `pip install --require-hashes` dos workflows."""

    GENERATOR = REPO / "gerador"

    @staticmethod
    def requirements(text: str):
        """{nome: versão} das linhas `nome==versão` (sem comentários, continuações nem opções)."""
        found = {}
        for line in text.splitlines():
            match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;#\\]+)", line)
            if match:
                found[match.group(1).lower()] = match.group(2)
        return found

    def setUp(self):
        self.direct = (self.GENERATOR / "requirements.in").read_text(encoding="utf-8")
        self.locked = (self.GENERATOR / "requirements.txt").read_text(encoding="utf-8")

    def test_direct_dependencies_are_pinned(self):
        lines = [line.split("#")[0].strip() for line in self.direct.splitlines()]
        lines = [line for line in lines if line]
        self.assertTrue(lines)
        for line in lines:
            self.assertRegex(line, r"^[A-Za-z0-9][A-Za-z0-9._-]*==\S+$")

    def test_the_lock_has_every_direct_dependency_in_the_same_version(self):
        locked = self.requirements(self.locked)
        for name, version in self.requirements(self.direct).items():
            self.assertEqual(version, locked.get(name), name)

    def test_every_locked_package_has_an_exact_version_and_a_hash(self):
        blocks = re.split(r"\n(?=[A-Za-z0-9])", self.locked)
        packages = [block for block in blocks if re.match(r"^[A-Za-z0-9]", block)]
        self.assertGreater(len(packages), len(self.requirements(self.direct)), "faltam as transitivas")
        for block in packages:
            self.assertRegex(block, r"^[A-Za-z0-9][A-Za-z0-9._-]*==\S+ \\\n", block.splitlines()[0])
            self.assertRegex(block, r"--hash=sha256:[0-9a-f]{64}", block.splitlines()[0])

    def test_the_lock_says_how_to_regenerate_it(self):
        head = "\n".join(self.locked.splitlines()[:3])
        self.assertIn("pip compile gerador/requirements.in --generate-hashes --python-version 3.12 "
                      "-o gerador/requirements.txt", head)


class DevRequirementsTest(unittest.TestCase):
    """O requirements-dev.txt (ruff e mypy do CI, mais as dependências da geração) é travado como o da geração e não
    pode divergir dele: o CI tem de testar com as versões que a geração usa."""

    GENERATOR = REPO / "gerador"

    def setUp(self):
        self.direct = (self.GENERATOR / "requirements-dev.in").read_text(encoding="utf-8")
        self.locked = (self.GENERATOR / "requirements-dev.txt").read_text(encoding="utf-8")
        self.generation = (self.GENERATOR / "requirements.txt").read_text(encoding="utf-8")

    def test_the_tools_are_pinned_in_the_input_file(self):
        pinned = LockedRequirementsTest.requirements(self.direct)
        self.assertEqual({"ruff", "mypy"}, set(pinned))

    def test_the_lock_has_the_tools_in_the_pinned_version(self):
        locked = LockedRequirementsTest.requirements(self.locked)
        for name, version in LockedRequirementsTest.requirements(self.direct).items():
            self.assertEqual(version, locked.get(name), name)

    def test_the_generation_packages_keep_the_generation_versions(self):
        locked = LockedRequirementsTest.requirements(self.locked)
        for name, version in LockedRequirementsTest.requirements(self.generation).items():
            self.assertEqual(version, locked.get(name), name)

    def test_every_locked_package_has_an_exact_version_and_a_hash(self):
        blocks = re.split(r"\n(?=[A-Za-z0-9])", self.locked)
        packages = [block for block in blocks if re.match(r"^[A-Za-z0-9]", block)]
        self.assertTrue(packages)
        for block in packages:
            self.assertRegex(block, r"^[A-Za-z0-9][A-Za-z0-9._-]*==\S+ \\\n", block.splitlines()[0])
            self.assertRegex(block, r"--hash=sha256:[0-9a-f]{64}", block.splitlines()[0])

    def test_the_lock_says_how_to_regenerate_it(self):
        head = "\n".join(self.locked.splitlines()[:3])
        self.assertIn("pip compile requirements-dev.in --generate-hashes --python-version 3.12", head)


class DependabotTest(unittest.TestCase):
    """O .github/dependabot.yml olha as pastas onde as dependências estão de verdade."""

    MANIFESTS = {"github-actions": ".github/workflows", "uv": "requirements.in", "npm": "package-lock.json"}

    def test_every_kind_of_dependency_is_watched_where_it_lives(self):
        text = (REPO / ".github" / "dependabot.yml").read_text(encoding="utf-8")
        watched = dict(re.findall(r"package-ecosystem: (\S+).*\n\s+directory: (\S+)\n", text))
        self.assertEqual(set(self.MANIFESTS), set(watched))
        for kind, folder in watched.items():
            self.assertTrue((REPO / folder.strip("/") / self.MANIFESTS[kind]).exists(), f"{kind}: {folder}")


class IgnoredDataTest(unittest.TestCase):
    def test_generated_data_stays_out_of_git(self):
        self.assertIn("gerador/data/", (REPO / ".gitignore").read_text(encoding="utf-8").splitlines())

    def test_nothing_under_data_is_tracked(self):
        files = tracked_files()
        if files is None:
            self.skipTest("sem git: não dá para listar os arquivos rastreados")
        self.assertEqual([], [str(f.relative_to(REPO)) for f in files if "gerador/data/" in f.as_posix()])


class AnonymityTest(unittest.TestCase):
    """O repositório é independente e anônimo: nenhum arquivo rastreado traz caminho local, e-mail pessoal nem o nome
    de um aplicativo que use os pacotes."""

    @classmethod
    def setUpClass(cls):
        cls.files = tracked_files()

    def texts(self):
        if self.files is None:
            self.skipTest("sem git: não dá para listar os arquivos rastreados")
        for path in self.files:
            try:
                yield path, path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue  # binário (fixture de tiles) ou arquivo apagado e ainda no índice

    def test_no_local_paths_nor_personal_addresses(self):
        found = []
        for path, text in self.texts():
            for pattern in LOCAL_PATTERNS:
                match = pattern.search(text)
                if match:
                    found.append(f"{path.relative_to(REPO)}: {match.group(0)!r}")
        self.assertEqual([], found)

    def test_no_forbidden_names(self):
        found = []
        for path, text in self.texts():
            if any(digest(word) in FORBIDDEN_WORD_HASHES for word in words_and_pairs(text)):
                found.append(str(path.relative_to(REPO)))
        self.assertEqual([], found)

    def test_the_word_check_sees_a_name_written_in_two_words(self):
        # Prova de que a verificação pega o que promete, com uma palavra qualquer no lugar do nome proibido.
        self.assertIn("nomecomposto", list(words_and_pairs("um Nome Composto aqui")))
        self.assertIn("nomecomposto", list(words_and_pairs("o nome-composto")))


if __name__ == "__main__":
    unittest.main()
