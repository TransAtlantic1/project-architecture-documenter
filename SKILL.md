---
name: project-architecture-documenter
description: Use when asked to generate or update project architecture documentation for a codebase, especially Python and Bash repositories; includes repository structure, file responsibilities, entry points, runtime flows, interface call paths, dependencies, Mermaid diagrams, human onboarding notes, and agent handoff notes, with final output as Markdown.
---

# Project Architecture Documenter

Use this skill to generate an evidence-based Markdown architecture document for a repository.

## Output Rule

The final user-facing artifact is Markdown.

- If the user specifies an output path, use that path.
- If the user does not specify an output path, write `docs/architecture/PROJECT_ARCHITECTURE.md`.
- Resolve relative output paths from the repository root unless the user provides an absolute path.
- Put intermediate files in the same directory as the final Markdown file.
- The default intermediate evidence file is `analysis.json`.
- Optionally write `architecture.mmd` only when a separate Mermaid file helps.

## Safety Rule

Do not modify source code.

Allowed writes:

- Final architecture Markdown file.
- `analysis.json`.
- Optional diagram or analysis support files in the architecture output directory.

Do not:

- Edit Python, Bash, configuration, README, or project source files.
- Execute project business logic.
- Install dependencies.
- Run migration, deployment, destructive, or networked commands.

## Audience and Language

Write the main document in English.

Include a concise Chinese summary near the top with:

- 项目用途
- 核心入口
- 主要模块
- 关键调用主线
- 阅读和维护建议

The rest of the document should use English while preserving exact code identifiers, file paths, command names, and technical terms.

## Workflow

1. Identify the repository root from the user request or current working directory.
2. Resolve the final Markdown output path.
3. Create the output directory if needed.
4. Read `references/markdown-output-contract.md` before composing the final document.
5. Try to run the bundled analyzer:

   ```bash
   python3 <skill-dir>/scripts/analyze_project.py <repo-root> --out <architecture-dir>/analysis.json
   ```

6. Treat `analysis.json` as the primary evidence base.
7. Read additional source files only when needed to confirm responsibilities, entry points, and call paths.
8. If the analyzer fails or has partial confidence, read `references/analysis-fallback.md` and build evidence manually.
9. Generate the final Markdown document.
10. Run the quality gate before reporting completion.

## Evidence Rules

- Important claims must cite concrete files, functions, classes, scripts, commands, or configuration files.
- Mark incomplete call chains as `candidate call path` or `inferred from imports`.
- Do not present inferred runtime behavior as confirmed behavior.
- List unknowns and recommended next inspections.
- Explain adaptive summarization when large or low-signal directories are summarized instead of expanded file by file.

## Python and Bash Focus

Prioritize:

- Python packages, modules, imports, functions, classes, CLI entry candidates, direct script entry blocks, and web route candidates.
- Bash shebangs, sourced files, local script calls, external commands, exported variables, and positional arguments.
- Metadata and configuration files such as `pyproject.toml`, `setup.py`, `requirements*.txt`, `Makefile`, `.env.example`, Docker files, and CI files.

## Analyzer Expectations

The bundled analyzer is a static evidence collector. It should not execute repository code. Its output may include confirmed static evidence and candidate flows. The final Markdown must preserve those confidence levels.

When the analyzer completes with `status: complete` and `confidence: high`:

- Use `analysis.json` for the repository map, files, symbols, scripts, configs, dependencies, and candidate flows.
- Read source files for high-value confirmation before writing major architecture claims.

When the analyzer exits successfully but reports `status: partial` or `confidence: low|medium`:

- Read `references/analysis-fallback.md`.
- Use the JSON as partial evidence and fill gaps with manual inspection.

When the analyzer fails:

- Read `references/analysis-fallback.md`.
- Gather equivalent evidence manually with `rg`, `find`, and targeted source reads.

## Quality Gate

Before completion, verify that the final Markdown:

- Contains `Chinese Summary`, `Executive Overview`, `Repository Map`, `Functional Areas`, `Entry Points and Runtime Flows`, `Core Call Paths`, `File Responsibility Index`, `Data, Configuration, and External Dependencies`, `Architecture Diagrams`, `Maintenance Notes for Humans`, and `Agent Handoff Notes`.
- Includes file evidence for important claims.
- Lists assumptions and unknowns.
- Has no unresolved placeholders.
- Does not claim a command was run unless it was actually run.
- Does not describe inferred behavior as confirmed behavior.
- Keeps writes limited to documentation and intermediate architecture files.
