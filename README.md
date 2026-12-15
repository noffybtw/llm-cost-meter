# llm-cost-meter - one command turns LLM usage logs into cost per model, day and project

![demo](docs/demo.svg)

## What it does
Teams that call Claude and OpenAI models from scripts, agents and the Claude Code CLI end up with
usage logs but no clear bill per model, per day or per project.
Point it at JSONL logs (Claude Code CLI results, Anthropic Messages and OpenAI Responses or Chat
Completions responses); it prints a cost table and writes an SVG chart and a CSV, using a dated
price table where every row names the pricing page it was read from.

## Architecture
```mermaid
flowchart LR
  L[usage logs JSONL] --> P[parsers per log shape]
  P --> N[normalised records: model, tokens by kind, day, project]
  PR[prices.toml: rate, source_url, retrieved] --> C[cost calc, Decimal]
  N --> C --> A[aggregate: model / day / project]
  A --> T[table] & S[SVG chart] & V[CSV]
  C --> U[unknown model -> listed as unpriced, never priced as zero]
```
Each parser turns one provider shape into the same record: uncached input, output, cache writes
(short and long lifetime) and cache reads, so no token is counted under two kinds. The cost step
multiplies by the rates in [prices.toml](src/llm_cost_meter/prices.toml) with `Decimal`; the
aggregate step only adds. No LLM is called anywhere: the tool reads logs and a local file, offline.

## Key decisions
| Decision | Options considered | Why this one | Trade-off |
|---|---|---|---|
| A model without a price row is listed as unpriced; `--strict` makes that a non-zero exit | price it as zero; guess from the model family | a silent zero or a guessed rate makes the total look complete when it is not | a new model needs a row in prices.toml before its cost shows |
| Cache rule per log shape | one rule for all shapes | OpenAI counts cached and cache-write tokens inside input tokens, Anthropic does not; one rule would double-charge one of them | each parser carries its own rule, so each has its own fixture test |
| Prices in a dated TOML file, read from the pricing pages by hand-run extraction | hard-coded constants; fetch prices at run time | offline and reviewable; each row has `source_url` and `retrieved` | the table goes stale; rows must be re-read from the pages |
| `Decimal` for all money | float | sums are exact, so additivity can be tested with equality | slower than float, which does not matter at log sizes |
| Day taken from the record (`ts`, else the provider's creation time) | file modification time | one long-running log would put a week of cost on one day | a record with no time goes to "(no date)" |
| Claude Code CLI: one record per `modelUsage` entry, its `costUSD` shown next to the computed cost of the same records | trust a model key added by the logger; replace the computed cost with the CLI's; ignore it | a call can use more than one model and the envelope names each one with its own tokens and cost; comparing the same records makes a gap visible | three cost columns to read |
| SVG chart written by hand | matplotlib | no runtime dependency at all | one chart type (stacked bars per day) |

## How quality is checked
- Tests: unit, contract (one fixture per log shape) and hypothesis property tests, run with `pytest`; 60 tests passed [R1]
- Bad samples (tests/bad_samples/): a model missing from the price table must be listed and fail `--strict` (tests/unit/test_cli.py); cached tokens must be charged once under each shape's rule, one fixture per shape (tests/contract/test_cache_per_shape.py); a truncated last line is skipped with a warning and the rest still add up (tests/unit/test_parsers.py); also a corrupt line in the middle of a file, an OpenAI usage block whose cached tokens exceed its input, a timestamp in milliseconds and a `model` that is not a string (skipped with a warning, tests/unit/test_parsers.py)
- Money pinned: the whole price table is a literal in tests/unit/test_prices.py, and the demo CSV must equal the committed raw result byte for byte (tests/unit/test_cli.py)
- Properties (hypothesis): cost(a + b) = cost(a) + cost(b); cost is never negative; the total of two logs is the sum of their totals
- Eval: no eval: there is no model output to grade, the tool is arithmetic over logs
- Cost and latency: no live run; the demo over the synthetic samples comes to $0.177706 [R5] with 1 unpriced record [R6]
- CI: GitHub Actions, lint + tests, offline, no secrets

## Failure modes and limits
- Nothing here ran against a live API. The samples are synthetic, written by hand in the documented shapes.
- Claude Code CLI envelope: keys and types come from two live captures, a successful call and a failed one (authentication error); the sample and fixtures carry those keys with invented values. A successful envelope names its models in `modelUsage`: each entry becomes one record priced at that model's rate, and a logger `model` key that disagrees is listed as a caveat. Only the time is missing, so the logger has to add `ts` (and `project`). Only a one-turn, one-model call was seen live: whether `modelUsage` covers every model of a multi-model call, and whether `usage.iterations` always holds one entry per request, are **not verified**. A record of several requests is tiered per request from `usage.iterations`; without that breakdown, and with a summed prompt over a long-prompt threshold, it is priced at short rates and fails `--strict`. A failed call has an empty `modelUsage`; then `usage` and the logger's `model` key are read.
- Anthropic Messages, OpenAI Responses and OpenAI Chat Completions usage blocks are taken from the official API reference pages, **not verified** against a captured live response.
- `total_cost_usd` from the CLI is an API-equivalent figure; under a subscription it is not money paid. The CLI adds its own system prompt and may make side calls, so it can differ from the computed cost.
- Rates are standard tier only. Batch, flex, priority, fast mode and data residency are not applied. When the usage block says one of them was used (`inference_geo`, `service_tier`, `speed`), the record is listed under "Priced with a caveat" and fails `--strict`; when the block does not say (e.g. a batch result), the record is priced at standard rates without a warning.
- OpenAI usage does not say whether a cache write used the short or the long lifetime, so all OpenAI writes get the short-lifetime rate; long-lifetime writes are under-counted.
- OpenAI long-context rates were not read from the page: records above the threshold stored in `long_prompt_over` are unpriced. The page writes that threshold with a K suffix; it is stored as thousands, so if the page means multiples of 1024, records just above the stored value are unpriced where short rates would apply. Claude Haiku 5.5 long-prompt rates were read and are applied per request.
- A model id with a different `-YYYYMMDD` snapshot suffix is priced from the row of the same model without it; the record is listed under "Priced with a caveat" naming the row used, and fails `--strict`.
- docs/demo.svg was never opened in a renderer or a browser: it was checked as SVG text and as well-formed XML.
- Prices change. Every row carries the date it was read; nothing re-checks the pages.

## Run it
`pip install -e . && python -m llm_cost_meter demo` (offline, from the repo root: reads samples/, writes results/tmp/demo/cost.svg and cost.csv); `python -m llm_cost_meter report path/to/logs --strict` for your own logs

## Stack
- Python standard library only at runtime (tomllib, decimal, json, csv)
- pytest, pytest-socket, hypothesis, ruff - dev only (tests offline by force, property tests, lint and format)

## How this was built
Designed and reviewed by Yaroslav Kostyk; code written with Claude Code agents under review (see commit trailers).

## License
MIT
