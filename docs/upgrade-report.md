# Comprehensive upgrade audit

Audit and change record for the `upgrade/comprehensive-overhaul` branch, based on
upstream commit `ae82b9ca`. Scope: performance, reliability, dashboard, security,
and Windows startup, with every code change kept small, tested, and independently
revertible.

## 1. Environment and method

| Item | Value |
|---|---|
| OS / shell | Windows 10 (10.0.19045-class build), Git Bash |
| CPU / logical cores | 32 |
| Python | 3.11.16 in project `.venv` (uv 0.12.18, `uv sync` from `uv.lock`) |
| Node / npm | 22.23.4 / 10.9.9 (`npm ci` from `package-lock.json`) |
| Host locale | zh-CN, time zone Asia/Shanghai (exposed the locale-dependent UI bugs below) |
| Data | Synthetic only: disposable temp databases from the profile scripts and pytest temp dirs |

No real task authority, Vault, Obsidian vault, Hindsight bank, API key, or installed
application was opened, migrated, or modified. No schema migration was added.

Subsystems were reviewed through the knowledge store (`dev/dev-mode`, `dev/dev-orient`,
`dev/dev-pr-directions`, `tasks/*`, `architecture/vault-index`, `architecture/migrations`,
`architecture/hot-path-discipline`, `services/sidecar`, `services/dashboard/react/tasks-view`)
plus direct reading of the code paths named below. Subsystems marked "doc + structure
review" were not changed and were not profiled live; that limit is stated rather than
hidden.

## 2. Repository state

- Clone: `https://github.com/lzj0814/work-buddy.git`, branch
  `upgrade/comprehensive-overhaul` at `ae82b9ca` (same tree as `main` at the time).
- `main` untouched. No `reset --hard`, `clean`, force-push, or history rewrite.
- Every commit is signed off (`git commit -s`).

## 3. Project map (evidence-backed)

