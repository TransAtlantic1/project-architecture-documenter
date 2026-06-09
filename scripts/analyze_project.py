#!/usr/bin/env python3
"""Generate structured architecture evidence for Python and Bash repositories."""

from __future__ import annotations

import argparse
import ast
import configparser
import json
import os
import re
import shlex
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11 fallback path.
    tomllib = None  # type: ignore[assignment]


EXCLUDED_DIRS = {
    ".cache",
    ".eggs",
    ".git",
    ".hg",
    ".mypy_cache",
    ".nox",
    ".pytest_cache",
    ".ruff_cache",
    ".svn",
    ".tox",
    ".venv",
    "__pycache__",
    "bower_components",
    "build",
    "dist",
    "env",
    "htmlcov",
    "node_modules",
    "site-packages",
    "target",
    "third_party",
    "vendor",
    "vendors",
    "venv",
}

GENERATED_DIRS = {
    ".coverage",
    ".next",
    ".parcel-cache",
    ".serverless",
    ".turbo",
    "coverage",
    "generated",
    "out",
}

GENERATED_FILE_NAMES = {
    ".DS_Store",
    "Thumbs.db",
}

BINARY_EXTENSIONS = {
    ".7z",
    ".a",
    ".bin",
    ".bmp",
    ".class",
    ".dll",
    ".dmg",
    ".dylib",
    ".exe",
    ".gif",
    ".gz",
    ".ico",
    ".jar",
    ".jpeg",
    ".jpg",
    ".mov",
    ".mp3",
    ".mp4",
    ".o",
    ".pdf",
    ".png",
    ".pyc",
    ".pyo",
    ".so",
    ".tar",
    ".tgz",
    ".webp",
    ".whl",
    ".zip",
}

CONFIG_NAMES = {
    ".env",
    ".env.example",
    ".env.sample",
    ".pre-commit-config.yaml",
    "Dockerfile",
    "Makefile",
    "Pipfile",
    "docker-compose.yaml",
    "docker-compose.yml",
    "mypy.ini",
    "noxfile.py",
    "poetry.lock",
    "pyproject.toml",
    "pytest.ini",
    "requirements.txt",
    "setup.cfg",
    "setup.py",
    "tox.ini",
}

CONFIG_SUFFIXES = {
    ".cfg",
    ".ini",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
}

SHELL_BUILTINS = {
    ".",
    "[",
    "[[",
    "alias",
    "bg",
    "break",
    "case",
    "cd",
    "command",
    "continue",
    "declare",
    "do",
    "done",
    "echo",
    "elif",
    "else",
    "esac",
    "eval",
    "exec",
    "exit",
    "export",
    "false",
    "fi",
    "for",
    "function",
    "getopts",
    "hash",
    "if",
    "in",
    "local",
    "popd",
    "printf",
    "pushd",
    "pwd",
    "read",
    "readonly",
    "return",
    "select",
    "set",
    "shift",
    "source",
    "test",
    "then",
    "time",
    "trap",
    "true",
    "type",
    "ulimit",
    "umask",
    "unalias",
    "unset",
    "until",
    "wait",
    "while",
}

CLI_IMPORTS = {"argparse", "click", "fire", "typer"}
WEB_IMPORTS = {"fastapi", "flask"}
ROUTE_METHODS = {"delete", "get", "head", "options", "patch", "post", "put", "route", "websocket"}
WEB_DECORATOR_BASES = {"api", "app", "application", "blueprint", "bp", "router"}
MAX_TEXT_BYTES = 1_000_000


def posix_path(path: Path) -> str:
    return path.as_posix()


def rel_path(path: Path, root: Path) -> str:
    return posix_path(path.relative_to(root))


def normalize_dependency_name(requirement: str) -> str:
    stripped = requirement.strip()
    if not stripped:
        return ""
    stripped = stripped.split("#", 1)[0].split(";", 1)[0].strip()
    if " @ " in stripped:
        stripped = stripped.split(" @ ", 1)[0].strip()
    name = re.split(r"[<>=!~\[]", stripped, maxsplit=1)[0].strip()
    return name


