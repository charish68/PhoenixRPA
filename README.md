# PhoenixRPA

[![tests](https://github.com/charish68/PhoenixRPA/actions/workflows/tests.yml/badge.svg)](https://github.com/charish68/PhoenixRPA/actions/workflows/tests.yml)

Browser automation that repairs itself when a website changes.

![A form is filled in, the site is redesigned, and the same workflow still works](docs/demo.gif)

Most browser bots stop when a developer renames a button. PhoenixRPA looks for the element that was renamed, checks it, finishes the step and saves the new selector for next time. If it isn't sure, it stops instead of clicking the wrong thing.

*Recorded from a real run with `scripts/record_demo.py`.*

## How healing works

```mermaid
flowchart LR
    A[Step fails] --> B{Name match?}
    B -- clear match --> E[Retry the step]
    B -- none or unclear --> C[Ask an LLM]
    C --> D{Matches exactly<br/>one element?}
    D -- yes --> E
    D -- no --> F[Stop and report]
    E -- works --> G[Save new selector]
    E -- fails --> F
```

1. **Name match.** Names are compared word by word across `id`, `name`, `data-testid`, `aria-label`, `placeholder`, labels and button text. `#firstName` matches `first_name`, but `#pay` does not match `payLater`. No AI is used.
2. **LLM.** If that finds nothing, a Groq or OpenAI-compatible model sees the page's controls and suggests a selector. Typed values are not sent.
3. **Check.** An AI suggestion is used only if it matches exactly one element.

## Results

Name matching alone, in real Chromium, with no LLM:

| Case set | Version | Correct | Missed | Wrong element |
| --- | --- | --- | --- | --- |
| Development (30) | Before | 21 | 6 | 3 |
| Development (30) | **Now** | **28** | **2** | **0** |
| Holdout (20) | Before | 9 | 5 | 6 |
| Holdout (20) | **Now** | **16** | **3** | **1** |

"Correct" includes refusing to heal when the element is really gone. The holdout cases were written before the new matcher was run on them and were not used to tune it. Both sets are small, hand-written pages, so they show progress between versions and not accuracy on live websites. The LLM step has not been benchmarked yet.

```bash
uv run python benchmarks/run_healing.py
uv run python benchmarks/run_healing.py benchmarks/healing_cases_holdout.json
```

## Run it

Needs Python 3.12+, [uv](https://docs.astral.sh/uv/) and Docker (for PostgreSQL).

```bash
git clone https://github.com/charish68/PhoenixRPA.git
cd PhoenixRPA
uv sync
uv run playwright install chromium

docker run -d --name phoenix-db -p 5432:5432 -e POSTGRES_USER=phoenix -e POSTGRES_PASSWORD=phoenix -e POSTGRES_DB=phoenixrpa postgres:16
cp .env.example .env
uv run alembic upgrade head
uv run uvicorn phoenixrpa.main:app
```

Open http://127.0.0.1:8000/docs for the API.

**Try a heal.** Serve the test page in a second terminal:

```bash
python -m http.server 8090 -d healing-testsite
```

Then, in `/docs`:

1. `POST /jobs/` with `{"name": "demo", "target_site": "http://localhost:8090"}`
2. `POST /jobs/1/steps/` with a selector that no longer exists:
   ```json
   [{"step_order": 1, "action": "fill", "selector": "#userEmail", "value": "test@example.com", "timeout": 2000}]
   ```
3. `POST /execute/1`
4. `GET /jobs/1/healing-stats`

To use the LLM step, set `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` and `LLM_BASE_URL` in `.env`.

## What else it does

- Workflows with `if` / `else` branches, variables, waits, retries and data extraction
- A log for every step, with a screenshot on failure and healing details
- A Chrome extension that records clicks and typing
- PostgreSQL storage with Alembic migrations

## Code map

| Path | What is there |
| --- | --- |
| `src/phoenixrpa/healing/` | Name matching and the healing flow |
| `src/phoenixrpa/agents/` | LLM providers and the healing prompt |
| `src/phoenixrpa/workflow/` | Runs steps, branches and variables |
| `src/phoenixrpa/api/` | FastAPI routes |
| `extension/` | Chrome recorder |
| `benchmarks/` | Healing cases and the script that scores them |

## Limits

- Healing looks at inputs, text areas, selects, buttons and links only.
- It can pick a more specific field with a similar name: with `#email` gone, it may choose `managerEmail`.
- The API has no login. Don't expose it to the internet.
