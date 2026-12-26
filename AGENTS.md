# NOVU Builder — Codex Operating Rules

<!-- novusion-development-hygiene:start -->
## Development hygiene (MANDATORY)

Follow the Novusion Development Hygiene skill, `.claude/skills/novusion-development-hygiene/SKILL.md`, in every task. Its mandatory core:

- **One project = one repository = one working directory.** Git worktrees, second checkouts and copies of a project are forbidden, whatever the reason; versions only via branches, commits and tags. Before switching a branch, keep every uncommitted change safe.
- **Never create anything outside the repository you work in** - no file, folder, script, log, cache, scratchpad, staging, backup or copy; nothing in `J:\tmp`, `J:\temp`, on other drives or in the user profile. Helper scripts and test data go into the repository's `test/`, build work into `build/`. A tool that writes TEMP outside: point its TEMP/TMP inside the project; if that is impossible, stop and report - never create an alternative workspace.
- **One `build/`, one `test/` (test sources in `tests/`), one `build.bat` entry point, one `dist/`** (`patch/`, `runtime/`, `release/`, `previous/`). No `build_core`, `build_new`, `build_cuda13`, numbered or timestamped folders, no second build script. A repository's established deviation named in its own `CLAUDE.md` / `AGENTS.md` is used until the owner agrees a plan - never added to.
- **Every folder exists exactly once;** no loose logs or notes in the repository root.
- **`CHANGELOG.md` in the repository root, always, kept with every change** (owner, 2026-12-26). Every change a person would notice - added, changed, fixed, removed - gets its entry in the root `CHANGELOG.md` in the same commit as the change, newest first, in the file's existing format (a new file: `## Unreleased` with `### Added` / `### Changed` / `### Fixed` / `### Removed`, one plain-English line each). Never in `docs/` or anywhere else, never a second changelog; one found elsewhere is moved to the root with `git mv` (merged into the root one if both exist) and its references updated. Missing: create it.
- **Plugin ownership and distribution:** Distribute each plugin under the product that offers it. Build its package into the owning product repository's distinct dist/plugins folder and register it in NovuAdmin under Apps > that product > Plugins. A shared installer, bridge, packaging tool, or external host application does not change the owner. For example, NovuGT integrations for Houdini, Blender, Unreal and Unity belong to NovuGT. NovuHub's plugin catalog and packages are for NovuHub-owned plugins.
- **No automatic patch tests.** A patch request authorizes building and packaging only. After creating a patch, do not start any tests, including smoke, installation, regression or release gates, in the foreground or background. Do not leave test jobs running from the patch workflow. Run tests only on a separate explicit user request.
- **Retention:** `dist/release/` Release 1 only, `dist/patch/` at most 3, `dist/previous/` at most 3; never remove the patch baseline or a rollback target.
- **Start of the task:** check the repository, `git status`, `build/`, `test/`, `build.bat`, parallel build folders and free disk space; say in a line what you found. A violation found is recorded, never added to.
- **End of the task:** remove your own leftovers, check that no new folder appeared outside the structure, check `git status` and the size; report it.
- **Never delete automatically:** source, uncommitted changes, databases, user data, active builds or test environments, other agents' work, Release 1, the latest 3 releases, unknown files. Cleanup beyond your own leftovers: tag with the NovuExplorer `Delete` badge - the owner deletes.
- **Houdini / Unreal:** one project folder / one `.uproject` and one `Content/`; never copy a project; final assets, maps, Blueprints, plugins and approved simulations are protected.
- **C++ / Qt toolchain: always the Qt-shipped tools** - CMake `C:\Qt\Tools\CMake_64\bin\cmake.exe`, Ninja `C:\Qt\Tools\Ninja\ninja.exe`, and the Qt MSVC kit `C:\Qt\<version>\msvc2022_64` (with the installed MSVC compiler); never a CMake or Ninja from Visual Studio, PATH or anywhere else.
- Applies to every technology: C++, Qt, Python, .NET, web, Houdini, Unreal and the rest.
<!-- novusion-development-hygiene:end -->

<!-- novusion-authorship-standard:start -->
## Authorship (MANDATORY)

