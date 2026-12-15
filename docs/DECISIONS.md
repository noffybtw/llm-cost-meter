# Decisions

## Dependencies
- Runtime: none (standard library only).
- Dev: `hypothesis` - the card asks for property tests (cost is additive and never negative).

## Where the prices come from
`src/llm_cost_meter/prices.toml` was produced from the two public pricing pages
(https://platform.claude.com/docs/en/about-claude/pricing and
https://developers.openai.com/api/docs/pricing), fetched once and parsed by a script, so no rate
was typed by hand. Anthropic: the first table of the page (input, output, short and long cache
writes, cache hits), model ids from the page's own row keys. OpenAI: the "Flagship models" table,
Standard tier, short context. Rows not on those tables are not in the file and show as unpriced.

## Log line format
A log line is the object the provider returned, plus optional keys added by whoever writes the
log: `ts` (ISO 8601 or Unix seconds) and `project`. No wrapper object, so an existing log of raw
responses works as is. A line whose `ts`, `model` or `project` cannot be read (a timestamp in
milliseconds, a model that is not a string) is skipped with a warning and fails `--strict`.
A file named twice on the command line, or reached twice through a folder, is read once.

## Claude Code CLI envelope
A successful envelope names its models: `modelUsage` is keyed by model id, and each entry has
its own token counters (5-minute and 1-hour cache writes apart) and its own `costUSD`, whose sum
is `total_cost_usd`. What it lacks is the time, so the logger has to add `ts`. Each `modelUsage`
entry becomes one record, priced at that model's rate, so a side model's tokens are never priced
at the main model's rate. A `model` key added by the logger is used only when `modelUsage` is
empty (a failed call); when it names a model that is not in `modelUsage`, the record says so.
`usage.iterations` holds one entry per API request; when the entries add up to the record, the
long-prompt tier is decided per request, as the pricing page says. Iterations do not name their
model, so they break a record down only in a one-model call. A record of several requests with
no usable breakdown is priced at short rates; when its summed prompt is over a long-prompt
threshold, that is a caveat.

## Zero-token records
A record with no tokens at all (for example a CLI call that failed on authentication) costs zero
at any price, so it is priced at zero even when its model is unknown. It still counts as a record
and, when `is_error` is true, as an error.

## Strict mode
`--strict` fails on: an unpriced record, any record priced with a caveat (a usage block that
contradicts itself; a fast mode, service tier or data residency that is not applied; cache writes
of unknown lifetime; a row of another snapshot; a long-prompt tier that cannot be decided), and a
line that is not JSON, not a known shape or not readable. Each caveat means the total may be
wrong, usually too low. A truncated last line does not fail it: that is what a log looks like
while its writer is still running, and the lines before it are complete.

## Cache writes and their split
When an Anthropic or CLI usage block gives the 5-minute / 1-hour split, the split is priced. A
split without its total, or with a smaller total, is kept as it is (the total is flagged when it
is present): a missing total never makes the writes free. Writes without a split are priced at
the 5-minute rate with a caveat.

## Reported cost column
`cost where reported` is the computed cost of only the records that carry a reported cost, so it
sits next to `reported USD` like with like; it is empty when one of those records is unpriced.
