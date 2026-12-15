# Bad samples

Deliberately broken inputs; each one must make a named test fail if the code accepts it.

| File | Must be caught by |
|---|---|
| readme_unmarked_metric.md | tests/unit/test_check_results.py::test_bad_sample_unmarked_metric_fails |
| readme_wrong_value.md | tests/unit/test_check_results.py::test_bad_sample_wrong_value_fails |
| readme_missing_row.md | tests/unit/test_check_results.py::test_bad_sample_number_missing_from_results_fails |
| readme_unbacked_numbers.md | tests/unit/test_check_results.py::test_bad_sample_unbacked_numbers_fail |
| unpriced_model.jsonl | tests/unit/test_cli.py::test_bad_sample_unpriced_model_is_listed_and_strict_exits_1 |
| cache_anthropic.json, cache_claude_cli.json, cache_openai_responses.json, cache_openai_chat.json | tests/contract/test_cache_per_shape.py::test_bad_sample_cached_tokens_charged_once |
| truncated_last_line.jsonl | tests/unit/test_parsers.py::test_bad_sample_truncated_last_line_is_skipped_and_the_rest_add_up |
| corrupt_middle_line.jsonl | tests/unit/test_parsers.py::test_bad_sample_corrupt_middle_line_is_skipped_and_fails_strict |
| openai_cached_exceeds_input.json | tests/contract/test_cache_per_shape.py::test_bad_sample_openai_cached_over_input_never_goes_negative |
