#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib


@dataclass
class CommandResult:
    stdout: str
    stderr: str
    returncode: int
    missing: bool = False


class RepositoryAnalyzer:
    def __init__(self, repo_path: Path) -> None:
        self.repo_path = repo_path.resolve()
        self.errors: list[str] = []

    def analyze(self) -> dict[str, Any]:
        if not self.repo_path.exists():
            raise FileNotFoundError(f"Repository path does not exist: {self.repo_path}")
        if not self.repo_path.is_dir():
            raise NotADirectoryError(f"Repository path is not a directory: {self.repo_path}")

        if self._is_empty_directory():
            self.errors.append("Repository directory is empty.")

        project_name, project_name_detail = self.detect_project_name()
        languages, languages_detail = self.detect_languages()
        framework, framework_detail = self.detect_framework()
        dependencies, dependencies_detail = self.detect_dependencies()
        test_framework, test_framework_detail = self.detect_test_framework()
        tree = self.generate_tree()

        report: dict[str, Any] = {
            "project_name": project_name,
            "stack": self.build_stack(languages, framework),
            "languages": languages,
            "framework": framework,
            "dependencies": dependencies,
            "test_framework": test_framework,
            "tree": tree,
            "details": {
                "project_name": project_name_detail,
                "languages": languages_detail,
                "framework": framework_detail,
                "dependencies": dependencies_detail,
                "test_framework": test_framework_detail,
            },
        }

        if self.errors:
            report["errors"] = self.errors

        return report

    def detect_project_name(self) -> tuple[str, str]:
        package_json = self.repo_path / "package.json"
        if package_json.exists():
            data = self._read_json(package_json)
            name = data.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip(), "Detected from package.json name field."

        pyproject_toml = self.repo_path / "pyproject.toml"
        if pyproject_toml.exists():
            data = self._read_toml(pyproject_toml)
            project_name = data.get("project", {}).get("name")
            if isinstance(project_name, str) and project_name.strip():
                return project_name.strip(), "Detected from pyproject.toml project.name."

            poetry_name = data.get("tool", {}).get("poetry", {}).get("name")
            if isinstance(poetry_name, str) and poetry_name.strip():
                return poetry_name.strip(), "Detected from pyproject.toml tool.poetry.name."

        return self.repo_path.name, "Fell back to the repository folder name."

    def detect_languages(self) -> tuple[list[str], str]:
        result = self._run_command(["enry", str(self.repo_path)], "Enry language detection")
        if result.missing:
            return [], "Languages could not be detected because Enry is not installed."
        if result.returncode != 0:
            self.errors.append(f"Enry failed: {result.stderr or result.stdout or 'unknown error'}")
            return [], "Languages could not be detected because Enry returned an error."

        languages = self._parse_enry_output(result.stdout)
        if not languages:
            self.errors.append("Enry returned output, but no languages could be parsed.")
            return [], "Enry ran, but no languages could be parsed from its output."
        return languages, f"Detected by Enry: {', '.join(languages)}."

    def detect_framework(self) -> tuple[str, str]:
        package_json = self.repo_path / "package.json"
        if package_json.exists():
            data = self._read_json(package_json)
            deps = self._collect_package_dependencies(data)

            if "@nestjs/core" in deps or "@nestjs/common" in deps:
                return "NestJS", "Detected from package.json dependencies."
            if "next" in deps:
                return "Next.js", "Detected from package.json dependencies."
            if "react" in deps:
                return "React", "Detected from package.json dependencies."
            if "express" in deps:
                return "Express", "Detected from package.json dependencies."

        pyproject_toml = self.repo_path / "pyproject.toml"
        if pyproject_toml.exists():
            data = self._read_toml(pyproject_toml)
            python_deps = self._collect_python_dependencies(data)
            framework = self._match_python_framework(python_deps)
            if framework:
                return framework, "Detected from pyproject.toml dependencies."

        requirements_txt = self.repo_path / "requirements.txt"
        if requirements_txt.exists():
            framework = self._match_python_framework(
                self._parse_requirements_file(requirements_txt)
            )
            if framework:
                return framework, "Detected from requirements.txt."

        pom_xml = self.repo_path / "pom.xml"
        if pom_xml.exists():
            content = pom_xml.read_text(encoding="utf-8", errors="ignore").lower()
            if "spring-boot" in content or "org.springframework" in content:
                return "Spring", "Detected from pom.xml."

        build_gradle = self.repo_path / "build.gradle"
        if build_gradle.exists():
            content = build_gradle.read_text(encoding="utf-8", errors="ignore").lower()
            if "spring-boot" in content or "org.springframework" in content:
                return "Spring", "Detected from build.gradle."

        return "Unknown", "No supported framework was detected from package or build files."

    def detect_dependencies(self) -> tuple[list[dict[str, str]], str]:
        result = self._run_command(
            ["syft", ".", "-o", "json"],
            "Syft dependency scan",
            cwd=self.repo_path,
        )
        if result.missing:
            return [], "Dependencies could not be extracted because Syft is not installed."
        if result.returncode != 0:
            self.errors.append(f"Syft failed: {result.stderr or result.stdout or 'unknown error'}")
            return [], "Dependencies could not be extracted because Syft returned an error."

        try:
            data = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            self.errors.append(f"Syft output was not valid JSON: {exc}")
            return [], "Dependencies could not be extracted because Syft output was invalid JSON."

        dependencies: list[dict[str, str]] = []
        for artifact in data.get("artifacts", []):
            name = str(artifact.get("name") or "").strip()
            version = str(artifact.get("version") or "").strip()
            dep_type = str(artifact.get("type") or artifact.get("foundBy") or "").strip()
            if not name:
                continue
            dependencies.append(
                {
                    "name": name,
                    "version": version or "unknown",
                    "type": dep_type or "unknown",
                }
            )

        dependencies.sort(key=lambda item: item["name"].lower())
        if not dependencies:
            return [], "Syft ran successfully, but no dependencies were found."
        return dependencies, f"Detected {len(dependencies)} dependencies using Syft."

    def detect_test_framework(self) -> tuple[str, str]:
        if (self.repo_path / "jest.config.js").exists():
            return "Jest", "Detected from jest.config.js."
        if (self.repo_path / "pytest.ini").exists():
            return "Pytest", "Detected from pytest.ini."
        if (self.repo_path / "karma.conf.js").exists():
            return "Karma", "Detected from karma.conf.js."

        package_json = self.repo_path / "package.json"
        if package_json.exists():
            data = self._read_json(package_json)
            deps = self._collect_package_dependencies(data)
            if "mocha" in deps:
                return "Mocha", "Detected from package.json dependencies."
            if "jest" in deps:
                return "Jest", "Detected from package.json dependencies."

        pyproject_toml = self.repo_path / "pyproject.toml"
        if pyproject_toml.exists():
            data = self._read_toml(pyproject_toml)
            python_deps = self._collect_python_dependencies(data)
            if "pytest" in python_deps:
                return "Pytest", "Detected from pyproject.toml dependencies."

        requirements_txt = self.repo_path / "requirements.txt"
        if requirements_txt.exists():
            python_deps = self._parse_requirements_file(requirements_txt)
            if "pytest" in python_deps:
                return "Pytest", "Detected from requirements.txt."

        return "Unknown", "No supported test framework was detected."

    def generate_tree(self) -> list[dict[str, Any]]:
        result = self._run_command(
            ["cmd", "/c", "tree", "/f", "/a"],
            "Generate project tree",
            cwd=self.repo_path,
        )
        if result.missing:
            return []
        if result.returncode != 0:
            self.errors.append(f"tree command failed: {result.stderr or result.stdout or 'unknown error'}")
            return []

        try:
            return self._parse_tree_output(result.stdout)
        except Exception as exc:
            self.errors.append(f"Failed to parse tree output: {exc}")
            return []

    def build_stack(self, languages: list[str], framework: str) -> str:
        if framework != "Unknown" and languages:
            return f"{framework} ({', '.join(languages)})"
        if framework != "Unknown":
            return framework
        if languages:
            return ", ".join(languages)
        return "Unknown"

    def _run_command(
        self,
        command: list[str],
        label: str,
        cwd: Path | None = None,
    ) -> CommandResult:
        try:
            completed = subprocess.run(
                command,
                cwd=str(cwd or self.repo_path),
                capture_output=True,
                text=True,
                check=False,
            )
            return CommandResult(
                stdout=completed.stdout,
                stderr=completed.stderr,
                returncode=completed.returncode,
            )
        except FileNotFoundError:
            self.errors.append(f"{label} is unavailable because the command is not installed.")
            return CommandResult(stdout="", stderr="", returncode=127, missing=True)
        except Exception as exc:
            self.errors.append(f"{label} failed unexpectedly: {exc}")
            return CommandResult(stdout="", stderr=str(exc), returncode=1)

    def _parse_enry_output(self, output: str) -> list[str]:
        output = output.strip()
        if not output:
            return []

        try:
            parsed = json.loads(output)
            return self._extract_languages_from_json(parsed)
        except json.JSONDecodeError:
            pass

        languages: list[str] = []
        for raw_line in output.splitlines():
            line = raw_line.strip()
            if not line:
                continue

            percentage_match = re.match(
                r"^\d+(?:\.\d+)?%\s+(?P<language>[A-Za-z0-9#+./ -]+)$",
                line,
            )
            if percentage_match:
                languages.append(percentage_match.group("language").strip())
                continue

            if ":" in line:
                candidate = line.split(":", 1)[0].strip()
            else:
                candidate = re.split(r"\s{2,}|\t", line, maxsplit=1)[0].strip()

            if candidate and self._looks_like_language(candidate):
                languages.append(candidate)

        return sorted(dict.fromkeys(languages))

    def _extract_languages_from_json(self, data: Any) -> list[str]:
        languages: set[str] = set()
        if isinstance(data, dict):
            for key, value in data.items():
                if self._looks_like_language(str(key)):
                    languages.add(str(key))
                if isinstance(value, (dict, list)):
                    languages.update(self._extract_languages_from_json(value))
        elif isinstance(data, list):
            for item in data:
                languages.update(self._extract_languages_from_json(item))
        elif isinstance(data, str) and self._looks_like_language(data):
            languages.add(data)
        return sorted(languages)

    def _looks_like_language(self, value: str) -> bool:
        if not value:
            return False
        disallowed_prefixes = ("folder path", "volume serial", "count", "files", "lines")
        return value.lower() not in disallowed_prefixes and bool(
            re.fullmatch(r"[A-Za-z0-9#+./ -]+", value)
        )

    def _parse_tree_output(self, output: str) -> list[dict[str, Any]]:
        tree: list[dict[str, Any]] = []
        stack: list[tuple[int, dict[str, Any]]] = []
        seen_root = False

        for raw_line in output.splitlines():
            line = self._normalize_tree_line(raw_line)
            if not line:
                continue
            if line.startswith("Folder PATH listing") or line.startswith("Volume serial"):
                continue
            if re.fullmatch(r"[A-Za-z]:\.", line):
                seen_root = True
                continue
            if not seen_root:
                continue

            entry = self._parse_tree_line(line)
            if not entry:
                continue

            depth, node = entry
            while stack and stack[-1][0] >= depth:
                stack.pop()

            if stack:
                stack[-1][1].setdefault("children", []).append(node)
            else:
                tree.append(node)

            if node["type"] == "directory":
                stack.append((depth, node))

        return tree

    def _normalize_tree_line(self, line: str) -> str:
        return (
            line.rstrip()
            .replace("¦", "|")
            .replace("│", "|")
            .replace("├", "+")
            .replace("└", "\\")
            .replace("─", "-")
        )

    def _parse_tree_line(self, line: str) -> tuple[int, dict[str, Any]] | None:
        dir_match = re.match(
            r"^(?P<prefix>(?:\|   |    )*)(?:\+---|\\---)(?P<name>.+)$",
            line,
        )
        if dir_match:
            prefix = dir_match.group("prefix")
            name = dir_match.group("name").strip()
            if not name:
                return None
            depth = len(prefix) // 4 + 1
            return depth, {"name": name, "type": "directory", "children": []}

        file_match = re.match(r"^(?P<prefix>(?:\|   |    )*)(?P<name>[^|+\\].+)$", line)
        if file_match:
            prefix = file_match.group("prefix")
            name = file_match.group("name").strip()
            if not name or re.fullmatch(r"[| ]+", name):
                return None
            depth = len(prefix) // 4 + 1
            return depth, {"name": name, "type": "file"}

        return None

    def _collect_package_dependencies(self, data: dict[str, Any]) -> set[str]:
        dependency_keys = [
            "dependencies",
            "devDependencies",
            "peerDependencies",
            "optionalDependencies",
        ]
        names: set[str] = set()
        for key in dependency_keys:
            values = data.get(key, {})
            if isinstance(values, dict):
                names.update(dep.lower() for dep in values.keys())
        return names

    def _collect_python_dependencies(self, data: dict[str, Any]) -> set[str]:
        names: set[str] = set()

        project_dependencies = data.get("project", {}).get("dependencies", [])
        if isinstance(project_dependencies, list):
            for dependency in project_dependencies:
                package_name = self._extract_dependency_name(str(dependency))
                if package_name:
                    names.add(package_name)

        poetry_dependencies = data.get("tool", {}).get("poetry", {}).get("dependencies", {})
        if isinstance(poetry_dependencies, dict):
            names.update(dep.lower() for dep in poetry_dependencies.keys())

        return names

    def _parse_requirements_file(self, path: Path) -> set[str]:
        names: set[str] = set()
        for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            package_name = self._extract_dependency_name(line)
            if package_name:
                names.add(package_name)
        return names

    def _extract_dependency_name(self, raw_value: str) -> str:
        token = re.split(r"[<>=!~\[\]; ]", raw_value.strip(), maxsplit=1)[0]
        return token.lower()

    def _match_python_framework(self, dependencies: set[str]) -> str:
        if "django" in dependencies:
            return "Django"
        if "flask" in dependencies:
            return "Flask"
        if "fastapi" in dependencies:
            return "FastAPI"
        return ""

    def _read_json(self, path: Path) -> dict[str, Any]:
        try:
            with path.open("r", encoding="utf-8") as file:
                return json.load(file)
        except Exception as exc:
            self.errors.append(f"Failed to read JSON file {path.name}: {exc}")
            return {}

    def _read_toml(self, path: Path) -> dict[str, Any]:
        try:
            with path.open("rb") as file:
                return tomllib.load(file)
        except Exception as exc:
            self.errors.append(f"Failed to read TOML file {path.name}: {exc}")
            return {}

    def _is_empty_directory(self) -> bool:
        try:
            next(self.repo_path.iterdir())
            return False
        except StopIteration:
            return True


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Analyze a local repository and emit a structured JSON report."
    )
    parser.add_argument("repo_path", help="Path to the repository to analyze.")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    analyzer = RepositoryAnalyzer(Path(args.repo_path))

    try:
        report = analyzer.analyze()
    except (FileNotFoundError, NotADirectoryError) as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        return 1

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
