"""Smoke-test the installed CLI, away from the source tree, with a real example."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "16_pet_tests.farrin"


def check(cli):
    with tempfile.TemporaryDirectory(prefix="fairbear release ") as folder:
        def run(*args, code=0):
            result = subprocess.run([cli, *args], cwd=folder, capture_output=True, text=True,
                                    encoding="utf-8", timeout=120)
            output = result.stdout + result.stderr
            assert result.returncode == code, (args, result.returncode, output)
            assert "Traceback" not in output, output
            return output

        path = Path(folder) / "pet story.farrin"
        original = EXAMPLE.read_text(encoding="utf-8")
        path.write_text(original.replace("let milo = ", "let milo="), encoding="utf-8")
        before = path.read_bytes()
        run("fmt", "--check", path.name, code=1)
        assert path.read_bytes() == before
        run("fmt", path.name)
        run("fmt", "--check", path.name)
        formatted = path.read_text(encoding="utf-8")
        assert "let milo = " in formatted
        for backend in ("--interpret", "--native"):
            path.write_text(formatted, encoding="utf-8")
            assert run("run", backend, path.name) == "Milo is now 3\n"
            output = run("test", backend, path.name)
            assert "A birthday adds one year" in output and "A new kitten starts at zero" in output, output
            path.write_text(formatted.replace("age is 4", "age is 9"), encoding="utf-8")
            failure = run("test", backend, path.name, code=1)
            assert "9" in failure and "4" in failure and "A birthday adds one year" in failure, failure
        path.write_text("constant MAX = 3\nlet lives = MAX\nprint lives\n", encoding="utf-8")
        assert "FBW03" in run("check", "--warn", path.name)
        for backend in ("--interpret", "--native"):
            assert run("run", backend, path.name) == "3\n"
        path.write_text("constant MAX = 3\nset MAX to 4\n", encoding="utf-8")
        assert "FB214" in run("check", "--json", path.name, code=1)
        print("Installed CLI: formatting, both backends, tests, constants and warnings verified.")


if __name__ == "__main__":
    check(str(Path(sys.argv[1] if len(sys.argv) > 1 else shutil.which("fairbear")).resolve()))
