"""Local subprocess code checks.

This module is not a security boundary. It must not execute untrusted code on a
developer machine or production host without OS/container isolation.
"""

from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class SandboxResult:
    passed: bool
    test_output: str = ""
    lint_output: str = ""
    typecheck_output: str = ""
    errors: list[str] = field(default_factory=list)
    exit_code: int = -1


class CodeSandbox:
    """Runs Python code in a local subprocess for trusted development inputs."""

    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def verify(self, code: str, test_code: str | None = None, run_lint: bool = True, run_typecheck: bool = True) -> SandboxResult:
        errors: list[str] = []

        lint_result = self._run_linter(code) if run_lint else "Lint: skipped"
        typecheck_result = self._run_typechecker(code) if run_typecheck else "Typecheck: skipped"

        test_output = ""
        exit_code = -1
        if test_code:
            test_output, exit_code = self._run_tests(code, test_code)

        passed = (
            exit_code == 0
            and not lint_result.startswith("ERROR")
            and not typecheck_result.startswith("ERROR")
        )

        if exit_code != 0:
            errors.append(test_output)
        if lint_result.startswith("ERROR"):
            errors.append(lint_result)
        if typecheck_result.startswith("ERROR"):
            errors.append(typecheck_result)

        return SandboxResult(
            passed=passed,
            test_output=test_output,
            lint_output=lint_result,
            typecheck_output=typecheck_result,
            errors=errors,
            exit_code=exit_code,
        )

    def _run_tests(self, code: str, test_code: str) -> tuple[str, int]:
        combined = code + "\n\n" + test_code
        try:
            result = subprocess.run(
                [sys.executable, "-c", combined],
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            output = result.stdout + result.stderr
            if result.returncode != 0:
                return f"Test failed:\n{output[:500]}", result.returncode
            return "All tests passed", 0
        except subprocess.TimeoutExpired:
            return "TIMEOUT: code execution exceeded time limit", -1
        except Exception as e:
            return f"ERROR: {e}", -1

    def _run_linter(self, code: str) -> str:
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False
            ) as tf:
                tf.write(code)
                tmp_path = tf.name

            result = subprocess.run(
                [sys.executable, "-m", "ruff", "check", tmp_path, "--select=E,F"],
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            Path(tmp_path).unlink(missing_ok=True)

            if result.returncode != 0:
                return f"ERROR: lint issues found:\n{result.stdout[:300]}"
            return "Lint: clean"
        except FileNotFoundError:
            return "Lint: ruff not installed (skipped)"
        except Exception as e:
            return f"Lint: error running linter: {e}"

    def _run_typechecker(self, code: str) -> str:
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".py", delete=False
            ) as tf:
                tf.write(code)
                tmp_path = tf.name

            result = subprocess.run(
                [sys.executable, "-m", "mypy", tmp_path, "--ignore-missing-imports"],
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            Path(tmp_path).unlink(missing_ok=True)

            if result.returncode != 0:
                return f"ERROR: type issues found:\n{result.stdout[:300]}"
            return "Typecheck: clean"
        except FileNotFoundError:
            return "Typecheck: mypy not installed (skipped)"
        except Exception as e:
            return f"Typecheck: error: {e}"


def verify_code(
    code: str,
    test_code: str | None = None,
    run_lint: bool = True,
    run_typecheck: bool = True,
) -> SandboxResult:
    """Convenience function: run code through sandbox."""
    sandbox = CodeSandbox(timeout=30)
    return sandbox.verify(code, test_code, run_lint=run_lint, run_typecheck=run_typecheck)


def extract_function_from_output(output: str, function_name: str) -> str | None:
    """Extract a function from AI-generated code output."""
    try:
        tree = ast.parse(output)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == function_name:
                return ast.unparse(node)
    except SyntaxError:
        pass
    return None