def is_excluded_dir(path: Path) -> bool:
    name = path.name
    return name in EXCLUDED_DIRS or name in GENERATED_DIRS or name.endswith(".egg-info")


def looks_binary(path: Path) -> bool:
    return path.suffix.lower() in BINARY_EXTENSIONS


def is_config(path: Path) -> bool:
    name = path.name
    if name in CONFIG_NAMES:
        return True
    if name.startswith(".env."):
        return True
    if name.startswith("requirements") and path.suffix == ".txt":
        return True
    if ".github" in path.parts and path.suffix in CONFIG_SUFFIXES:
        return True
    return path.suffix in CONFIG_SUFFIXES


def count_lines(path: Path) -> int:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            return sum(1 for _ in handle)
    except OSError:
        return 0


def read_text(path: Path, warnings: list[dict], root: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        warnings.append({"path": rel_path(path, root), "kind": "read_failed", "message": str(exc)})
        return None


def should_skip_file(path: Path, root: Path, warnings: list[dict]) -> bool:
    relative = rel_path(path, root)
    try:
        size = path.stat().st_size
    except OSError as exc:
        warnings.append({"path": relative, "kind": "stat_failed", "message": str(exc)})
        return True

    if path.name in GENERATED_FILE_NAMES:
        return True
    if looks_binary(path):
        return True
    if size > MAX_TEXT_BYTES:
        warnings.append({"path": relative, "kind": "large_file_skipped", "bytes": size})
        return True
    return False


def iter_repository_files(root: Path, warnings: list[dict]) -> Iterable[Path]:
    for current, dir_names, file_names in os.walk(root):
        current_path = Path(current)
        dir_names[:] = sorted(name for name in dir_names if not is_excluded_dir(current_path / name))
        for name in sorted(file_names):
            path = current_path / name
            if should_skip_file(path, root, warnings):
                continue
            yield path


def language_for(path: Path, text: str) -> str:
    if path.suffix == ".py":
        return "python"
    if path.suffix in {".bash", ".sh"}:
        return "bash"

    first_line = text.splitlines()[0] if text.splitlines() else ""
    if first_line.startswith("#!") and re.search(r"(?:^|/|\s)(?:ba|z|k)?sh(?:\s|$)", first_line):
        return "bash"
    return "text"


def role_for(path: Path, language: str) -> str:
    if language == "python":
        if path.name == "__init__.py":
            return "python_package_marker"
        if path.name.startswith("test_") or "tests" in path.parts:
            return "python_test"
        if path.name in {"setup.py", "noxfile.py"}:
            return "python_configuration"
        return "python_source"
    if language == "bash":
        return "bash_script"
    if is_config(path):
        return "configuration"
    return "supporting_file"


def module_name_for_path(path: Path, root: Path) -> str:
    relative = path.with_suffix("").relative_to(root)
    parts = list(relative.parts)
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def parse_imports(tree: ast.AST, path: str) -> list[dict]:
    imports: list[dict] = []
    for child in ast.walk(tree):
        if isinstance(child, ast.Import):
            for alias in child.names:
                imports.append(
                    {
                        "path": path,
                        "module": alias.name,
                        "name": alias.asname or alias.name,
                        "lineno": child.lineno,
                        "kind": "import",
                    }
                )
        elif isinstance(child, ast.ImportFrom):
            module = "." * child.level + (child.module or "")
            for alias in child.names:
                imports.append(
                    {
                        "path": path,
                        "module": module,
                        "name": alias.name,
                        "lineno": child.lineno,
                        "kind": "from_import",
                        "level": child.level,
                    }
                )
    return imports


def top_level_defs(tree: ast.Module, path: str) -> tuple[list[dict], list[dict]]:
    functions: list[dict] = []
    classes: list[dict] = []
    for child in tree.body:
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(
                {
                    "path": path,
                    "name": child.name,
                    "lineno": child.lineno,
                    "async": isinstance(child, ast.AsyncFunctionDef),
                    "args": [arg.arg for arg in child.args.args],
                    "docstring": ast.get_docstring(child),
                }
            )
        elif isinstance(child, ast.ClassDef):
            methods = [
                item.name
                for item in child.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            classes.append(
                {
                    "path": path,
                    "name": child.name,
                    "lineno": child.lineno,
                    "methods": methods,
                    "docstring": ast.get_docstring(child),
                }
            )
    return functions, classes


def is_main_block(node: ast.AST) -> bool:
    if not isinstance(node, ast.If):
        return False
    test = node.test
    if not isinstance(test, ast.Compare):
        return False
    if not isinstance(test.left, ast.Name) or test.left.id != "__name__":
        return False
    if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return False
    if len(test.comparators) != 1:
        return False
    comparator = test.comparators[0]
    return isinstance(comparator, ast.Constant) and comparator.value == "__main__"


def call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        prefix = call_name(node.value)
        return f"{prefix}.{node.attr}" if prefix else node.attr
    if isinstance(node, ast.Call):
        return call_name(node.func)
    return ""


def likely_web_decorator_base(name: str) -> bool:
    base = name.split(".", 1)[0]
    return base in WEB_DECORATOR_BASES or base.endswith("_router") or base.endswith("_blueprint")


def decorator_route(decorator: ast.AST, has_web_framework_evidence: bool) -> str | None:
    if not has_web_framework_evidence:
        return None
    if not isinstance(decorator, ast.Call):
        return None
    name = call_name(decorator.func)
    method = name.rsplit(".", 1)[-1]
    if method not in ROUTE_METHODS:
        return None
    if not likely_web_decorator_base(name):
        return None
    if not decorator.args:
        return None
    first = decorator.args[0]
    if isinstance(first, ast.Constant) and isinstance(first.value, str):
        return first.value
    return None


def iter_call_names(tree: ast.AST) -> Iterable[tuple[str, int | None]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            yield call_name(node.func), getattr(node, "lineno", None)


def imported_top_level_modules(imports: list[dict]) -> set[str]:
    modules: set[str] = set()
    for item in imports:
        module = item["module"].lstrip(".").split(".", 1)[0]
        if module:
            modules.add(module)
    return modules


def add_entry_point(analysis: dict, entry_point: dict):
    analysis["python"]["entry_points"].append(entry_point)


def parse_python(path: Path, root: Path, text: str, analysis: dict):
    relative = rel_path(path, root)
    try:
        tree = ast.parse(text, filename=relative)
    except SyntaxError as exc:
        analysis["warnings"].append(
            {
                "path": relative,
                "kind": "python_parse_failed",
                "message": f"{exc.msg} at line {exc.lineno}",
            }
        )
        return

    imports = parse_imports(tree, relative)
    functions, classes = top_level_defs(tree, relative)
    imported_modules = imported_top_level_modules(imports)
    has_web_framework_evidence = bool(imported_modules & WEB_IMPORTS)
    call_names = list(iter_call_names(tree))

    analysis["python"]["modules"].append(
        {
            "path": relative,
            "module": module_name_for_path(path, root),
            "docstring": ast.get_docstring(tree),
            "line_count": len(text.splitlines()),
        }
    )
    analysis["python"]["imports"].extend(imports)
    analysis["python"]["functions"].extend(functions)
    analysis["python"]["classes"].extend(classes)

    for child in tree.body:
        if is_main_block(child):
            add_entry_point(analysis, {"path": relative, "kind": "main_block", "lineno": child.lineno})

    for cli in sorted(imported_modules & CLI_IMPORTS):
        add_entry_point(analysis, {"path": relative, "kind": cli, "lineno": None})

    for name, lineno in call_names:
        lower_name = name.lower()
        if lower_name.endswith("argparse.argumentparser"):
            add_entry_point(analysis, {"path": relative, "kind": "argparse", "lineno": lineno})
        elif lower_name in {"fire.fire", "fire"}:
            add_entry_point(analysis, {"path": relative, "kind": "fire", "lineno": lineno})
        elif lower_name.endswith("typer.typer"):
            add_entry_point(analysis, {"path": relative, "kind": "typer", "lineno": lineno})

    for child in ast.walk(tree):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in child.decorator_list:
                route = decorator_route(decorator, has_web_framework_evidence)
                if route is not None:
                    add_entry_point(
                        analysis,
                        {
                            "path": relative,
                            "kind": "web_route",
                            "function": child.name,
                            "route": route,
                            "lineno": child.lineno,
                        },
                    )


def shell_words(line: str) -> list[str] | None:
    try:
        return shlex.split(line, comments=True, posix=True)
    except ValueError:
        return None


def normalize_script_target(token: str) -> str:
    cleaned = token.strip().strip("'\"")
    if cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def is_env_assignment(token: str) -> bool:
    return bool(re.match(r"^[A-Za-z_][A-Za-z0-9_]*=.*", token))


def env_assignment_name(token: str) -> str:
    return token.split("=", 1)[0]


def parse_bash(path: Path, root: Path, text: str, analysis: dict):
    relative = rel_path(path, root)
    lines = text.splitlines()
    shebang = lines[0] if lines and lines[0].startswith("#!") else None
    analysis["bash"]["scripts"].append({"path": relative, "shebang": shebang, "line_count": len(lines)})

    for lineno, original in enumerate(lines, start=1):
        stripped = original.strip()
        if not stripped or stripped.startswith("#"):
            continue

        source_match = re.match(r"^(?:source|\.)\s+([^\s;]+)", stripped)
        if source_match:
            target = normalize_script_target(source_match.group(1))
            analysis["bash"]["calls"].append(
                {"path": relative, "target": target, "kind": "source", "lineno": lineno}
            )
            analysis["candidate_flows"].append(
                {"source": relative, "target": target, "kind": "bash_to_bash", "confidence": "direct"}
            )

        export_match = re.match(r"^export\s+([A-Za-z_][A-Za-z0-9_]*)", stripped)
        assignment_match = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)=", stripped)
        if export_match:
            analysis["bash"]["env_vars"].append(
                {"path": relative, "name": export_match.group(1), "kind": "export", "lineno": lineno}
            )
        elif assignment_match:
            analysis["bash"]["env_vars"].append(
                {"path": relative, "name": assignment_match.group(1), "kind": "assignment", "lineno": lineno}
            )

        for arg in sorted(set(re.findall(r"\$(?:\{)?([0-9]+)", stripped))):
            analysis["bash"]["positional_args"].append({"path": relative, "arg": arg, "lineno": lineno})

        words = shell_words(stripped)
        if words is None:
            analysis["warnings"].append(
                {"path": relative, "kind": "bash_partial_parse", "lineno": lineno, "line": stripped}
            )
            continue
        if not words:
            continue

        command_index = 0
        while command_index < len(words) and is_env_assignment(words[command_index]):
            analysis["bash"]["env_vars"].append(
                {
                    "path": relative,
                    "name": env_assignment_name(words[command_index]),
                    "kind": "assignment",
                    "lineno": lineno,
                }
            )
            command_index += 1

        if command_index >= len(words):
            continue

        command_words = words[command_index:]
        command = command_words[0]
        if command in {"source", "."} and len(command_words) > 1:
            continue

        if command not in SHELL_BUILTINS:
            analysis["bash"]["commands"].append({"path": relative, "command": command, "lineno": lineno})

        if command in {"python", "python2", "python3"} and len(command_words) > 1:
            for token in command_words[1:]:
                if token.startswith("-"):
                    continue
                if token.endswith(".py"):
                    target = normalize_script_target(token)
                    analysis["bash"]["calls"].append(
                        {"path": relative, "target": target, "kind": "python_script", "lineno": lineno}
                    )
                    analysis["candidate_flows"].append(
                        {"source": relative, "target": target, "kind": "bash_to_python", "confidence": "direct"}
                    )
                    break
        elif command in {"bash", "sh", "zsh"} and len(command_words) > 1:
            for token in command_words[1:]:
                if token.startswith("-"):
                    continue
                if token.endswith((".bash", ".sh")):
                    target = normalize_script_target(token)
                    analysis["bash"]["calls"].append(
                        {"path": relative, "target": target, "kind": "shell_script", "lineno": lineno}
                    )
                    analysis["candidate_flows"].append(
                        {"source": relative, "target": target, "kind": "bash_to_bash", "confidence": "direct"}
                    )
                    break
        elif command.startswith("./") or command.endswith((".bash", ".sh")):
            target = normalize_script_target(command)
            analysis["bash"]["calls"].append(
                {"path": relative, "target": target, "kind": "local_script", "lineno": lineno}
            )
            analysis["candidate_flows"].append(
                {"source": relative, "target": target, "kind": "bash_to_bash", "confidence": "direct"}
            )


def add_dependency(analysis: dict, source: str, path: str, name: str, lineno: int | None = None):
    normalized = normalize_dependency_name(name)
    if not normalized:
        return
    item = {"source": source, "path": path, "name": normalized}
    if lineno is not None:
        item["lineno"] = lineno
    analysis["external_dependencies"].append(item)


def add_project_script(analysis: dict, path: str, name: str, target: str, lineno: int | None = None):
    item = {"path": path, "kind": "project_script", "name": name, "target": target}
    if lineno is not None:
        item["lineno"] = lineno
    add_entry_point(analysis, item)


def parse_pyproject(path: Path, root: Path, text: str, analysis: dict):
    relative = rel_path(path, root)
    parsed = None
    if tomllib is not None:
        try:
            parsed = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            analysis["warnings"].append({"path": relative, "kind": "toml_parse_failed", "message": str(exc)})

    if parsed:
        project = parsed.get("project", {})
        for dependency in project.get("dependencies", []) or []:
            add_dependency(analysis, "pyproject", relative, dependency)
        for dependencies in (project.get("optional-dependencies", {}) or {}).values():
            for dependency in dependencies or []:
                add_dependency(analysis, "pyproject_optional", relative, dependency)
        for name, target in (project.get("scripts", {}) or {}).items():
            add_project_script(analysis, relative, str(name), str(target))

        build_system = parsed.get("build-system", {})
        for requirement in build_system.get("requires", []) or []:
            add_dependency(analysis, "pyproject_build", relative, requirement)

    if parsed is None:
        in_project_scripts = False
        in_project_dependencies = False
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.strip()
            if stripped.startswith("["):
                in_project_scripts = stripped == "[project.scripts]"
                in_project_dependencies = stripped == "[project.dependencies]"
                continue
            if in_project_scripts and "=" in stripped:
                name, target = stripped.split("=", 1)
                add_project_script(analysis, relative, name.strip(), target.strip().strip('"').strip("'"), lineno)
            elif in_project_dependencies and stripped.startswith(('"', "'")):
                add_dependency(analysis, "pyproject", relative, stripped.strip('",\''), lineno)


def parse_requirements(path: Path, root: Path, text: str, analysis: dict):
    relative = rel_path(path, root)
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("-"):
            continue
        add_dependency(analysis, "requirements", relative, stripped, lineno)


def parse_setup_cfg(path: Path, root: Path, text: str, analysis: dict):
    relative = rel_path(path, root)
    parser = configparser.ConfigParser()
    try:
        parser.read_string(text)
    except configparser.Error as exc:
        analysis["warnings"].append({"path": relative, "kind": "config_parse_failed", "message": str(exc)})
        return

    if parser.has_option("options", "install_requires"):
        for dependency in parser.get("options", "install_requires").splitlines():
            add_dependency(analysis, "setup_cfg", relative, dependency)

    if parser.has_section("options.entry_points"):
        for key, value in parser.items("options.entry_points"):
            if key != "console_scripts":
                continue
            for line in value.splitlines():
                stripped = line.strip()
                if "=" in stripped:
                    name, target = stripped.split("=", 1)
                    add_project_script(analysis, relative, name.strip(), target.strip())


def literal_strings(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        values: list[str] = []
        for item in node.elts:
            values.extend(literal_strings(item))
        return values
    return []


def parse_entry_points_value(node: ast.AST) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    if isinstance(node, ast.Dict):
        for key, value in zip(node.keys, node.values):
            key_values = literal_strings(key) if key is not None else []
            group = key_values[0] if key_values else ""
            if group != "console_scripts":
                continue
            for entry in literal_strings(value):
                if "=" in entry:
                    name, target = entry.split("=", 1)
                    results.append((name.strip(), target.strip()))
    elif isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        for entry in literal_strings(node):
            if "=" in entry:
                name, target = entry.split("=", 1)
                results.append((name.strip(), target.strip()))
    return results


def parse_setup_py(path: Path, root: Path, text: str, analysis: dict):
    relative = rel_path(path, root)
    try:
        tree = ast.parse(text, filename=relative)
    except SyntaxError:
        return

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or call_name(node.func).rsplit(".", 1)[-1] != "setup":
            continue
        for keyword in node.keywords:
            if keyword.arg == "install_requires":
                for dependency in literal_strings(keyword.value):
                    add_dependency(analysis, "setup_py", relative, dependency, getattr(keyword.value, "lineno", None))
            elif keyword.arg == "entry_points":
                for name, target in parse_entry_points_value(keyword.value):
                    add_project_script(analysis, relative, name, target, getattr(keyword.value, "lineno", None))


def python_file_for_module(module: str, module_to_file: dict[str, str], source_path: str | None = None) -> str | None:
    if module.startswith("."):
        if source_path is None:
            return None
        source_module_parts = Path(source_path).with_suffix("").parts
        level = len(module) - len(module.lstrip("."))
        remainder = module.lstrip(".")
        base = list(source_module_parts[:-level]) if level else list(source_module_parts)
        parts = base + ([*remainder.split(".")] if remainder else [])
    else:
        parts = module.split(".")

    parts = [part for part in parts if part]
    for end in range(len(parts), 0, -1):
        candidate = ".".join(parts[:end])
        if candidate in module_to_file:
            return module_to_file[candidate]
    return None


def python_file_for_import(item: dict, module_to_file: dict[str, str]) -> str | None:
    module = item["module"]
    if module.startswith(".") and not module.lstrip("."):
        module = f"{module}{item['name']}"
    if module.startswith("."):
        return python_file_for_module(module, module_to_file, item["path"])
    return python_file_for_module(module, module_to_file)


def entry_point_target_file(target: str, module_to_file: dict[str, str]) -> str | None:
    module = target.split(":", 1)[0].strip()
    if not module:
        return None
    return python_file_for_module(module, module_to_file)


def add_python_flows(analysis: dict):
    module_to_file = {item["module"]: item["path"] for item in analysis["python"]["modules"] if item["module"]}
    for item in analysis["python"]["imports"]:
        target = python_file_for_import(item, module_to_file)
        if target and target != item["path"]:
            analysis["candidate_flows"].append(
                {
                    "source": item["path"],
                    "target": target,
                    "kind": "python_import",
                    "confidence": "static_import",
                    "lineno": item["lineno"],
                }
            )

    cli_entry_flows: set[tuple[str, str]] = set()
    for entry_point in analysis["python"]["entry_points"]:
        kind = entry_point["kind"]
        if kind == "main_block":
            analysis["candidate_flows"].append(
                {
                    "source": entry_point["path"],
                    "target": entry_point["path"],
                    "kind": "cli_entry_point",
                    "confidence": "direct_main_block",
                    "lineno": entry_point.get("lineno"),
                }
            )
        elif kind == "project_script":
            target = entry_point_target_file(entry_point.get("target", ""), module_to_file)
            analysis["candidate_flows"].append(
                {
                    "source": entry_point["path"],
                    "target": target or entry_point.get("target", ""),
                    "kind": "cli_entry_point",
                    "confidence": "project_metadata",
                    "entry_point": entry_point.get("name"),
                }
            )
        elif kind in CLI_IMPORTS:
            key = (entry_point["path"], kind)
            if key in cli_entry_flows:
                continue
            cli_entry_flows.add(key)
            analysis["candidate_flows"].append(
                {
                    "source": entry_point["path"],
                    "target": entry_point["path"],
                    "kind": "cli_entry_point",
                    "confidence": "cli_library_candidate",
                    "entry_point": kind,
                    "lineno": entry_point.get("lineno"),
                }
            )


def add_external_dependencies(analysis: dict):
    stdlib = getattr(sys, "stdlib_module_names", set())
    local_modules = {
        item["module"].split(".", 1)[0]
        for item in analysis["python"]["modules"]
        if item.get("module")
    }
    existing = {
        (item["source"], item.get("path"), item["name"])
        for item in analysis["external_dependencies"]
    }

    for item in analysis["python"]["imports"]:
        if item["module"].startswith("."):
            continue
        top_level = item["module"].split(".", 1)[0]
        if not top_level or top_level in stdlib or top_level in local_modules:
            continue
        key = ("python_import", item["path"], top_level)
        if key not in existing:
            analysis["external_dependencies"].append(
                {"source": "python_import", "path": item["path"], "name": top_level, "lineno": item["lineno"]}
            )
            existing.add(key)

    for item in analysis["bash"]["commands"]:
        command = item["command"]
        if command in SHELL_BUILTINS or command.startswith("./"):
            continue
        key = ("bash_command", item["path"], command)
        if key not in existing:
            analysis["external_dependencies"].append(
                {"source": "bash_command", "path": item["path"], "name": command, "lineno": item["lineno"]}
            )
            existing.add(key)


def dedupe_records(records: list[dict], keys: tuple[str, ...]) -> list[dict]:
    seen: set[tuple] = set()
    deduped: list[dict] = []
    for item in records:
        key = tuple(item.get(field) for field in keys)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def summarize_directories(files: list[dict]) -> list[dict]:
    counts: dict[str, Counter] = defaultdict(Counter)
    for item in files:
        path = Path(item["path"])
        parent = path.parent.as_posix()
        if parent == ".":
            parent = "."
        counts[parent][item["role"]] += 1
    return [
        {"path": path, "file_count": sum(counter.values()), "roles": dict(counter)}
        for path, counter in sorted(counts.items())
    ]


def sort_analysis(analysis: dict):
    analysis["files"].sort(key=lambda item: item["path"])
    analysis["configs"].sort(key=lambda item: item["path"])
    analysis["python"]["modules"].sort(key=lambda item: item["path"])
    analysis["python"]["imports"].sort(key=lambda item: (item["path"], item["lineno"], item["module"], item["name"]))
    analysis["python"]["functions"].sort(key=lambda item: (item["path"], item["lineno"], item["name"]))
    analysis["python"]["classes"].sort(key=lambda item: (item["path"], item["lineno"], item["name"]))
    analysis["python"]["entry_points"] = dedupe_records(
        analysis["python"]["entry_points"], ("path", "kind", "name", "target", "route", "function", "lineno")
    )
    analysis["python"]["entry_points"].sort(
        key=lambda item: (
            item.get("path", ""),
            item.get("kind", ""),
            item.get("name", ""),
            item.get("target", ""),
            item.get("route", ""),
            item.get("lineno") or 0,
        )
    )
    analysis["bash"]["scripts"].sort(key=lambda item: item["path"])
    analysis["bash"]["commands"].sort(key=lambda item: (item["path"], item["lineno"], item["command"]))
    analysis["bash"]["calls"].sort(key=lambda item: (item["path"], item["lineno"], item["kind"], item["target"]))
    analysis["bash"]["env_vars"] = dedupe_records(analysis["bash"]["env_vars"], ("path", "name", "kind", "lineno"))
    analysis["bash"]["env_vars"].sort(key=lambda item: (item["path"], item["lineno"], item["name"]))
    analysis["bash"]["positional_args"].sort(key=lambda item: (item["path"], item["lineno"], item["arg"]))
    analysis["external_dependencies"] = dedupe_records(analysis["external_dependencies"], ("source", "path", "name"))
    analysis["external_dependencies"].sort(key=lambda item: (item["source"], item["path"], item["name"]))
    analysis["candidate_flows"] = dedupe_records(
        analysis["candidate_flows"], ("source", "target", "kind", "entry_point", "lineno")
    )
    analysis["candidate_flows"].sort(
        key=lambda item: (
            item.get("source", ""),
            item.get("target", ""),
            item.get("kind", ""),
            item.get("entry_point", ""),
            item.get("lineno") or 0,
        )
    )
    analysis["warnings"].sort(key=lambda item: (item.get("path", ""), item.get("kind", ""), item.get("lineno") or 0))


def finalize_status(analysis: dict):
    if not analysis["files"]:
        analysis["status"] = "partial"
        analysis["confidence"] = "low"
        analysis["warnings"].append(
            {
                "kind": "scaffold_partial_analysis",
                "message": "No analyzable files were found; analysis contains only repository metadata.",
            }
        )
        return

    if analysis["warnings"]:
        analysis["status"] = "partial"
        analysis["confidence"] = "medium"
    else:
        analysis["status"] = "complete"
        analysis["confidence"] = "high"


def analyze_repository(repo_root: Path) -> dict:
    root = repo_root.resolve()
    analysis = {
        "schema_version": 1,
        "status": "partial",
        "confidence": "low",
        "repo": {"root": str(root), "name": root.name},
        "directories": [],
        "files": [],
        "python": {
            "modules": [],
            "imports": [],
            "functions": [],
            "classes": [],
            "entry_points": [],
        },
        "bash": {
            "scripts": [],
            "commands": [],
            "calls": [],
            "env_vars": [],
            "positional_args": [],
        },
        "configs": [],
        "external_dependencies": [],
        "candidate_flows": [],
        "warnings": [],
    }

    for path in iter_repository_files(root, analysis["warnings"]):
        relative = rel_path(path, root)
        text = read_text(path, analysis["warnings"], root)
        if text is None:
            continue

        language = language_for(path, text)
        role = role_for(path, language)
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        analysis["files"].append(
            {
                "path": relative,
                "extension": path.suffix,
                "language": language,
                "role": role,
                "bytes": size,
                "line_count": len(text.splitlines()) if text else count_lines(path),
            }
        )

        if is_config(path):
            analysis["configs"].append({"path": relative, "role": "configuration"})

        if language == "python":
            parse_python(path, root, text, analysis)
        elif language == "bash":
            parse_bash(path, root, text, analysis)

        if path.name == "pyproject.toml":
            parse_pyproject(path, root, text, analysis)
        elif path.name.startswith("requirements") and path.suffix == ".txt":
            parse_requirements(path, root, text, analysis)
        elif path.name == "setup.cfg":
            parse_setup_cfg(path, root, text, analysis)
        elif path.name == "setup.py":
            parse_setup_py(path, root, text, analysis)

    analysis["directories"] = summarize_directories(analysis["files"])
    add_python_flows(analysis)
    add_external_dependencies(analysis)
    finalize_status(analysis)
    sort_analysis(analysis)
    return analysis


def run_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze a repository for architecture documentation evidence.")
    parser.add_argument("repo", nargs="?", default=".", help="Repository root to analyze.")
    parser.add_argument("--out", required=True, help="Path to write analysis JSON.")
    args = parser.parse_args(argv)

    repo_root = Path(args.repo)
    if not repo_root.is_dir():
        print(
            f"Repository path does not exist or is not a directory: {repo_root}",
            file=sys.stderr,
        )
        return 2

    analysis = analyze_repository(repo_root)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(analysis, indent=2, sort_keys=True), encoding="utf-8")
    return 0


def main() -> int:
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
