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
log: `ts` (ISO 8601 or Unix seconds), `project`, and `model` for the Claude Code CLI envelope,
which does not carry one. No wrapper object, so an existing log of raw responses works as is.

## Zero-token records
A record with no tokens at all (for example a CLI call that failed on authentication) costs zero
at any price, so it is priced at zero even when its model is unknown. It still counts as a record
and, when `is_error` is true, as an error.

## Strict mode
`--strict` fails on: an unpriced record, a usage block that contradicts itself, a line that is
not JSON or not a known shape. A truncated last line does not fail it: that is what a log looks
like while its writer is still running, and the lines before it are complete.
