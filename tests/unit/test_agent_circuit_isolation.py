"""AGENT-01: a failing specialist must not disable the other agents."""

from unittest.mock import AsyncMock, patch

import pytest
from tenacity import wait_none

from src.agents.base import BaseAgent
from src.agents.payment import PaymentAgent
from src.agents.pricing import PricingAgent
from src.agents.support import SupportAgent


@pytest.fixture
def specialists():
    with (
        patch("src.agents.base.get_llm_client", side_effect=lambda: AsyncMock()),
        patch("src.agents.base.get_rag_pipeline"),
        patch("src.agents.pricing.get_postgres_client"),
        patch("src.agents.support.get_postgres_client"),
        patch("src.agents.support.get_pg_store"),
        patch.object(BaseAgent._call_llm.retry, "wait", wait_none()),
        patch.object(BaseAgent._call_llm_structured.retry, "wait", wait_none()),
    ):
        yield PricingAgent(), PaymentAgent(), SupportAgent()


@pytest.mark.parametrize(
    ("failure_method", "blocked_method", "provider_method"),
    [
        ("_call_llm", "_call_llm_structured", "create_message"),
        ("_call_llm_structured", "_call_llm", "create_structured_output"),
    ],
)
@pytest.mark.asyncio
async def test_five_pricing_timeouts_open_only_pricing(
    specialists, failure_method, blocked_method, provider_method,
):
    pricing, payment, support = specialists
    messages = [{"role": "user", "content": "test"}]
    failing_call = getattr(pricing.llm_client, provider_method)
    failing_call.side_effect = TimeoutError("simulated provider timeout")

    # Each invocation retries up to three times, but the sixth provider call
    # is prevented by the circuit after exactly five failures.
    failing_method = getattr(pricing, failure_method)
    with pytest.raises(TimeoutError):
        await failing_method(messages)
    assert not pricing._llm_circuit_breaker.is_open
    with pytest.raises(ConnectionError, match="circuit breaker is open"):
        await failing_method(messages)
    assert failing_call.await_count == 5
    assert pricing._llm_circuit_breaker.is_open

    # Both call paths share the owning specialist's breaker.
    blocked_provider = (
        pricing.llm_client.create_structured_output
        if blocked_method == "_call_llm_structured"
        else pricing.llm_client.create_message
    )
    with pytest.raises(ConnectionError, match="circuit breaker is open"):
        await getattr(pricing, blocked_method)(messages)
    blocked_provider.assert_not_awaited()

    payment.llm_client.create_message.return_value = {"content": "payment healthy"}
    support.llm_client.create_structured_output.return_value = {"intent": "support"}
    assert await payment._call_llm(messages) == {"content": "payment healthy"}
    assert await support._call_llm_structured(messages) == {"intent": "support"}
    assert not payment._llm_circuit_breaker.is_open
    assert not support._llm_circuit_breaker.is_open
    assert pricing._llm_circuit_breaker.is_open
