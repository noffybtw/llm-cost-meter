# Results
Every number in README.md comes from a row below. Raw output of each run is in results/<run-id>/.

| ID | Metric | Value | Unit | Command | Date (UTC) | Environment | Commit | Raw |
|----|--------|-------|------|---------|------------|-------------|--------|-----|
| R1 | tests passed | 60 | tests | `pytest -p no:cacheprovider` | 2026-12-15 | E1 | cccfea0 | results/20261215-tests/pytest.txt |
| R2 | demo total cost of the synthetic samples | 0.153341 | USD | `python -m llm_cost_meter demo --out results/20261215-demo` | 2026-12-15 | E1 | cccfea0 | results/20261215-demo/cost.csv |
| R3 | demo unpriced records in the synthetic samples | 1 | records | `python -m llm_cost_meter demo --out results/20261215-demo` | 2026-12-15 | E1 | cccfea0 | results/20261215-demo/cost.csv |
| R4 | tests passed | 86 | tests | `pytest -p no:cacheprovider` | 2026-12-15 | E1 | 08d8b0e | results/20261215-tests-2/pytest.txt |
| R5 | demo total cost of the synthetic samples | 0.177706 | USD | `python -m llm_cost_meter demo --out results/20261215-demo-2` | 2026-12-15 | E1 | 2168f05 | results/20261215-demo-2/cost.csv |
| R6 | demo unpriced records in the synthetic samples | 1 | records | `python -m llm_cost_meter demo --out results/20261215-demo-2` | 2026-12-15 | E1 | 2168f05 | results/20261215-demo-2/cost.csv |

## Environments
E1: Linux x86_64, 6 vCPU, 11 GB RAM, Python 3.12.3, deps from requirements.lock; no LLM call, no network

## Live-call budget
Cap for this repo: 0 calls. Used: 0 (run ids: none). Provider: none - this repo makes no LLM call.
Calls that failed or were retried count toward the cap.