Follow the Novusion Technology Authorship Standard skill, `.claude/skills/novusion-authorship-standard/SKILL.md`, in every task. Its mandatory core:

- **The author is Pavel Dostál, Novusion** (https://novusion.com, info@novusion.com).
- **Every new source file starts with the Novusion standard header**, exactly this, in its language's comment syntax (`#` lines for Python, PowerShell, CMake; `rem` for batch; `<!-- -->` for HTML/XML):

```
/*
 * Copyright (c) 2026 Novusion
 * Website: https://novusion.com
 * Contact: info@novusion.com
 *
 * Author: Pavel Dostál
 * Project: [Project Name]
 * Module: [Module Name]
 * Description: [Brief description]
 * Created: [YYYY-MM-DD]
 */
```

  `Created` is the day the file was created and never changes. Existing files keep their own headers - never rewrite historical information; vendored code keeps its own licence.
- **Claude or any other AI is never named as author, co-author or creator** - not in code, comments, metadata, UI, file names, documentation, package manifests or commit messages (no `Co-Authored-By:` AI lines, no "Generated with" lines).
- Binary assets (Unreal assets, geometry, textures) and JSON files need no header; their source code, scripts and shaders do.
- Before finishing a task: check the new files have the header, Novusion and Pavel Dostál are named correctly, and no AI is named as an author.
<!-- novusion-authorship-standard:end -->

<!-- novusion-ui-lifecycle-standard:start -->
## UI lifecycle and rendering (MANDATORY)

Follow the Novusion UI Lifecycle & Rendering Standard skill, `.claude/skills/novusion-ui-lifecycle-standard/SKILL.md`, in every task. Its mandatory core:

- **Visual consistency is mandatory across Novusion.** Before adding or changing any screen, feature, panel, dialog, menu or control, inspect the closest existing screen in the same product and its source. Use the product's shared design system and established navigation, layout, spacing, typography, icons, colours, controls, interaction patterns and loading, empty, error and disabled states. Place features where users look for that task. Backend reuse must never dictate navigation. Do not ship default toolkit controls, local style substitutes or a parallel component set. Extend the shared kit first when a component is missing. Compare the rendered result with the reference at normal and narrow sizes in every supported theme before release. Report any unverified visual state explicitly.
- **The UI is built once and persists.** Widgets, layouts, pages and panels are constructed at initialization and reused; normal navigation never recreates a page or layout. A widget is created only for a genuinely new element and destroyed only when that element is removed or its owner's lifecycle ends.
- **Only what changed is updated.** A chat message updates its conversation; streaming its active message; image generation its task and the relevant Gallery/Assets entries (never Chat or other media); Studio its graph nodes and execution states; Planning its plan and tasks; a workspace change no other workspace. No global refresh for an unrelated change.
- **Domain events with identity.** Each event names its entity, workspace and module; a component subscribes only to what it owns; incremental model updates (dataChanged, row insert/remove), never a full reset for a small change; no generic "changed" signal, no duplicate connections or subscriptions.
- **State survives updates:** cursor, focus, scroll, selection and multi-selection, tree expansion, graph zoom and pan, editor contents, unsaved input, Inspector and Queue state. Never rebuild a widget to change its content.
- **Styles once.** The application stylesheet is applied at startup; navigation never restyles globally; a theme change updates the palette; an environment change only the affected controls; no per-item stylesheets where shared rules or delegates suffice.
- **Rendering.** Expensive work, disk and database access off the GUI thread and out of interactive handlers; parsed data and repeated queries cached; model/view + delegates for dynamic collections.
- **Resources.** Hidden pages are invalidated and refresh when shown; a removed workspace or module releases its resources; no unbounded page or widget accumulation; no duplicate timers or background subscriptions. Never fix update cost with timers or lower frequency - fix the routing at the source.
- **Verify, not assume.** A significant lifecycle change is verified by widget creation/destruction counts, stylesheet/repolish counts, GUI-thread blocking, frame time, memory after repeated navigation, real application interaction and a before/after comparison. Passing unit tests alone does not establish UI readiness.
- **Diagnostics go to the log, never to the UI (owner, 2026-12-26, strict).** All technical diagnostics belong only in the log. A backend never hands diagnostic output to the UI; the UI shows only what matters to the user - no debug text, statistics, internal paths or warnings, no extra captions or explanations nobody asked for. Never create new UI elements on your own initiative, and a backend fix never changes the UI without an explicit request. Check these points before finishing every task.
- **Layout & overflow (owner, 2026-12-26).** The parent decides the available space: no child exceeds its parent's bounds, content never enlarges the main window, every component adapts to the space it gets, and no control ends up out of reach. Long text never stretches a window: primary information wraps, secondary information may elide with a tooltip, long paths, URLs, file names and unbroken strings have defined behaviour, dynamic content never resizes components uncontrolled. Every overflow has a defined answer (long text: wrap or elide; many items: scroll; too little width: rearrange; wide table: column priority or scroll; tall dialog: scrollable content; many buttons: overflow menu; small window: responsive layout). Verify at the minimum supported and maximized window size, live resize, extremely long texts, DPI change, language change, side panels opened and closed.
- **Layout validation (owner, 2026-12-26).** Every UI change is verified with the `novusion-ui-layout-validator` skill: build and launch, run the Layout Validator and the Layout Stress Test, fix until no relevant ERROR remains, check the real UI and report the results; a validation that cannot run is a recorded blocker and the UI is not reported complete.
<!-- novusion-ui-lifecycle-standard:end -->

<!-- novusion-ui-layout-validator:start -->
## UI layout validation (MANDATORY)

Follow the Novusion UI Layout Validator skill, `.claude/skills/novusion-ui-layout-validator/SKILL.md`, in every task. Its mandatory core:

- **Layout validation is automatic for every UI change (owner, 2026-12-26).** It applies without being asked whenever you create or change UI, a layout, components or styles, a dialog, panel, table or list, fix a visual bug or refactor UI.
- **The procedure:** (1) implement the change to the Novusion UI standards; (2) build and launch the application; (3) run the Layout Validator and the Layout Stress Test; (4) analyse the structured JSON report; (5) fix the findings; (6) repeat until no relevant ERROR remains; (7) check the real UI visually; (8) put the validation results in the final report.
- **Never** ignore a finding or switch a check off to get a passing run; never mask overflow by clipping or hiding content; never raise a window's minimum size as a substitute for fixing the layout.
- **A validation that cannot run is a blocker:** record it exactly (what is missing, in which repository) and continue with the other work. Unverified UI is never reported as fully complete.
- Full rule, checks and report format: `.claude/skills/novusion-ui-layout-validator/SKILL.md`.
<!-- novusion-ui-layout-validator:end -->

For substantial repository work, read and follow:

`docs/CODEX_EXECUTION_POLICY.md`

These instructions apply repository-wide unless a more specific nested
`AGENTS.md` explicitly overrides them for its own subtree.

## Core rules

- Prefer one coherent engineering mission over many unnecessary small handoffs.
- Autonomy does not mean assumption.
- Every material conclusion must be supported by actual evidence.
- Never simulate commands, invent outputs, or report unexecuted work as PASS.
- Use best-effort maximum execution: continue independent safe work after a blocker.
- Mark dependent unexecuted work explicitly as `NOT RUN — DEPENDS ON <phase>`.
- Do not perform a general repository audit unless the task explicitly requests one.
- Inspect only files and dependencies necessary for the current engineering objective.
- Do not search for unrelated improvements.
- Do not broaden scope beyond the authorized objective.
- Prefer one targeted pre-commit review over repeated general audits.
- Runtime and release work requires real runtime evidence where applicable.
- A Codex statement alone is not sufficient evidence of correctness.
- If a newly discovered problem is evidenced, safely fixable, and remains within
  the authorized objective and scope, diagnose it, fix it, verify it, and continue.
- If resolution requires a material architecture, security, schema/migration,
  dependency/platform, destructive-operation, product-decision, or milestone
  expansion, do not guess or improvise. Record the finding and leave that part
  unresolved unless the task explicitly authorizes the expansion.

The detailed policy in `docs/CODEX_EXECUTION_POLICY.md` is mandatory for
substantial Codex work in this repository.
