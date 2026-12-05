"""Exercise the comment guard with syntax examples and a disposable Git index."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from check_source_comments import comments


GUARD = Path(__file__).with_name("check_source_comments.py")


class SourceCommentsTest(unittest.TestCase):
    def test_tracked_sources_only(self):
        with tempfile.TemporaryDirectory() as workdir:
            repo = Path(workdir)
            subprocess.run(["git", "init", "-q", repo], check=True)
            tracked = repo / "tracked.py"
            tracked.write_text('"""Contract # text."""\nx = "# value"\n# explanation\n')
            (repo / "untracked.py").write_text("# explanation\n")
            hook = repo / "tracked-hook"
            hook.write_text("#!/usr/bin/env bash\n# explanation\n")
            hook.chmod(0o755)
            subprocess.run(["git", "-C", repo, "add", "tracked.py", "tracked-hook"], check=True)
            result = subprocess.run([sys.executable, GUARD, "--repo", repo], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("tracked.py:3", result.stdout)
            self.assertNotIn("untracked.py", result.stdout)
            self.assertIn("tracked-hook:2", result.stdout)
            hook.write_text("#!/usr/bin/env bash\n")
            tracked.write_text('"""Contract # text."""\nx = "# value"\n')
            result = subprocess.run([sys.executable, GUARD, "--repo", repo], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)


    def test_syntax_and_allowed_directives(self):
        examples = {
            "source.py": (b'#!/usr/bin/env python3\nx = "# value"  # noqa: F401\ny = 1  # clue\n', 1),
            "script.sh": (b'#!/usr/bin/env bash\ncat <<DATA\n# payload\nDATA\necho "# text" # clue\n', 1),
            "Dockerfile": (b'# syntax=docker/dockerfile:1\nFROM alpine\nCOPY <<EOF /a\n# payload\nEOF\nRUN echo ok # clue\n', 1),
            "Dockerfile.embedded": (b'FROM alpine\nRUN <<EOF\n# clue\necho ok\nEOF\n', 1),
            "config.yml": (b'text: |\n  # payload\n  value\nitems: [] # clue\n', 1),
            ".github/workflows/test.yml": (b'jobs:\n  checks:\n    steps:\n      - run: |\n          echo "# text"\n          # clue\n', 1),
            "pyproject.toml": (b'title = "# payload" # clue\n', 1),
            "settings.ini": (b'[settings]\nkey = # payload\n; clue\n', 1),
            "script.py.mako": (b'value = "# payload"\n## clue\n', 1),
            ".env.example": (b'TEXT="# payload" # clue\n', 1),
            ".gitignore": (b'\\#payload\n# clue\n', 1),
            "requirements/test.txt": (b'lib @ https://example.invalid/a#sha256=abc # clue\n', 1),
            "directive.py": (b'x = 1 # noqa: F401 - clue\n', 1),
        }
        for path, (data, expected) in examples.items():
            with self.subTest(path=path):
                found = [comment for comment in comments(Path(path), data)
                         if data[comment.start:comment.end].rstrip() != comment.keep]
                self.assertEqual(len(found), expected)
                self.assertIn(b"clue", data[found[0].start:found[0].end])

    def test_nested_executable_sources(self):
        samples = {
            ".github/workflows/test.yml": (b"jobs: {case: {steps: [{ 'run': 'echo ok # explanation' }]}}\n", 1),
            "folded/.github/workflows/test.yml": (b"defaults: {run: {shell: bash}}\njobs:\n  case:\n    steps:\n      - run: >\n          echo ok # explanation\n", 1),
            "nested.py.mako": (b'<%def name="greet()">\n## explanation\n</%def>\n<%\nmarker = "%>"\n# nested Python\n%>\n# generated Python\n', 3),
            "Dockerfile.python": (b'FROM python\nRUN <<EOF python3\n# explanation\nprint("# payload")\nEOF\n', 1),
            "invalid-cookie.py": (b'x = 1  # coding: utf-8\n', 1),
            "uppercase-cookie.py": (b'# CODING: utf-8\n', 1),
            "controls.py.mako": (b'% if ready: # explanation\n"# payload"\n% endif\n', 1),
            "preamble.py.mako": (b'"""contract"""\n<%\n# coding: utf-8\n%>\n', 1),
            "expr/.github/workflows/test.yml": (b"jobs:\n  case:\n    steps:\n      - run: |\n          echo ${{ '}} # data' }}\n", 0),
            "Dockerfile.invalid": (b'# escape=garbage\nFROM alpine\n', 1),
        }
        for path, (data, expected) in samples.items():
            with self.subTest(path=path):
                path = Path(path.removeprefix("folded/").removeprefix("expr/"))
                self.assertEqual(sum(not item.keep for item in comments(path, data)), expected)

    def test_release_review_language_edges(self):
        samples = {
            "system-python": b'#!/usr/bin/python3\n# explanation\n',
            ".github/actions/example/action.yml": b"runs: {using: composite, steps: [{shell: bash, run: 'echo ok # explanation'}]}\n",
            "Dockerfile.cmd": b'FROM alpine\nCMD echo ok # explanation\n',
            "Dockerfile.entrypoint": b'FROM alpine\nENTRYPOINT echo ok # explanation\n',
            "noqa.py": b'x = 1  # noqa: EXPLANATION123\n',
        }
        for path, data in samples.items():
            with self.subTest(path=path):
                self.assertEqual(sum(not item.keep for item in comments(Path(path),data)),1)

    def test_actions_keys_and_metadata_locations(self):
        samples = {
            ".github/workflows/test.yml": b"Jobs: {task: {Steps: [{Run: 'echo ok # explanation'}]}}\n",
            "action.yaml": b"runs: {using: composite, steps: [{shell: bash, run: 'echo ok # explanation'}]}\n",
            "tools/local-action/action.yml": b"runs: {using: composite, steps: [{shell: bash, run: 'echo ok # explanation'}]}\n",
        }
        for path, data in samples.items():
            with self.subTest(path=path):
                self.assertEqual(sum(not item.keep for item in comments(Path(path), data)), 1)

    def test_malformed_source_is_rejected(self):
        with self.assertRaises(ValueError):
            list(comments(Path("script.sh"), b'if true; then\n'))


if __name__ == "__main__":
    unittest.main()
