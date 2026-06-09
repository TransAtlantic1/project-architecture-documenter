# Markdown Output Contract

Use this reference when composing the final architecture document.

## Required File

The final user-facing artifact is a Markdown file.

- Use the path specified by the user.
- If no path is specified, use `docs/architecture/PROJECT_ARCHITECTURE.md`.
- Resolve relative output paths from the repository root unless the user provides an absolute path.
- Keep intermediate files in the same directory as the final Markdown file.

## Required Structure

Use this section order:

```markdown
# Project Architecture

## Chinese Summary

## Executive Overview

## Repository Map

## Functional Areas

## Entry Points and Runtime Flows

## Core Call Paths

## File Responsibility Index

## Data, Configuration, and External Dependencies

## Architecture Diagrams

## Maintenance Notes for Humans

## Agent Handoff Notes
```

## Section Requirements

### Chinese Summary

Write a concise Chinese summary for human readers. Include:

- 项目用途
- 核心入口
- 主要模块
- 关键调用主线
- 阅读和维护建议

### Executive Overview

Explain what the project does, the primary runtime modes, the most important entry points, and the high-level architecture.

### Repository Map

Show a filtered tree or directory list. Collapse generated, vendored, cache, virtual environment, build, and low-signal directories. Explain why any broad summarization was used.

### Functional Areas

Group files by behavior or responsibility. For each area, include purpose, key files, dependencies, and evidence.

### Entry Points and Runtime Flows

List CLI commands, Python module or script entries, Bash scripts, config-driven startup paths, and route candidates when present.

### Core Call Paths

Describe confirmed and candidate invocation chains. Use labels:

- `confirmed` for direct static evidence such as Bash calling a local Python script.
- `static import` for Python import relationships.
- `candidate` for plausible but unconfirmed runtime flows.
- `unknown` when the repository does not provide enough evidence.

When using analyzer output, map analyzer labels to final labels:

- `direct`, `direct_main_block`, `bash_to_python` with `confidence: direct`, and `bash_to_bash` with `confidence: direct` map to `confirmed`.
- `project_metadata` maps to `confirmed` only when the target resolves to an existing local module or function; unresolved metadata targets should be `unknown` or `candidate` pending source confirmation.
- `static_import` maps to `static import`.
- `cli_library_candidate` maps to `candidate`.
- Missing, null, or unrecognized analyzer labels map to `unknown` unless direct source inspection supports another label.

### File Responsibility Index

Use adaptive detail:

- Small repositories: list each relevant file.
- Large repositories: list core files individually and summarize tests, generated files, vendored code, caches, and repetitive support files.

Each row should include:

- File
- Responsibility
- Role
- Important symbols or commands
- Evidence confidence

Use row-level evidence confidence for file responsibilities. This is separate from the call-path labels above:

- `high`: the file was read directly and its responsibility is supported by concrete definitions, commands, config keys, or other cited source evidence.
- `medium`: the responsibility is inferred from imports, metadata references, directory placement, file name, or partial analyzer evidence, with at least one supporting local citation.
- `low`: the responsibility is plausible but weakly supported, such as filename-only evidence, summarized generated or vendored content, skipped large files, unreadable files, or unresolved targets.
- `unknown`: there is not enough evidence to assign a defensible responsibility.

### Data, Configuration, and External Dependencies

Include config files, environment variables, files read or written when visible, external commands, Python dependencies, and service or API clients when detectable.

### Architecture Diagrams

Use Mermaid when it clarifies the architecture or core flows. Keep diagrams compact enough to maintain.

### Maintenance Notes for Humans

Explain where to start reading, common extension points, operational caveats, and areas that deserve caution.

### Agent Handoff Notes

Include precise file map notes, assumptions, unknowns, confidence limits, and recommended next inspections.

## Evidence Standards

- Cite specific file paths for important claims.
- Cite functions, classes, commands, or config keys when available.
- Distinguish direct evidence from inference.
- Use `unknown` for missing evidence.
- Do not claim execution results for commands that were not run.
