# Agent hardening progress — 2026-12-25

## Implementation brief

Source: `.planning/ROADMAP.md`, Phase 6, plan 1 (AGENT-01 in `.planning/REQUIREMENTS.md`).

> Replace the module-global LLM circuit breaker with a breaker per BaseAgent instance. Both text and structured calls must share that instance's breaker and preserve existing retry and recovery behavior. Verify with mocked provider calls that five consecutive pricing timeouts open only pricing, payment and support can still run, and the healthy agents do not reset the pricing breaker. Update existing tests that manipulate the obsolete singleton. Do not modify dependency settings, payment logic, deployment, or external systems. Run focused unit tests and lint locally before committing on a dedicated branch.

## Changes

- `src/agents/base.py`: Each of the 11 specialists inherits its own breaker, shared by text and structured calls.
- `tests/unit/test_agent_circuit_isolation.py`: Test both call paths, five failures, cross-path rejection, and isolation.
- Existing coverage and error tests updated to address the per-agent instance.

## Verification

The initial focused isolation and telemetry run passed 5/5. The expanded 68-test run revealed two pre-existing test setup failures: the tests constructed the newest Anthropic SDK (2.25.0) before substituting their provider mock, and this SDK rejects `httpx.Timeout` in favor of `httpx2`. The tests now patch the provider factory before construction; production SDK compatibility is still a separate follow-up. The final rerun passed all 68 focused tests (0 failures). Ruff passed all four changed Python files; `git diff --check` passed.

Verification command (isolated Python 3.12 environment, mock providers only):

```bash
python -m pytest -o addopts='' -p no:cacheprovider --capture=sys -q \
  tests/unit/test_agent_circuit_isolation.py \
  tests/unit/test_base_agent_telemetry.py \
  tests/unit/test_error_scenarios.py::TestLLMErrorScenarios \
  tests/unit/test_coverage_boost2.py::TestCircuitBreaker \
  tests/unit/test_coverage_boost2.py::TestLLMResponseCache \
  tests/unit/test_coverage_boost2.py::TestBaseAgentMethods \
  tests/unit/test_pricing_agent.py \
  tests/unit/test_support_agent.py \
  tests/unit/test_payment_agent.py
# Result: 68 passed in 19.50s
ruff check --no-cache src/agents/base.py tests/unit/test_agent_circuit_isolation.py \
  tests/unit/test_coverage_boost2.py tests/unit/test_error_scenarios.py
# Result: All checks passed!
```

AGENT-01 implementation is locally verified on this feature branch, not merged or deployed. The repository-wide coverage gate was not run.

## Remaining

- Phase 6 plans 2–5: validate vetting cache invalidation, bounded action history, building-level matching exclusions, and per-agent Prometheus/Grafana monitoring.
- Full regression and deployment validation are separate gates. No staging or production deployments, external service calls, or GitHub Actions execution are part of this change.
