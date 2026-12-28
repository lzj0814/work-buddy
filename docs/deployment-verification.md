# Isolated install & runtime verification

Verification of the packaged work-buddy application from a clean checkout of
`upgrade/comprehensive-overhaul` at `5eec2175` (package version `0.2.0`), run on
Windows in a throwaway directory. No existing installation was present or touched
(`%USERPROFILE%\work-buddy` and `%LOCALAPPDATA%\work-buddy` do not exist on the
test machine), and no real user data, API key, Vault, PATH, registry, autostart,
or tray state was involved.

## Isolation layout

Test root: `%TEMP%\wb-rt` (removed afterwards; not part of the repository).

| Path | Contents |
|---|---|
| `src/` | clean detached git worktree at `5eec2175` + the branch's built `dashboard-react/dist` |
| `dist/payload/` | output of `packaging/build_payload.py` (101 MB with vendored `uv.exe` 0.11.26 from `packaging/vendor_uv.py --target windows`) |
| `app/` | simulated install home: payload copied in, `vendor/bootstrap.ps1` added, isolated `.venv` inside |
| `data/` | `paths.data_root`: managed Python (`data/uv/python`), SQLite DBs, logs, caches |
| `vault/`, `repos/` | empty directories passed as `vault_root` / `repos_root` |

Pre-checks: ports 5123–5127 were free; no `work-buddy`/`wbuddy` process was running.

## What was built and how it was installed

1. `packaging/build_payload.py --root src --out dist/payload` — copied every
   allow-listed item (`work_buddy`, `knowledge`, `prompts`, `sidecar_jobs`,
   `.claude`, `docs`, `dashboard-react/dist`, config templates, metadata); nothing
   was reported missing.
2. `packaging/vendor_uv.py --target windows --out dist/payload/vendor` — vendored
   the pinned `uv.exe` 0.11.26.
3. Payload copied to `app/` and `packaging/windows/bootstrap.ps1` copied to
   `app/vendor/` (the same layout `work-buddy.iss` installs).
4. Bootstrap steps 1–3 reproduced with isolated `UV_DATA_DIR` /
   `UV_PYTHON_INSTALL_DIR`:
   - `uv python install 3.11` → CPython 3.11.15 under `data/uv/python`;
   - `uv venv --clear --python <that python> app/.venv`;
   - `uv pip install --index-strategy unsafe-best-match --extra-index-url
     https://download.pytorch.org/whl/cpu -e "app[tray]"` → 119 packages resolved,
     81 installed (including editable `work-buddy==0.2.0`), exit 0, 1m57s.
5. Provisioning run in-process with `provision(home=app, data_dir=data,
   vault_root=vault, repos_root=repos, timezone="Asia/Shanghai",
   no_harness=True, start=True)`. Two machine-integration side effects of the real
   installer were deliberately skipped for this isolated test:
   - `userpath.install_cli_shim` was replaced by a no-op (it edits
     `HKCU\Environment\Path` and writes `app/bin/wbuddy.cmd`);
   - bootstrap steps 5–6 (login auto-start task, tray icon) were not run.

## Results (14 / 14 checks passed)

Evidence: `scratch/rt_verify5.log`, `scratch/rt_verify_results.json`,
`scratch/rt_install.log` (copies kept outside the repository in the working
workspace under `release-verification/`).

| Check | Result | Evidence |
|---|---|---|
| provisioning + sidecar start | pass | `provision.ok=true`; `config.yaml`, `config.local.yaml`, `.mcp.json` written; `paths.data_root` and `sidecar.python_executable` pinned; sidecar started pid 8808. Bootstrap checks 5/8 passed; the 3 failures are expected on a fresh machine (vault is not an initialized Obsidian vault, project notes dir missing, no Anthropic API key). |
| dashboard context | pass | `GET /api/dashboard/context` → 200, `timezone: Asia/Shanghai`, `now` present |
| dashboard UI + task API | pass | `GET /app` → 200, 3,789 bytes, `<title>work-buddy</title>`, 5 `/app/assets/` refs; `GET /api/tasks/view` → `ok: true`; `GET /api/tasks/namespaces` → `ok: true` |
| MCP gateway connect + skill execution | pass | Streamable HTTP `http://127.0.0.1:5126/mcp`: 8 tools (`wb_init`, `wb_search`, `wb_run`, `wb_advance`, `wb_status`, `wb_step_result`, `wb_skill_result`, `wb_capability_result`); `wb_init` initialized; `wb_search("agent_docs")` returned the declaration; `wb_run("agent_docs", {"path": "architecture/repo-structure", "depth": "summary"})` returned a 963-char lookup result; `wb_status` reported `messaging_service: running`, `embedding_service: offline (optional — search uses BM25 without it)` |
| settings read | pass | `GET /api/settings/values` → `wb.journal.smart-processing` = `disabled` |
| dashboard write → storage | pass | `PATCH /api/settings/values/wb.journal.smart-processing` `{scope: "profile", value: "enabled"}` → 200; `GET` shows `enabled` (`revision: value:1`, source `profile`); `data/db/settings.db` (32,768 bytes; tables `_migration_history`, `journal_day_policy_epoch`, `setting_value_state`) present |
| sidecar stop | pass | `stop_sidecar` → `stopped: true, was_running: true`; all five ports free |
| sidecar restart | pass | `start_sidecar` → new pid 13240 |
| persistence after restart | pass | `GET /api/settings/values` still returns `enabled` with `source: profile` after restart |
| restore default | pass | `PATCH` back to `disabled` → 200 and re-read `disabled` |
| MCP after restart | pass | 8 tools; `wb_run("agent_docs", …)` returned 963 chars with no retry |
| cleanup | pass | `stop_sidecar` → ports 5123–5127 all free; no work-buddy processes left |

