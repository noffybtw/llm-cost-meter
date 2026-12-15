"""OpenAI Responses (`"object": "response"`) and Chat Completions (`"object": "chat.completion"`).

Shapes read from the official reference (2026-12-15):
- Responses: https://developers.openai.com/api/reference/resources/responses/methods/create
  usage = {input_tokens, input_tokens_details: {cached_tokens, cache_write_tokens},
  output_tokens, output_tokens_details: {reasoning_tokens}, total_tokens}; `created_at` in seconds.
- Chat: https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create
  usage = {prompt_tokens, completion_tokens, total_tokens,
  prompt_tokens_details: {cached_tokens, cache_write_tokens, ...}}; `created` in seconds.
The caching guide (https://developers.openai.com/api/docs/guides/prompt-caching) says input
tokens are billed at the uncached, cached or cache-write rate: cached and cache-write tokens are
INSIDE input_tokens / prompt_tokens, so they are subtracted once here, never charged twice.
Reasoning tokens are part of output_tokens and are not added again. The usage block does not say
whether a write used the 30-minute or the 12-hour lifetime: all writes get the 30-minute rate.
"""

from __future__ import annotations

from ..records import Record, Usage
from .common import count, day_of, text_of

RESPONSES = "openai-responses"
CHAT = "openai-chat"


def matches(obj: dict) -> str | None:
    usage = obj.get("usage")
    if not isinstance(usage, dict):
        return None
    if obj.get("object") == "response":
        return RESPONSES
    if obj.get("object") == "chat.completion":
        return CHAT
    return None


def parse(obj: dict, source: str, shape: str) -> Record:
    usage = obj["usage"]
    if shape == RESPONSES:
        total_in, out = count(usage, "input_tokens"), count(usage, "output_tokens")
        details = usage.get("input_tokens_details")
    else:
        total_in, out = count(usage, "prompt_tokens"), count(usage, "completion_tokens")
        details = usage.get("prompt_tokens_details")
    details = details if isinstance(details, dict) else {}
    cached = count(details, "cached_tokens")
    written = count(details, "cache_write_tokens")
    notes: list[str] = []
    inconsistent = cached + written > total_in
    if inconsistent:
        notes.append(
            f"cached ({cached}) + cache_write ({written}) exceed input ({total_in}); "
            "uncached input set to 0"
        )
    tier = obj.get("service_tier")
    if tier not in (None, "auto", "default"):
        notes.append(f"service_tier={tier}: priced at standard rates")
    return Record(
        source=source,
        shape=shape,
        model=text_of(obj, "model"),
        day=day_of(obj),
        project=text_of(obj, "project"),
        usage=Usage(
            input=max(0, total_in - cached - written),
            output=out,
            cache_write=written,
            cache_read=cached,
        ),
        notes=tuple(notes),
        inconsistent=inconsistent,
    )
