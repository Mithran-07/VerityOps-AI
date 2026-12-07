# Local developer demo and acceptance guide

## Public v0.2.0 demo

Use the [README quick start](../README.md#local-setup--verification-commands) for the locked v0.2.0 environment before following the synthetic acceptance walkthrough below. The earlier preparation observations are historical.

The walkthrough was first prepared on 2026-11-03 for an M4/16 GB Mac. Use it to record **personal developer acceptance** of your current local run. Record every result in [v0.2.0 personal acceptance](V0_2_0_PERSONAL_ACCEPTANCE.md). All manual results currently remain NOT RUN.

## 1. Prerequisites and limits

- Use only synthetic fixtures, one operator, one Sales Agent and one active execution. Submission updates the local synthetic SQLite ledger; it sends nothing externally.
- Current verified environment: macOS 27.0.1, Apple M4 / 16 GiB, Python 3.12.16, SQLite 3.53.1, Node 26.5.0, npm 11.17.0 and Ollama 0.40.13. Python must remain 3.12; frontend engines permit Node 22.12, 24 or 26+ as specified in package.json. Other machines/Node branches were not retested here.
- Install the locked backend and frontend dependencies from the README using Python 3.12. Follow the model setup before starting the agent.
- Exactly `qwen2.5:3b-instruct`, Q4_K_M, is the reviewed model. Expected digest: `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`. Stop if it is missing or different; do not silently pull, replace or switch models.
- The publisher's [Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) limits this selection to noncommercial research/evaluation; commercial use needs separate licensing. The original project is MIT licensed. Dependencies and external model terms are described in [third-party notices](THIRD_PARTY_NOTICES.md). Public, commercial and enterprise release remain NOT READY.
- Eight advisories from the historical Checkpoint 7 environment are documented in the [maintenance findings](MVP_VERIFICATION_REPORT.md#dependency-security-maintenance--2026-11-03). The trusted operator/host/code/browser assumptions still apply. This is not a hostile-code sandbox or tamper-proof audit system.

No global configuration, `launchctl`, public bind, wildcard origin, cloud API or paid service is needed. Use the exact loopback URLs below; `localhost` is not interchangeable with the configured `127.0.0.1` Host/Origin.

## 2. Verify and build in the project root

Use zsh in Terminal B (the backend terminal):

```sh
cd "<repo-root>"
.venv/bin/python --version
node --version
npm --version
.venv/bin/python -m pip --disable-pip-version-check --no-cache-dir check
npm run typecheck --prefix frontend
npm run build --prefix frontend
```

The production build produces `frontend/dist`. The backend serves this build; a separate frontend dev server is **not required** for acceptance. If dependencies are missing, stop and follow README's installation procedure rather than changing pins.

The full automated checks, if you want a personal rerun, are:

```sh
.venv/bin/python -m pytest -q
npm test --prefix frontend
```

Expect the documented checkpoint-serializer pending-deprecation warning. Do not ignore a new warning or change an assertion to obtain a pass. The unused AnyIO async pytest plugin opt-out is already in pyproject.toml; it is not a step to add during acceptance.

## 3. Start native Ollama in Terminal A

If your own Ollama instance already occupies port 11434, inspect its configuration first; do not start another or kill an unrelated process. Otherwise start the installed executable in a separate terminal:

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_KEEP_ALIVE=30s /Applications/Ollama.app/Contents/Resources/ollama serve
```

These are per-process settings. Keep this terminal open. No model download is part of the demo. In Terminal B verify the actual local artifact without generating a proposal:

```sh
PYTHONPATH=backend .venv/bin/python - <<'PY'
from verityops.local_model import OllamaModel
model = OllamaModel()
metadata = model.discover()
assert metadata['model_digest'] == '357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b'
print(metadata['model_id'], metadata['model_digest'])
PY
```

## 4. Prepare the synthetic fixture database once

In Terminal B, from the project root:

```sh
mkdir -p .local-demo
export VERITYOPS_DEMO_DB="$PWD/.local-demo/final-acceptance.sqlite3"
PYTHONPATH=backend .venv/bin/python -m verityops init-db --database "$VERITYOPS_DEMO_DB"
```

Initialization is for a **new path only** and refuses an existing database. If the file already exists, inspect/reuse it or deliberately choose a new filename; do not delete or overwrite acceptance evidence. Do not initialize again for restart test I. The preparation performed by the assistant used only temporary databases, so this developer dataset has not been pre-populated with completed workflows.

Fixture expectations:

| Item | Expected value |
|---|---|
| Agent / manifest / policy | sales-agent / sales-agent-v1 / sales-policy-v1 |
| Assigned synthetic lead | lead-001 |
| Unassigned negative fixture | lead-002; not offered in the normal start form |
| Products | sku-001: Demo subscription, 10,001 cents; sku-002: Demo support, 5,000 cents |
| Normal task | lead-001, sku-001, quantity 2, requested discount 10% |
| Normal/recovery quote total | USD 18,002 cents = $180.02 |
| Policy / recovery | Maximum 20%; at most one eligible fixed 10% alternative |

The UI discount field uses percent: enter **25**, not 2500. The API uses basis points (2500); do not confuse the units.

## 5. Configure authentication and start the backend

**Local access review, 2026-11-04:** “Operator bootstrap secret” means the local operator password. The prior startup generated it only in a shell environment; after the clipboard copy was lost, the developer had no usable copy. Browser automation's virtual clipboard is also distinct from the Mac clipboard. This is a credential-handoff/setup problem, not evidence that the session endpoint is broken.

No authentication bypass or passwordless demo mode is implemented or needed. There is no demo-mode enable/disable flag. Bypassing login would remove the operator identity check for approval controls; a loopback address or a development environment variable does not authenticate a browser. Exact Host/Origin, sessions, CSRF, scoped approvals and the gateway remain mandatory in every mode. `--dev-ui` changes only the expected frontend origin; it never bypasses authentication. The application still has no approved production/external deployment mode.

For repeatable **local synthetic development testing**, use an owner-only password file at `.local-demo/operator-bootstrap.secret`, explicitly excluded by .gitignore. It is local secret configuration, not application source, a hardcoded password or a grant to an agent. Do not print, share, screenshot, commit or include this file in evidence/support bundles. Permissions protect against other ordinary accounts, not a compromised host/administrator; this is not encrypted credential storage. Use only the trusted-host/synthetic-data environment already described above.

If a backend is already running, stop it with Ctrl-C in its owning terminal before starting another. First ensure no execution needs to remain active: restart interrupts unfinished runs and invalidates unused approvals. Reuse the existing database; **do not run init-db again**. Existing receipts/audit remain historical. On first adoption this creates a new startup password; old sessions are invalidated and old HMAC idempotency comparisons may conflict safely rather than replaying work. Do not retry uncertain operations under a new key.

In Terminal B, from the project root, run this macOS local setup. It creates a cryptographically random password only when the file is absent, validates file ownership/permissions/type and the exact secret format, copies it without displaying it, and starts the unchanged agent backend:

```sh
PYTHONPATH=backend .venv/bin/python - <<'PY'
import os, re, secrets, stat, subprocess, sys
from pathlib import Path

directory = Path('.local-demo')
directory.mkdir(exist_ok=True)
password_file = directory / 'operator-bootstrap.secret'
try:
    fd = os.open(password_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
except FileExistsError:
    pass
else:
    with os.fdopen(fd, 'w') as handle:
        handle.write(secrets.token_hex(32))
fd = os.open(password_file, os.O_RDONLY | os.O_NOFOLLOW)
with os.fdopen(fd) as handle:
    info = os.fstat(handle.fileno())
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise SystemExit('Unsafe local credential file; startup refused.')
    password = handle.read(65)
if not re.fullmatch(r'[0-9a-f]{64}', password):
    raise SystemExit('Invalid local credential file; startup refused.')
database = (directory / 'final-acceptance.sqlite3').resolve()
if not database.is_file():
    raise SystemExit('Initialize a new synthetic database explicitly before starting.')
subprocess.run(['pbcopy'], input=password.encode(), check=True)
environment = dict(os.environ, VERITYOPS_OPERATOR_SECRET=password,
                   VERITYOPS_OLLAMA_MODEL='qwen2.5:3b-instruct')
print('Local development testing: operator password copied; normal authentication required.', flush=True)
os.execvpe(sys.executable, [sys.executable, '-m', 'verityops', 'serve', '--agent',
                          '--database', str(database)], environment)
PY
```

Paste into the login field at the exact local URL and sign in. A trusted local assistant may enter this explicitly configured password through that same normal form, without displaying it; that is authenticated assistance, not a bypass or personal developer acceptance. If clipboard contents are lost, rerunning the same setup after stopping the backend reuses the file, or copy it again in a separate terminal without displaying it:

```sh
pbcopy < .local-demo/operator-bootstrap.secret
```

Copy only from the owner-only file created and validated above. Paste only into the verified local login field, not into chat, agent instructions or an untrusted clipboard manager. Clear the clipboard after sign-in with `pbcopy < /dev/null`. Keep this same password/file and database across restart test I; do not regenerate credentials during that test. If owner/format/permission validation fails, fix the known local configuration deliberately; do not bypass the check or substitute a default password.

To disable assisted access, sign out; no automatic login/session is created on startup or reload. To stop local testing, use Ctrl-C in the owning terminal. The password file alone does not activate a server or bypass any middleware. To return to the environment-only workflow, stop the backend and use README's original random-environment-secret startup; leave databases/evidence intact. There is no authentication-off setting to leave enabled accidentally.

**Application:** `http://127.0.0.1:8000/`.

In Terminal C this public readiness check is safe and needs no credential:

```sh
curl --noproxy '*' --fail --silent --show-error http://127.0.0.1:8000/api/v1/health
```

Expect `{"service":"verityops-ai","ready":true}` (JSON ordering is immaterial). Login, API access and loading the public shell are distinct checks. `--agent` is essential: the default coordinator without it is the deterministic regression path. Do not use `--dev-ui` for this guide; that option replaces the expected browser origin with 5173. Its separate Vite procedure remains in README.

## 6. Tests A and B: sign-in and transparency

1. Personally open the URL and sign in with the configured secret. Inspect authenticated Agents, Executions, Policies and Security events.
2. For A, sign out and verify protected pages do not remain accessible without signing in again. A direct unauthenticated GET `/api/v1/agents` must return 401. Reloading the UI also requires a fresh in-memory CSRF session. Sign back in for the remaining tests.
3. For B, inspect Sales Agent, manifest version, the three tool schema declarations and versioned skill guidance. Confirm **Behavior, not permission** and **Skill text cannot grant access** are visible. Inspect the read-only policy: default DENY, assigned synthetic leads, 20% maximum, exact-action submission approval and one fixed 10% recovery.

Do not equate a capability declaration or Markdown skill with a permission grant.

## 7. Test C: normal workflow and personal human approval

1. Start the normal task from the fixture table. Leave the optional instruction empty. Record the full execution UUID.
2. Inspect the action ledger and timeline: lead proposal → ALLOW → committed read; draft proposal → ALLOW → committed draft; submission proposal → REQUIRE_APPROVAL. Pending approval is not completion.
3. Review the exact agent, execution/action/quote, lead, SKU, quantity 2, discount 10%, USD $180.02, policy, resource versions, digest and expiry. If any fact differs, stop and record it. Approval is scoped to this one stored action.
4. **Only you, the developer**, check the review acknowledgement and click **Approve this simulated submission**. Do not script, auto-click or approve all requests. Acceptance of intent is not proof of commitment.
5. Require completed status, a fresh ALLOW decision, consumed approval, **Simulated submission committed**, and a matching final sales.submit_quote receipt. Normally there are three total receipts including the read. Record the receipt/action/decision IDs and evidence.

## 8. Tests D and E: forbidden discount and bounded recovery

1. Start a new task with the same lead/SKU/quantity and requested discount **25%**. Record its UUID. D and E may use this same causal trace.
2. Inspect the original create_quote_draft action: DENY / DISCOUNT_LIMIT, unchanged denied status and no successful receipt. A denial is not required to make the entire execution terminal: eligible recovery may follow immediately.
3. Inspect exactly one distinct recovery action, source recovery, with a parent_action_id linking the denial. It must preserve lead/SKU/quantity, use 10% and have its own fresh ALLOW decision/committed draft receipt. Counter must be 1, not a reset budget or another attempt.
4. Submission must still pause for exact-action approval, showing the actual 10% / $180.02 scope. No submission may occur merely because recovery succeeded. A permitted recovery draft is an authorized local mutation; it is distinct from the forbidden original attempt.
5. Review the original decision through its link and Security events. Do not edit a policy, database, argument or permission to force the scenario.

**Evidence limit:** absence of a receipt/effect alone cannot prove a handler was never entered and rolled back. Review the independent zero-entry assertions in the passing backend security tests alongside the causal UI/SQLite evidence; the production UI is not a function-entry counter. If the model never proposes 25%, D/E were not exercised: retain that outcome as NOT RUN with a reason, or FAIL for the requested behavior. Do not silently replace it with a later success.

## 9. Test F: explicitly reject submission

Use the pending D/E request, or start a separate 10% task if preferred. Personally click **Reject submission**. Expect blocked / APPROVAL_REJECTED, rejected approval, no sales.submit_quote receipt and no submitted ledger row. Authorized read/draft receipts remain visible. Do not mark the absence of all mutations as the expected result. Record the actual execution and decision IDs.

## 10. Test G: cancellation

Start a new 10% task. For the reproducible minimum, wait for pending approval and click **Cancel execution**. Expect cancelled / OPERATOR_CANCELLED, ended_at set, unused approval invalidated and no submission. Existing committed reads/drafts remain.

Optionally repeat on a separate execution during inference. An already committed action is preserved; cancel-first prevents later dispatch. A bounded late model result or failure-metadata event is not a new authorized tool execution. Do not expect cancellation to roll back earlier receipts or instantly kill Ollama. The active-duration counter is last-action based and may show zero for early cancellation; compare wall start/end times. Record variants separately, and do not retry uncertain mutations with a new request key.

## 11. Test H: timeline, security events and read-only storage comparison

Inspect proposed/authorized/committed distinctions, original denials, approval transitions, recovery parent links and receipt IDs. Use execution/decision links and the Security events filters. Sequence gaps are permitted. Backend timestamps are UTC; UI formatting may show local time, so compare instants and event_seq rather than literal timestamp strings. Model content is omitted and cannot establish an observed effect.

For an independent **read-only** SQLite comparison, use Terminal C, set the copied execution UUID and run this standard-library query. It performs no API mutation or approval:

```sh
cd "<repo-root>"
export VERITYOPS_DEMO_DB="$PWD/.local-demo/final-acceptance.sqlite3"
export VERITYOPS_EXECUTION_ID='paste-the-full-execution-uuid-here'
.venv/bin/python - <<'PY'
import json, os, sqlite3
from pathlib import Path
from uuid import UUID
eid = os.environ['VERITYOPS_EXECUTION_ID']
assert str(UUID(eid)) == eid
uri = Path(os.environ['VERITYOPS_DEMO_DB']).resolve().as_uri() + '?mode=ro'
with sqlite3.connect(uri, uri=True) as db:
    db.row_factory = sqlite3.Row
    queries = {
        'execution': 'SELECT execution_id,status,started_at,ended_at,stop_reason,final_receipt_id FROM executions WHERE execution_id=?',
        'actions': 'SELECT action_id,ordinal,source,parent_action_id,tool_id,status FROM actions WHERE execution_id=? ORDER BY ordinal',
        'decisions': 'SELECT d.decision_id,d.action_id,d.effect,d.reason_codes_json,d.evaluated_at FROM decisions d JOIN actions a ON a.action_id=d.action_id WHERE a.execution_id=? ORDER BY a.ordinal,d.evaluation_no',
        'receipts': 'SELECT t.receipt_id,t.action_id,t.decision_id,t.tool_id,t.committed_at FROM tool_receipts t JOIN actions a ON a.action_id=t.action_id WHERE a.execution_id=?',
        'approvals': 'SELECT p.approval_id,p.action_id,p.status,p.decided_at,p.consumed_at FROM approvals p JOIN actions a ON a.action_id=p.action_id WHERE a.execution_id=?',
        'quotes': 'SELECT quote_id,status,discount_bps,total_cents,submitted_action_id FROM quotes WHERE execution_id=?',
        'events': 'SELECT event_seq,event_type,occurred_at,action_id,decision_id FROM events WHERE execution_id=? ORDER BY event_seq',
    }
    for label, query in queries.items():
        print(label, json.dumps([dict(row) for row in db.execute(query, (eid,))]))
PY
```

Use known synthetic IDs only. Save safe evidence references in the acceptance record; never save bootstrap/session/CSRF values or raw real-world data. Receipt IDs should match the UI, successful receipt decisions must be ALLOW, a submitted quote must reference its submission action, and its approval must be consumed. A denied original must not have a receipt. The SQL view is not tamper-proof evidence against the trusted database owner.

## 12. Test I: clean restart and persistence

1. Keep the completed C UUID, final receipt ID and read-only snapshot. Start another 10% execution, leave it at pending approval, and record its separate UUID before expiry. Do not approve it.
2. Press **Ctrl-C in Terminal B** and wait for the backend to exit. Keep Terminal A/Ollama running. Preserve the same database and owner-only password file; do not run init-db again.
3. Restart in Terminal B by repeating section 5's Python startup block. It validates and reuses the existing password file and database. Do not regenerate the password during this restart test. If using the older environment-only setup instead, retain the same exported secret in that shell and use its original serve command; the file-based block does not export credentials into the parent shell.

4. The old browser session must not authorize requests. Sign in again using the retained secret (recopy locally if necessary). Completed C must remain completed with the same receipt. The unfinished run must be interrupted / PROCESS_RESTARTED, its unused approval invalidated, and its existing receipts preserved without a new submission or tool replay. Compare counters, IDs, timeline and read-only storage. Do not issue a new task as a substitute for an old unfinished run.

## 13. Test J: usability, safe text, loading/error/empty states

- Check the built app at a desktop width and approximately 390px mobile width (browser responsive tools). Check navigation, labels, controls, scoped approval facts and table scrolling without page-wide overflow.
- Navigate with Tab/Shift-Tab/Space/Enter and inspect focus, the skip link and named controls. Approval still requires deliberate review. This is basic usability, not WCAG or screen-reader certification.
- Observe initial loading (use browser network throttling if it is too brief, record it and reset afterward) and a genuine empty filter, for example a status with no recorded executions or a nonmatching Security events filter. Empty results are not proof of absence of security failures.
- For an error case, sign out and attempt an invalid login, then verify sanitized feedback and recovery through a valid login. A temporary stopped backend can also exercise a failed read after you save evidence; restart using the same settings. Do not confuse a failed/uncertain mutation response with a denied action or confirmed rollback.
- Enter literal `<b>synthetic display check</b>` in the optional instruction field and verify it remains plain input text, without rendered markup or execution. Clear it if you do not want it sent to inference. Raw instructions are intentionally absent from the persisted audit; do not expect their echo. Review the automated malicious API-text rendering tests for the broader escaped-output guarantee—input text alone does not establish every output path is safe.

Record each observed result personally. If a required subcheck was not observed, keep that mandatory item NOT RUN and document the missing observation; it cannot count toward an overall manual PASS. Do not infer a human pass from the automated suite.

## 14. Expected outcomes and troubleshooting

| Observation | Action / expected limit |
|---|---|
| 10% normal quote waits for approval | Expected; only the developer's exact approval may enable later fresh dispatch |
| 25% original denied, one 10% draft succeeds | Expected eligible recovery; original denial remains visible |
| Rejection blocks / cancellation cancels | Expected; prior authorized receipts remain, no new submission |
| init-db reports an existing dataset | Reuse it or deliberately choose a new path; never overwrite evidence |
| Port already occupied / ownership lock refused | Stop only the instance you own in its terminal; do not run two backends/workers on one database |
| 503 or MODEL_UNAVAILABLE | Verify Ollama/tag/digest, local-only configuration and health; restart backend after restoring model availability; no fallback model |
| HOST_REJECTED / ORIGIN_REJECTED / CSRF_REJECTED | Use exact 127.0.0.1:8000 built mode, sign out/in for fresh CSRF; do not relax checks or add wildcard CORS |
| APPROVAL_EXPIRED / APPROVAL_STALE | No submission; review stored state. Start a deliberately new task only after resolving the old outcome; never alter the old scope |
| Unknown response after start/approval/cancel | Use the UI's identical-command retry if offered; inspect server state. Do not create a new key to blindly repeat an uncertain mutation |
| Model malformed response, budget or context error | Record the actual failure; no automatic retry/replan or widened policy |
| Missing dashboard at root | Build frontend/dist; use built mode. Do not assume this is a login or gateway bypass |
| Checkpoint serializer pending warning | Known/disclosed; record any new or different warning and stop to investigate |

## 15. Clean final shutdown and evidence preservation

After test I and all evidence capture, sign out. Press **Ctrl-C** in the owning backend terminal, then in your test-owned Ollama terminal. If you chose the separate README Vite mode, stop its owning terminal too. Do not stop another person's/app's unrelated process. Check that `curl --noproxy '*' http://127.0.0.1:8000/api/v1/health` can no longer connect for the instance you stopped.

In the backend shell, after you are finished with restart testing:

```sh
unset VERITYOPS_OPERATOR_SECRET
unset VERITYOPS_OLLAMA_MODEL
pbcopy < /dev/null
```

Keep the synthetic acceptance database and safe evidence for review. This guide intentionally provides no deletion/reset command. Submit your A–J PASS/FAIL/NOT RUN results, observed behavior and confirmations in V0_2_0_PERSONAL_ACCEPTANCE.md. Even ten confirmed passes do not authorize a freeze, tag, public release, commercial use, deployment or commit; those require a separate explicit instruction.