## Compiled installer smoke test (Inno Setup 6.7.3)

After the isolated run above, `packaging/windows/work-buddy.iss` was compiled and the
resulting installer was installed and uninstalled silently on this machine. No
work-buddy install and no `%LOCALAPPDATA%\work-buddy` / `%USERPROFILE%\work-buddy`
directory existed beforehand; everything the test created was removed or moved aside
afterwards.

| Step | Command / artifact | Result |
|---|---|---|
| Compile | `ISCC.exe /DAppVersion=0.2.0 packaging\windows\work-buddy.iss` (Inno Setup 6.7.3, installed via winget) on a clean detached worktree at `b7e81eff` holding the branch's `dashboard-react/dist`, `build_payload.py` output (101 MB) and vendored `uv.exe` 0.11.26 | `Successful compile (41.406 sec)` → `dist\work-buddy-0.2.0-setup.exe`, 25,497,513 bytes, SHA-256 `2803144cbf15d414966cd99c23c62c09adf31f3fb40600973c9d864446a90572` |
| Silent install | `work-buddy-0.2.0-setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=%TEMP%\wb-rel\install /TASKS="harness_none" /LOG=…` | exit 0; setup log `Installation process succeeded`; files laid out (`.venv`, `vendor\bootstrap.ps1`, `bin\wbuddy.cmd`, `config.yaml`, `data\`) |
| Bootstrap run by installer | `powershell -File {app}\vendor\bootstrap.ps1 -AppHome … -Data %LOCALAPPDATA%\work-buddy -Uv …\uv.exe -Harness "" -Tray 0` | `Process exit code: 0` in 2m11s; transcript: uv installed CPython 3.11.15, venv created, dependencies installed, `Provisioned work-buddy home`, `Sidecar started. (pid=7608)`, `Registered scheduled task 'WB-Sidecar'`; markers `.install-ok` and `.autostart-ok` written |
| Runtime after install | sidecar session log + `runtime\service_logs\*` | messaging `:5123`, dashboard, embedding and MCP gateway started; `service-heartbeat: ok — 4/4 healthy`; scheduled jobs (`vault-index-rebuild`, `ir-index-rebuild`, `task-creation-reconcile`, …) ran for ~7 minutes; only expected warning: no embedding model download (optional, offline) |
| Machine integration | scheduled task, user PATH, Start menu | `WB-Sidecar` task (Ready) → `{app}\.venv\Scripts\pythonw.exe -m work_buddy.sidecar`; `HKCU\Environment\Path` gained `<install>\bin`; Start-menu folder and `HKCU\…\Uninstall\{8F3E2A10-…}_is1` created |
| Silent uninstall | `{app}\unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /LOG=…` | exit 0; `Uninstallation process succeeded`; `{app}` removed including `.venv`; `%LOCALAPPDATA%\work-buddy\uv` removed; `WB-Sidecar` task absent; user PATH byte-identical to the pre-install snapshot; uninstall key and Start-menu folder gone; no `python`/`pythonw`/`wbuddy` processes left; `%LOCALAPPDATA%\work-buddy` (5.3 MB: agents, db, logs, caches) preserved by design |
| Machine restored | — | the test-created `%LOCALAPPDATA%\work-buddy` was moved to `%TEMP%\wb-rel\post-uninstall-data`; the throwaway install directory was deleted by the uninstaller |

Not exercised: the interactive wizard pages (silent mode only), a repair install over
an existing installation, the tray task (not selected; `-Tray 0`), reboot/login
auto-start execution (the task was registered and removed, not logged out/in), and the
clean-VM matrix of the release CI.

Evidence (workspace, outside the repository): `release-verification/work-buddy-0.2.0-setup.exe`,
`installer-iscc.log`, `installer-setup-install.log`, `installer-setup-uninstall.log`.

## Not covered by this run

- **Installer wizard UI**: the compiled installer was exercised in silent mode only
  (previous section); interactive wizard pages, repair install, and login auto-start
  execution were not checked. The earlier isolated run below did not use the `.exe` at
  all; it drove the payload and bootstrap steps directly.
- **Machine integration in the isolated run**: PATH shim, login auto-start task, tray
  icon, and `wbuddy uninstall` were intentionally excluded there; the compiled-installer
  smoke test covered PATH shim, auto-start task registration and `wbuddy uninstall`,
  but not the tray icon.
- **Model-backed features**: no Anthropic key or local model was configured, so LLM
  calls, embedding-backed search, and agent harness projection were not exercised.
- **Fresh-install task editing**: native task mutations stay fenced until the
  operator task cutover activates native authority (`TaskAuthorityUnavailable`);
  `/api/tasks/view` reads succeed. Persistence was therefore verified through the
  settings API and SQLite rather than task creation.

## Formal deployment notes (for the user)

1. CI/release workflow builds `work-buddy-<version>-setup.exe` (same payload +
   `vendor_uv.py` + `ISCC.exe /DAppVersion=$(python packaging/version.py)
   packaging\windows\work-buddy.iss`).
2. Test the installer on a clean Windows VM/profile: install → finish page reports
   success (`.install-ok` in `%LOCALAPPDATA%\work-buddy`), dashboard on
   `http://127.0.0.1:5127/app`, MCP on `http://localhost:5126/mcp`, then uninstall
   and confirm `%LOCALAPPDATA%\work-buddy` data is preserved.
3. Only after that, publish the draft GitHub release. Do not overwrite an existing
   install; the installer is per-user (`PrivilegesRequired=lowest`) and repairs in
   place.