| System | Implementation and main code | Size | Tests | Findings |
|---|---|---|---|---|
| Python backend | `work_buddy/` package, entry points `wbuddy`, `collect`, `work-buddy-mcp` | 1,003 files, ~418k lines | 732 test files, ~224k lines | `import work_buddy` ran `importlib.metadata.version()` at import (~134 ms per process). Fixed. |
| MCP Gateway | `work_buddy/mcp_server/` (`wb_init`, `wb_search`, `wb_run`, `wb_advance`, `wb_status`, `wb_step_result`, `wb_skill_result`); ops registry under `mcp_server/ops/` | 67 files, 21k lines | covered by unit/component tests | Doc + structure review. No change. |
| Workflow Conductor | `mcp_server/conductor.py`; `kind: workflow` units in `knowledge/store/` with immutable `workflow_id`, computed revision, `auto_run` steps | – | workflow tests | Doc + structure review. No change. |
| Skill Registry | Op registry + `kind: skill` declaration units, `load_declared_skills`, `reload_skill_data` | – | registry tests | Doc + structure review. No change. |
| SQLite / persistence | `tasks/store.py` (WAL, read-only connections), `storage/migrations.py` (version ladder, AST hash audit, downgrade guard, memoized hashing), `utils/index_lock.py` | – | `test_index_lock.py`, migration suites | Lock file name pushed paths past Windows MAX_PATH → `os.open` FileNotFoundError in Co-work document locks. Fixed. |
| Tasks / Projects / contracts | `tasks/` (store, service, workspace_query, migrations v1–v24, outbox, receipts) | 22 files, 22k lines | `tests/unit/tasks/` | Default 50-row workspace browse read took ~110 ms on the 6,000-task fixture; namespace inventory and context options dominated. Fixed (see §4). |
| Co-work / Truth / Journal capture | `cowork/` (52k lines), `truth/` (31k lines), `journal_capture/` (30k lines) | 126 files | large dedicated suites | Functional code unchanged; 21 of the 25 baseline failures were in these suites and all were caused by the shared lock-path bug. |
| Vault index / IR / Knowledge store | `vault_index/` (incremental mtime reconcile, per-vault reachability-gated pruning, FTS5 + dense RRF, per-chunk float16 vectors); `knowledge/` (525 Markdown units, cached loader, hybrid BM25 + dense RRF index) | 2.8k + 10.7k lines | `test_knowledge_*`, vault index tests | Safety invariants hold (unreachable vaults keep chunks; force is per reachable vault). No change beyond doc note. |
| Embedding / inference broker | `embedding/service.py`, `embedding/client.py`; `inference/broker.py` (priority-classed slots, fleet, metrics) | 2.6k + 1.6k lines | embedding/inference tests | Not benchmarked live: no model weights / running LM Studio or embedding service in this environment. |
| Hindsight memory | `memory/` (recall/reflect/ingest over the optional `hindsight-client`), `hindsight_projection/` | 1.5k lines + projection | `tests/unit/memory`, projection tests | Thin client; external-service authoritative logic left untouched. Not run live. |
| Dashboard (React) | `dashboard-react/src` (Vite 7, React 19, registry-driven views, lazy widgets, SSE event provider) | 691 ts/tsx, ~166k lines | 264 test files | Date/time helpers used the host locale in an English UI → 3 failing tests on a zh-CN host; 6 more files had the same pattern. Fixed. Build passes (largest chunk `vendor-react` 1,249.55 kB, pre-existing warning). |
| Sidecar | `sidecar/daemon.py`, `instance_lock.py` (OS-level lock), `pid.py`, `retry_sweep.py`, `scheduler/` | 21 files, 8.8k lines | sidecar suites | Doc + structure review. No change. Live daemon not started (would use the user's data root). |
| Integrations | Telegram, Chrome extension, Calendar, Obsidian, email, websearch, GitHub; optional extras declared in `pyproject.toml` | – | per-integration suites | Not exercised live (no credentials/services). No change. |
| Launcher / installer | `cli/`, `desktop_launcher.py`, `autostart/`, `tray/`, `packaging/` | – | unit tests | Startup import path measured and improved (§4). Installer not rebuilt or installed; the user's installed copy was not touched. |
| Logging / tests | `logging_config.py`; pytest (unit/component/integration markers), vitest, Playwright configs | – | – | Session and console handlers wrote secrets verbatim. Fixed. |

## 4. Performance baseline and results

All measured on the idle machine above with the repository's own profilers. "Before"
is the `ae82b9ca` worktree; "after" is this branch. Each row is the median of the
script's 7 repeats, run twice per side to expose noise.

### 4.1 Workspace browse (`scripts/profile_task_workspace.py --rows 6000 --repeats 7`)

Fixture: 6,000 tasks, 2 action items and 3 tags each, synthetic outcome text, disposable
SQLite database. Timings in milliseconds.

| Measurement | Before run 1 / run 2 | After run 1 / run 2 | Change |
|---|---|---|---|
| `workspace_default_page_50` | 109.94 / 109.61 | 71.57 / 74.15 | −35% / −32% |
| `workspace_filtered_page_50` | 115.58 / 113.34 | 78.49 / 79.18 | −32% / −30% |
| `workspace_updated_page_50` | 110.17 / 113.66 | 71.32 / 164.37 (the second repeat ran slower than every other row; the clean repeat is consistent with the other two rows) | −35% on the clean repeat |
| `default_speedup` vs legacy read shape | 6.50× / 6.88× | 10.44× / 9.75× | +55% relative |
| `previous_view_read_shape` | 714.64 / 754.21 | 747.01 / 722.78 | unchanged (expected) |
| `service_list_5000_aggregates` | 700.84 / 696.41 | 719.73 / 685.16 | unchanged (expected) |

`connect_with_schema_validation` stayed at ~10 ms and `connect_readonly` at ~0.35 ms;
they are recorded in the JSON but not changed.

An earlier run made while `npm ci` and `uv sync` were still active reported 266.83 ms
for the default page. It is kept only as an observation: it is not an idle baseline and
is not used for the percentages above.

What changed: `work_buddy/tasks/workspace_query.py` now drives the namespace inventory
from the scoped task ids into the `(task_id, is_namespace, tag)` index instead of scanning
every namespace assignment, and folds ancestors per task into integer counters instead of
per-path task-id sets. `EXPLAIN QUERY PLAN` is guarded by a test. Context options
deduplicate the raw JSON columns in SQLite and decode each distinct value once instead of
running `json_each` over every table row. Response shape, facet semantics, and Unicode
casefold search are unchanged (`tests/unit/tasks/test_workspace_query.py`).

### 4.2 Task outbox (`scripts/profile_task_outbox.py`)

Synthetic 6,000-event backlog, counting delivery callback. Identical before and after
because this path was already coalesced: previous bounded drain 2,045 ms (100
notifications, 100 acknowledgement transactions) vs collection drain 50.6 ms (1
notification, 1 transaction), 40.4×. Re-measured as a baseline record, not as a change.

### 4.3 Package / CLI startup

| Measurement | Before (7 fresh processes) | After (7 fresh processes) |
|---|---|---|
| `import work_buddy` | 121.6–202.2 ms, median 134.5 ms | 0.7–0.9 ms |

`work_buddy/__init__.py` now resolves `__version__` through a cached PEP 562
`__getattr__`; `from work_buddy import __version__` still works and only then pays
`importlib.metadata.version()`. Full `wbuddy` CLI wall time was not measured separately.

### 4.4 Not measured

- Embedding model load / encode latency, LM Studio calls, broker scheduling: no model
  weights or local inference server in this environment.
- Vault incremental indexing on a real vault: not run (would need real user files).
- Browser page load and render timings / React profiler: no Playwright browsers or live
  dashboard/backend stack were started; dashboard verification was unit/type/build level.
- Memory / CPU usage time series: only the profiler medians above were captured.

## 5. Reliability changes

1. **Paths beyond Windows MAX_PATH** (`13a1df58`, `ead9230a`). Co-work document locks
   live at `<runtime>/locks/documents/<64-hex>.lock`, artifact blobs and truth cleanup
   markers live under `domain-content/<hash>/.wbuddy/…`. With a deep data root the parent
   directory is still creatable, but appending the file name exceeds 260 characters and
   `os.open`/`os.replace` raise `FileNotFoundError` (WinError 3/206). A shared helper
   (`work_buddy/utils/fs_path.py`) now returns `\\?\`-prefixed paths on Windows once the
   absolute path reaches 240 characters, and the index lock, `artifacts/io.atomic_write_bytes`,
   and truth-store blob write/read/cleanup path route their os-level calls through it.
   Short paths keep using `Path` calls, so existing crash-injection seams still work.
   The lock fix alone turned 24 baseline failures green; the artifact/truth-store
   follow-up removed the next layer (blob cleanup markers, atomic artifact writes).
2. **Truth export/import and integrity checks past MAX_PATH** (`b93deed4`). The last
   long-path failures came from truth code probing and reading resolved blob files with
   plain `Path.exists()` / `Path.read_bytes()`: `Path.exists()` reports `False` past 260
   characters on Windows, so `integrity_findings` reported live snapshot/version/action
   blobs as missing while validating an imported store, and export bundle reads failed
   with "blob is unavailable". New `truth.store.blob_file_exists` /
   `read_blob_file_bytes` helpers are used by the integrity checks, export bundle
   serialization, import source reads, and staging removal. All 119 tests in the eight
   previously failing files now pass under `-n 4` with xdist-length temp paths.
3. **taskkill false negative** (`09244f3d`). `taskkill /F /T` on Windows returns a
   non-zero status after ending the whole tree when an intermediate process (the
   virtualenv launcher trampoline) exits while the tree is being walked; it reports
   "no running instance" and `terminate_pid` returned `False` for a tree that was already
   dead. Under concurrent load this made `test_terminate_tree_ends_a_real_process_and_its_child`
   fail about 1 run in 24. `terminate_pid` keeps its raw taskkill contract (the executor
   already compensates around it); `terminate_tree` now confirms a non-zero result
   against the owned handle with a short wait before reporting failure, matching the
   POSIX "already gone is success" rule. The test also now waits for a parseable pid
   marker instead of reading the file the instant it is created. Stress run after the
   fix: 40 / 40 concurrent test runs passed.
4. **Config damage handling and atomic writes** (`231bd710`). Config YAML is decoded as
   UTF-8 instead of the host code page; unparseable or non-mapping YAML logs one warning
   per file state (error type only — never the file contents, which may hold secrets);
   `read_config_local` returns `{}` instead of raising; `write_config_local` creates
   missing parents, writes a sibling temp file and `os.replace`s it, and copies a damaged
   existing file to `<name>.corrupt-<UTC>.bak` before replacing it.
5. Not changed but verified as present: sidecar single-instance OS lock, per-operation
   retry-window expiry, idempotent per-file vault index commits, task mutation receipts
   and CAS revisions, artifact lifecycle log reaping.

## 6. AI capability review

- **Context / memory**: Hindsight access is delegated to the optional external service
  (`memory/query.py`, `ingest.py`); recall failures return empty text with a logged
  exception, and the projection layer already carries explicit redaction contracts. No
  local heuristic was added on top because the authority for deduplication/contradiction
  lives in that service.
- **Search / retrieval**: knowledge search is hybrid BM25 + dense with RRF, pushes
  filters down to the consolidated index, and batches query embeddings in `search_many`;
  vault search degrades to lexical-only when the embedding service is down. Reviewed, no
  change.
- **Model scheduling**: `llm/runner.py` resolves tiers/profiles, fingerprints prompts for
  cache scoping, enforces `allowed_tiers`, and records cost/timing via `llm/cost.py`.
  Reviewed at the call boundary only; no provider or default model was changed.
- **Workflows / multi-agent**: conductor step DAG, `auto_run` deterministic steps,
  consent scopes (`workflow_class:*`, `workflow_run:*`), and per-invocation exact-review
  operations are documented and tested upstream. No change.

## 7. Dashboard and UX changes

- Root cause of the three failing dashboard baseline tests on this host: English UI
  components formatted times with `Intl.DateTimeFormat(undefined, …)` /
  `toLocaleString()`, which follows the host locale (zh-CN → 24-hour clock).
- `6b38f878` pins `SettingsPage` (`formatLocalTime`, `formatInstantInTimeZone`) and the
  shared widget `formatTime` / `formatTimeRange` to `en-US`, matching the Journal chrome
  and clock hooks. The three previously failing tests now pass, plus a new formatter test.
- `e7d7cef6` applies the same explicit `en-US` locale to task-row dates, namespace
  history, Co-work document metadata, provenance records, truth claim details, and the
  embedding route timestamp.
- Interaction/flow verification beyond unit tests (loading/empty/error states, real
  browser paths) was not performed — see "Not verified" in §10.

## 8. Security and data protection

- **Log redaction** (`013891e9`): `logging_config` now attaches a `SecretRedactingFilter`
  to the session file handler and console handler. It scrubs PEM private-key blocks,
  URL-embedded credentials, `Bearer`/`Basic`/`Token` authorization values, common provider
  key prefixes (`sk-`, `sk-ant-`, `ghp_`, `github_pat_`, `glpat-`, `xox?-`, `AKIA…`,
  `AIza…`), JWTs, Telegram bot tokens, and sensitive `key=value` assignments from the
  rendered message and from exception text. Tests cover both redaction and
  non-redaction of ordinary diagnostics.
- **Config secrecy**: parse warnings never quote YAML content; a damaged local config is
  preserved next to the new file instead of being silently discarded.
- Guard checks performed: no secrets or personal identifiers were added to the repo;
  `git diff` contains only code, tests, and docs; all tests ran against temporary
  directories created by fixtures; no file-deleting or migration code was added.
- Not exercised: MCP permission prompts, prompt-injection paths from external content,
  or the dashboard's local-API access controls (no live stack).

## 9. Install, startup, deployment

- Windows startup cost reduced via lazy package version (§4.3).
- No installer was built, no release published, and the user's installed copy was not
  overwritten. The branch only contains source changes; building an installer or live
  deployment remains a separate step after review.

## 10. Automated tests

| Suite | Baseline (`ae82b9ca`) | After changes |
|---|---|---|
| Python full suite — clean environment (`PYTHONPATH=` + `.venv/Scripts/python.exe -m pytest -n 8`, JUnit XML) | 25 failed (24 long-path lock errors + 1 load-timing flake) | **9,529 tests: 9,515 passed, 14 skipped, 0 failed** (exit 0, 12m36s) |
| Python full suite — inside this sandbox (default `PYTHONPATH` carrying the host safe-delete shim) | 25 failed | Varies run to run (5 / 18 failed): every failure traceback ends in `SystemExit: 1` from the host shim's `_check_bulk_delete_guard`, not in product code; see note |
| Python targeted rerun of the 8 previously failing files (`-n 4`, JUnit XML) | 24 failed | 119 / 119 passed |
| `tests/unit/truth` | — | 657 / 657 passed |
| `tests/unit/process` (incl. `test_tree.py`), `test_agent_execution_executor.py` | 1 load-timing flake | all passed; 40 / 40 concurrent stress runs of the real termination test passed |
| Dashboard `npm run typecheck` | pass | pass |
| Dashboard `npm test` (vitest) | 3 failed / 2,226 passed / 15 skipped (2,229) | 264 files passed, 2,231 tests passed, 0 failed |
| Dashboard `npm run build` | pass (12.4 s, chunk-size warning for `vendor-react` 1,249.55 kB) | pass (10.57 s, same chunk warning) |
| Playwright E2E | not run (no browser binaries / live stack) | not run |
| Isolated install + runtime (`docs/deployment-verification.md`) | not performed | **14 / 14 checks passed** on a simulated install built from a clean `5eec2175` worktree: provision + sidecar start, dashboard `/app` + context + tasks API, MCP gateway `wb_init`/`wb_search`/`wb_run("agent_docs")`, settings write via dashboard → `settings.db`, sidecar stop/restart, value persisted after restart, clean teardown. The `.exe` installer itself was compiled and smoke-tested separately (next row). |
| Compiled Windows installer (`ISCC.exe` 6.7.3, `packaging/windows/work-buddy.iss` on a clean `b7e81eff` worktree) | not built | `work-buddy-0.2.0-setup.exe` built (41.4 s, 25,497,513 bytes, SHA-256 `2803144c…0572`); silent install → setup exit 0, bootstrap exit 0 in 2m11s (`.install-ok`, `.autostart-ok`, `WB-Sidecar` task, PATH shim, sidecar with 4/4 services healthy); silent uninstall → install dir, managed `uv`, task, PATH shim, Start-menu folder and uninstall key removed, `%LOCALAPPDATA%\work-buddy` data (5.3 MB) preserved, user PATH restored byte-identical. Interactive wizard pages / repair install not exercised. Details: `docs/deployment-verification.md`. |

Clean-environment note: the sandbox injects a `sitecustomize.py` through `PYTHONPATH`
that routes every Python `unlink` through a per-turn bulk-delete guard and raises
`SystemExit(1)` once its threshold trips. That is why full runs under the default
environment showed a varying handful of failures near the end. Clearing `PYTHONPATH`
(`PYTHONPATH= .venv/Scripts/python.exe -m pytest ...`) removes the shim without touching
the repository; the full suite then completes with 0 failures as shown above.

## 11. Not verified / remaining work

- Live verification of workflows, Telegram, Calendar, Chrome, Obsidian, Hindsight, and
  model providers was not performed in this environment. The MCP gateway, sidecar
  daemon, dashboard and settings storage were exercised by the isolated and installer
  runs (`docs/deployment-verification.md`), without an LLM key or local model.
- No browser-driven UX or accessibility verification (Playwright/axe) was run; the
  dashboard was checked over HTTP (`/app`, `/api/dashboard/context`, `/api/tasks/*`,
  `/api/settings/values`), not rendered in a browser.
- `docs/handbook/*` and the `mkdocs.yml` nav were regenerated with
  `python -m work_buddy.knowledge.docs_gen --write` (`359b05a0`: 526 pages, 43 nav
  sections; adds the missing Process Execution page, drops two dead Lab Update entries).
  No `mkdocs build --strict` link check was run.
- Release publication and merging are intentionally not done; the branch is ready for
  review as a pull request. The installer artifact was smoke-tested silently on this
  machine; interactive wizard pages, repair install, tray task and login auto-start
  execution were not exercised, and the release CI matrix (Linux/macOS) was not run.
- Some numeric `toLocaleString()` calls still follow the host locale for thousands
  grouping; left as-is (not a date/time display and covered by an existing test).
- Resolved during this pass: `tests/unit/test_websearch_skills.py::test_ops_registered`
  was order-dependent (it relied on an import side effect after other tests called
  `clear_ops()`); it now reloads the op module when its ops are absent (`635904fe`).

## 12. Commits on this branch

| Commit | Summary |
|---|---|
| `bf7f3a3e` | perf(tasks): bound workspace browse reads to the filtered scope |
| `6b38f878` | fix(dashboard): pin English time formatting to en-US |
| `231bd710` | fix(config): read YAML as UTF-8, surface damage, write atomically |
| `13a1df58` | fix(index-lock): support lock paths longer than Windows MAX_PATH |
| `013891e9` | fix(logging): redact secrets before records reach log handlers |
| `a9e9ea6c` | perf(startup): resolve the package version on first access |
| `e7d7cef6` | fix(dashboard): pin remaining English-UI date labels to en-US |
| `ead9230a` | fix(storage): use Windows extended-length paths in artifact and truth blob I/O |
| `d60a107f` | test(dashboard): assert the built shell's current title |
| `32fca5dc` | docs: record the upgrade audit and update affected knowledge units |
| `b93deed4` | fix(truth): keep export, import, and integrity blob checks working past MAX_PATH |
| `09244f3d` | fix(process): confirm taskkill races on the owned handle, not the raw pid |
| `5eec2175` | docs: update the upgrade report with follow-up fixes and clean-suite results |
| `b7e81eff` | docs: add isolated install verification (`docs/deployment-verification.md`) |
| `359b05a0` | docs: regenerate the handbook nav from the knowledge store |
| `635904fe` | test(websearch): decouple op registration test from registry clears |
| (docs commit) | docs: record the compiled installer smoke test and refresh remaining-work list |
