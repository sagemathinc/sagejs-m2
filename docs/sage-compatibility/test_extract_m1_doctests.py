"""Focused regressions for the M1 native doctest extractor."""

import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


EXTRACTOR_PATH = Path(__file__).with_name("extract-m1-doctests.py")
SPEC = importlib.util.spec_from_file_location("extract_m1_doctests", EXTRACTOR_PATH)
assert SPEC is not None and SPEC.loader is not None
EXTRACTOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXTRACTOR)


class NativeParserFixtureTest(unittest.TestCase):
    def test_final_linked_rest_doctests_ellipsis_and_python_prompt(self):
        source = """First::

    sage: [1, 2]
    [1, 2]

.. link

Second::

    sage: [3, 4]
    [3, 4]

.. linkall

Third::

    sage: 1
    ...value
    sage: raise ValueError
    Traceback (most recent call last):
    ...
    ValueError: first
    ...more
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "src/doc/test.rst"
            path.parent.mkdir(parents=True)
            path.write_text(source, encoding="utf-8")
            examples, directives, _coverage = EXTRACTOR.extract_file(
                root, "src/doc/test.rst"
            )
            python_path = root / "src/doc/python.rst"
            python_path.write_text(
                "Python::\n\n    >>> 2 + 2\n    4\n", encoding="utf-8"
            )
            python_examples, python_directives, python_coverage = (
                EXTRACTOR.extract_file(root, "src/doc/python.rst")
            )

        self.assertEqual([], directives)
        self.assertEqual([3, 10, 17, 19], [example["line"] for example in examples])
        self.assertEqual(
            len(examples),
            len({(example["language"], example["line"]) for example in examples}),
        )
        self.assertEqual(
            ["sage", "sage", "sage", "sage"],
            [example["language"] for example in examples],
        )
        self.assertEqual("...value\n", examples[2]["want"])
        self.assertTrue(examples[2]["ellipsisRestoration"]["want"])
        self.assertEqual(
            "ValueError: first\n...more\n", examples[3]["exceptionMessage"]
        )
        self.assertTrue(examples[3]["ellipsisRestoration"]["exception"])
        self.assertNotIn("<TEMP_ELLIPSIS_TAG>", examples[2]["want"])
        self.assertEqual([], python_directives)
        self.assertEqual("python", python_examples[0]["language"])
        self.assertEqual("python", python_examples[0]["promptKind"])
        self.assertEqual([3], python_coverage["nativePythonExamplePromptLines"])
        self.assertEqual([], python_coverage["pythonNotRecognizedByNativeParserLines"])


class ExactGitFrameTest(unittest.TestCase):
    def test_missing_worktree_blob_is_materialized_and_symlink_is_not_a_source(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory) / "repository"
            repository.mkdir()
            subprocess.run(["git", "init", "-q", str(repository)], check=True)
            (repository / "src").mkdir()
            (repository / "src/a.py").write_text(
                "'''sage: 1\n1\n'''\n", encoding="utf-8"
            )
            (repository / "src/b.rst").write_text(
                "::\n\n    sage: 2\n    2\n", encoding="utf-8"
            )
            os.symlink("a.py", repository / "src/link.py")
            subprocess.run(["git", "-C", str(repository), "add", "src"], check=True)
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(repository),
                    "-c",
                    "user.name=M1 Test",
                    "-c",
                    "user.email=m1@example.invalid",
                    "commit",
                    "-qm",
                    "fixture",
                ],
                check=True,
            )
            (repository / "src/b.rst").unlink()

            paths = EXTRACTOR.tracked_eligible_files(repository)
            self.assertEqual(["src/a.py", "src/b.rst"], paths)
            frame = Path(directory) / "frame"
            EXTRACTOR.materialize_git_frame(repository, frame, paths)
            self.assertEqual(
                "::\n\n    sage: 2\n    2\n",
                (frame / "src/b.rst").read_text(encoding="utf-8"),
            )
            self.assertFalse((frame / "src/link.py").exists())


if __name__ == "__main__":
    unittest.main()
