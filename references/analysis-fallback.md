# Analysis Fallback

Use this reference when `scripts/analyze_project.py` fails, cannot be run, reports `status: partial`, or reports `confidence: low|medium`.

## Manual Evidence Gathering

Start with file discovery:

```bash
rg --files -g '!**/.git/**' -g '!**/.venv/**' -g '!**/venv/**' -g '!**/env/**' -g '!**/__pycache__/**' -g '!**/.pytest_cache/**' -g '!**/.mypy_cache/**' -g '!**/node_modules/**' -g '!**/dist/**' -g '!**/build/**'
```

If `rg` is unavailable, use:

```bash
find . -type f \
  -not -path '*/.git/*' \
  -not -path '*/.venv/*' \
  -not -path '*/venv/*' \
  -not -path '*/env/*' \
  -not -path '*/__pycache__/*' \
  -not -path '*/.pytest_cache/*' \
  -not -path '*/.mypy_cache/*' \
  -not -path '*/node_modules/*' \
  -not -path '*/dist/*' \
  -not -path '*/build/*'
```

Inspect Python entry candidates:

```bash
rg -n "if[[:space:]]+__name__[[:space:]]*==[[:space:]]*['\"]__main__['\"]|argparse|click|typer|fire|FastAPI|Flask|@.*\\.(get|post|put|patch|delete|route)" -g '*.py'
```

Inspect Python imports:

```bash
rg -n "^(from|import) " -g '*.py'
```

Inspect Bash relationships:

```bash
rg -n "^(source|\\.) |python[0-9.]* .*\\.py|bash .*\\.sh|sh .*\\.sh|\\./.*\\.sh|export [A-Za-z_][A-Za-z0-9_]*" -g '*.sh' -g '*.bash'
```

Inspect project metadata:

If this command reports that no files were searched, it usually means no matching metadata files were present.

```bash
rg --hidden -n "\\[project\\.scripts\\]|dependencies|install_requires|console_scripts|requirements|ENTRYPOINT|CMD|make " \
  -g 'pyproject.toml' \
  -g 'setup.py' \
  -g 'setup.cfg' \
  -g 'requirements*.txt' \
  -g 'Dockerfile' \
  -g 'Makefile' \
  -g '.github/**' \
  -g '!**/.git/**'
```

## Confidence Labels

Use these labels in the final Markdown:

- `confirmed`: direct static evidence shows the relationship.
- `static import`: Python import evidence shows a dependency, but runtime execution is not confirmed.
- `candidate`: evidence suggests a likely flow, but more inspection or runtime tracing would be needed.
- `unknown`: the repository does not provide enough evidence.

## Analyzer Label Mapping

When using `analysis.json`, map analyzer `kind` and `confidence` values to final Markdown labels this way:

| Analyzer label | Usually found in | Final Markdown label | Use in final document |
| --- | --- | --- | --- |
| `direct` | `candidate_flows[].confidence` for Bash script calls | `confirmed` | A Bash script directly calls another local script or Python file. Cite the source script, target, and line when available. |
| `bash_to_python` | `candidate_flows[].kind` | `confirmed` when paired with `confidence: direct`; otherwise `candidate` | A Bash script invokes a local Python file. |
| `bash_to_bash` | `candidate_flows[].kind` | `confirmed` when paired with `confidence: direct`; otherwise `candidate` | A Bash script sources or invokes another local shell script. |
| `direct_main_block` | `candidate_flows[].confidence` | `confirmed` | A Python file has a direct `if __name__ == "__main__"` entry block. |
| `project_metadata` | `candidate_flows[].confidence` | `confirmed` only when the target resolves to an existing local module or function; otherwise `unknown` or `candidate` pending source confirmation | Project metadata declares a script or console entry point. Cite the metadata file, target string, and resolved source when available. |
| `static_import` | `candidate_flows[].confidence` | `static import` | Python import evidence links two local modules, but runtime execution is not confirmed. |
| `cli_library_candidate` | `candidate_flows[].confidence` | `candidate` | A CLI library import such as `argparse`, `click`, `fire`, or `typer` suggests CLI behavior, but an invocation path is not confirmed. |
| Missing, null, or unrecognized labels | Any analyzer section | `unknown` unless direct source inspection supports another label | Inspect source before assigning a stronger label. |

## Manual Review Rules

- Read source files around entry points before describing a call path.
- Read files referenced by Bash scripts before describing Bash orchestration.
- Do not execute project scripts.
- Do not install dependencies.
- Do not modify source files.
- Keep generated files inside the architecture output directory.
