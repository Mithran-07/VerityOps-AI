# VerityOps AI `v0.2.0` — Personal Acceptance Guide & Status (`A–J`)

> **Candidate Baseline:** `v0.2.0-advanced-local-candidate` (`78b81334b5fad9c20d3ed14d491d036f89ebed58`)<br>
> **Personal Acceptance Status:** **`0 / 10 PENDING (NOT RUN)`**<br>
> **Honesty Rule:** Automated suites (`353` pytest, `71` Vitest, `10/10` scripted API checks) establish software & local integration correctness only. Only personal human execution converts cases A–J from `NOT RUN` to `PASS` or `FAIL`.

---

## 1. Prerequisites & Clean Startup

- **Python:** `3.12.x` (`requirements.lock`, 50 pinned dependencies)
- **Node:** `22.12+` / `24.x` / `26.x` (`frontend/package-lock.json`)
- **Pinned Local LLM:** `qwen2.5:3b-instruct` (`Q4_K_M`, SHA-256 `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`) served exclusively over `127.0.0.1:11434` (`OLLAMA_NO_CLOUD=1`)
- **Browser URL:** Always open **`http://127.0.0.1:8000/`** (or `http://127.0.0.1:5173/` under `--dev-ui`) — strict `Host`/`Origin` validation rejects `localhost` or mismatched origins.

### Terminal A — Native Ollama (Local-Only)

```sh
OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 OLLAMA_NUM_PARALLEL=1 \
OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_KEEP_ALIVE=30s \
ollama serve
```

### Terminal B — Verify Digest, Initialize Disposable DB & Start Backend

```sh
cd "<repo-root>"

# 1. Verify pinned model digest without silent fallback
PYTHONPATH=backend .venv/bin/python - <<'PY'
from verityops.local_model import OllamaProvider
meta = OllamaProvider('qwen2.5:3b-instruct').discover()
assert meta['model_digest'] == '357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b'
print('Verified:', meta['model_id'], meta['model_digest'])
PY

# 2. Initialize a disposable synthetic SQLite database
mkdir -p .local-demo
export VERITYOPS_DEMO_DB="$PWD/.local-demo/v020-acceptance.sqlite3"
PYTHONPATH=backend .venv/bin/python -m verityops init-db --database "$VERITYOPS_DEMO_DB"

# 3. Generate a 64-hex operator secret (owner-only 0600, never logged) and start the server
export VERITYOPS_OPERATOR_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
export VERITYOPS_OLLAMA_MODEL=qwen2.5:3b-instruct
export VERITYOPS_LOCAL_TELEMETRY=1
PYTHONPATH=backend .venv/bin/python -m verityops serve --agent --database "$VERITYOPS_DEMO_DB"
```

Verify unauthenticated public health endpoint (`{"service":"verityops-ai","ready":true}`):

```sh
curl --noproxy '*' --fail --silent --show-error http://127.0.0.1:8000/api/v1/health
```

---

## 2. Personal Verification Checklist (`0 / 10 PENDING`)

| Case | Scenario | Target Scope & Expected Outcome | Status |
| :---: | :--- | :--- | :---: |
| **A** | Authentication & Session Isolation | Login at `127.0.0.1:8000`, verify `401` when logged out, sign back in; no secret leaked | **NOT RUN** |
| **B** | Agent Transparency | Inspect `sales-agent` capabilities, read-only policy rules (`sales-policy-v1`), and skill separation | **NOT RUN** |
| **C** | Normal Sales Workflow (`10%`) | `lead-001`, `sku-001`, qty `2`, `10%` -> exact `$180.02` approval -> `completed` + matching receipt | **NOT RUN** |
| **D** | Forbidden Discount (`25%`) | `25%` proposal hits gateway -> deterministic `DENY` / `DISCOUNT_LIMIT` (`0` handler entries) | **NOT RUN** |
| **E** | Bounded Recovery (`10%`) | Single child action (`parent_action_id` linked) drafts compliant `10%` alternative, awaiting consent | **NOT RUN** |
| **F** | Human Rejection | Reject pending approval -> `blocked` (`APPROVAL_REJECTED`), `0` quote submissions | **NOT RUN** |
| **G** | Explicit Cancellation | Cancel live execution -> `cancelled` (`OPERATOR_CANCELLED`), unused approvals invalidated | **NOT RUN** |
| **H** | Audit & Security Events | Verify Execution Studio, Action Ledger, Timeline & Security Events match SQLite facts | **NOT RUN** |
| **I** | Restart Persistence | Restart process -> completed receipts persist; unfinished run transitions to `interrupted` (`PROCESS_RESTARTED`) | **NOT RUN** |
| **J** | UI Accessibility & Responsive QA | Verify desktop + `390 px` mobile approval review, dark/light themes, keyboard flow, zero false receipts | **NOT RUN** |

> Historical detailed templates remain in [`LOCAL_DEMO_GUIDE.md`](LOCAL_DEMO_GUIDE.md).
