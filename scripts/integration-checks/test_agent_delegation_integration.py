"""
Integration tests for the agent delegation system.

Covers:
    - ReAct agent delegation flow (end-to-end with mocks)
    - Delegation results returning to original agent
    - Delegation loop prevention
    - Timeout handling for delegations
    - DelegationHandler integration with ReAct agent

Hermetic: the decision model and the delegation handler are mocked.

Since B-99 the ReAct loop asks the decision model for each step with
``decision_agent.reason(query, user_content, system_content, call="react_step")``;
``user_content`` holds the user query and the reasoning so far (every THOUGHT,
ACTION and OBSERVATION), ``system_content`` the tool list. ``decide`` is only
the synthesis after the last step. The scripted model below follows that
contract, so each test drives the real loop, not its error path.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_agents.agent_tools import TOOL_DEFINITIONS
from ai_agents.calculator_tool import CalculatorTool
from ai_agents.delegation_handler import DelegationHandler
from ai_agents.rag_pipeline import RAGPipeline
from ai_agents.react_agent import (
    REACT_STEP_CALL,
    ReactAgent,
    StepType,
)
from ai_agents.tool_registry import ToolRegistry

DELEGATE_STEP = (
    "THOUGHT: I found financial data but need calculations.\n"
    "ACTION: delegate(analyst, Calculate total payments from this data)"
)


class ScriptedDecisionAgent:
    """A decision model that answers each ``reason`` call with the next scripted step.

    It records what the loop sent, so a test can check what the model saw. A step
    may be a callable taking the step's ``user_content``. ``decide`` is the
    synthesis after the last step; no test here should reach it.
    """

    def __init__(self, *steps):
        self._steps = list(steps)
        self.user_contents: list[str] = []
        self.system_prompts: list[str] = []
        self.calls: list[str] = []
        self.decide = MagicMock(side_effect=AssertionError("the loop never ended"))

    def reason(self, query, user_content, system_content, *, call):
        self.user_contents.append(user_content)
        self.system_prompts.append(system_content)
        self.calls.append(call)
        step = self._steps.pop(0) if self._steps else "THOUGHT: Done.\nFINAL_ANSWER: Done."
        return step(user_content) if callable(step) else step


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_retrieval_agent():
    agent = MagicMock()
    agent.fetch = AsyncMock(
        return_value={
            "query": "test",
            "data": "Revenue data: Q1 grew 15%, Q2 grew 12%.",
        }
    )
    return agent


@pytest.fixture
def mock_decision_agent():
    return ScriptedDecisionAgent(
        "THOUGHT: I have enough information.\nFINAL_ANSWER: Revenue grew 15% in Q1."
    )


@pytest.fixture
def tool_registry():
    registry = ToolRegistry()
    registry.register(CalculatorTool(), aliases=["calc", "calculator"])
    mock_parse = MagicMock()
    mock_parse.name = "parse_file"
    mock_parse.run = MagicMock(return_value="Extracted data")
    registry.register(mock_parse, aliases=["parse", "file_parse", "file"])
    return registry


@pytest.fixture
def mock_delegation_handler():
    handler = MagicMock(spec=DelegationHandler)
    handler.delegate = MagicMock(
        return_value={
            "status": "completed",
            "result": "Calculated total: $600",
            "agent_id": "agent-analyst",
            "delegation_id": "del-test-123",
        }
    )
    handler.get_history = MagicMock(return_value=[])
    handler.reset_chain = MagicMock()
    return handler


@pytest.fixture
def react_agent_with_delegation(
    mock_decision_agent, mock_retrieval_agent, tool_registry, mock_delegation_handler
):
    return ReactAgent(
        decision_agent=mock_decision_agent,
        retrieval_agent=mock_retrieval_agent,
        tool_registry=tool_registry,
        max_steps=5,
        timeout_seconds=10.0,
        delegation_handler=mock_delegation_handler,
    )


def _agent(decision_agent, retrieval_agent, tool_registry, handler=None):
    return ReactAgent(
        decision_agent=decision_agent,
        retrieval_agent=retrieval_agent,
        tool_registry=tool_registry,
        timeout_seconds=10.0,
        delegation_handler=handler,
    )


def _steps(result, step_type):
    return [s for s in result["history"]["steps"] if s["type"] == step_type.value]


# ---------------------------------------------------------------------------
# Test: Delegate tool is registered
# ---------------------------------------------------------------------------


class TestDelegateToolRegistration:
    def test_delegate_in_tool_descriptions(self):
        assert "delegate" in TOOL_DEFINITIONS

    def test_delegate_handler_registered(self, react_agent_with_delegation):
        assert "delegate" in react_agent_with_delegation._tool_handlers
        assert "delegate" in react_agent_with_delegation.tool_names()

    def test_delegate_in_system_prompt(self):
        assert "delegate" in TOOL_DEFINITIONS
        assert "agent type" in TOOL_DEFINITIONS["delegate"].lower()


# ---------------------------------------------------------------------------
# Test: Agent can delegate to another agent type
# ---------------------------------------------------------------------------


class TestAgentDelegation:
    async def test_delegation_in_react_loop(
        self, mock_retrieval_agent, tool_registry, mock_delegation_handler
    ):
        """Full ReAct loop: agent delegates then produces final answer."""
        model = ScriptedDecisionAgent(
            DELEGATE_STEP,
            "THOUGHT: I now have the calculation result.\n"
            "FINAL_ANSWER: The total payments amount to $600.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, mock_delegation_handler)

        result = await agent.run("What are the total payments?")

        assert result["answer"].startswith("The total payments amount to $600.")
        mock_delegation_handler.delegate.assert_called_once()
        to_agent_type, request = mock_delegation_handler.delegate.call_args.args[:2]
        assert to_agent_type == "analyst"
        assert request == "Calculate total payments from this data"
        # THOUGHT, ACTION, OBSERVATION, then the final THOUGHT.
        assert [s["type"] for s in result["history"]["steps"]] == [
            "THOUGHT",
            "ACTION",
            "OBSERVATION",
            "THOUGHT",
        ]
        # Each step is one react_step call, and the model is told it may delegate.
        assert model.calls == [REACT_STEP_CALL, REACT_STEP_CALL]
        assert "delegate(to_agent_type, request)" in model.system_prompts[0]
        model.decide.assert_not_called()

    async def test_delegation_result_used_in_reasoning(
        self, mock_retrieval_agent, tool_registry, mock_delegation_handler
    ):
        """Delegation result is incorporated into the reasoning trace."""

        def answer_from_the_trace(user_content):
            assert "OBSERVATION: Calculated total: $600" in user_content
            return (
                "THOUGHT: The analyst provided the result.\n"
                "FINAL_ANSWER: Payment analysis shows a total of $600."
            )

        model = ScriptedDecisionAgent(
            "THOUGHT: I need expert analysis.\nACTION: delegate(analyst, Analyze payment trends)",
            answer_from_the_trace,
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, mock_delegation_handler)

        result = await agent.run("Analyze payments")

        assert "Payment analysis shows a total of $600." in result["answer"]
        assert result["sources"] == ["delegation:analyst"]
        # The delegation is cited, since the model cited nothing itself.
        assert "[1] delegation:analyst" in result["answer"]
        assert len(model.user_contents) == 2


# ---------------------------------------------------------------------------
# Test: Delegation results return to original agent
# ---------------------------------------------------------------------------


class TestDelegationResults:
    async def test_delegation_result_in_history(
        self, mock_retrieval_agent, tool_registry, mock_delegation_handler
    ):
        model = ScriptedDecisionAgent(
            "THOUGHT: Delegate.\nACTION: delegate(analyst, Calculate)",
            "THOUGHT: Done.\nFINAL_ANSWER: Result received.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, mock_delegation_handler)

        result = await agent.run("Test delegation")

        observations = _steps(result, StepType.OBSERVATION)
        assert len(observations) == 1
        assert observations[0]["content"] == "Calculated total: $600"
        assert observations[0]["tool_name"] == "delegate"
        assert observations[0]["source"] == "delegation:analyst"


# ---------------------------------------------------------------------------
# Test: Delegation loops prevented
# ---------------------------------------------------------------------------


class TestDelegationLoopPrevention:
    async def test_delegation_fails_when_handler_reports_depth_limit(
        self, mock_retrieval_agent, tool_registry
    ):
        handler = MagicMock(spec=DelegationHandler)
        handler.delegate = MagicMock(
            return_value={
                "status": "error",
                "error": "Maximum delegation depth (5) reached.",
            }
        )
        model = ScriptedDecisionAgent(
            "THOUGHT: Delegate.\nACTION: delegate(analyst, Task)",
            "THOUGHT: Delegation failed.\nFINAL_ANSWER: Unable to delegate.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, handler)

        result = await agent.run("Deep delegation")

        observations = _steps(result, StepType.OBSERVATION)
        assert [s["content"] for s in observations] == [
            "[Delegation failed] Maximum delegation depth (5) reached."
        ]
        # The model saw the refusal before it answered.
        assert "[Delegation failed] Maximum delegation depth" in model.user_contents[1]
        assert result["answer"].startswith("Unable to delegate.")
        handler.delegate.assert_called_once()


# ---------------------------------------------------------------------------
# Test: Timeout handling for delegations
# ---------------------------------------------------------------------------


class TestDelegationTimeout:
    async def test_delegation_timeout_handled(self, mock_retrieval_agent, tool_registry):
        handler = MagicMock(spec=DelegationHandler)
        handler.delegate = MagicMock(
            return_value={
                "status": "timeout",
                "error": "Delegation timed out after 30s",
            }
        )
        model = ScriptedDecisionAgent(
            "THOUGHT: Delegate.\nACTION: delegate(analyst, Slow task)",
            "THOUGHT: Delegation timed out. I'll answer directly.\nFINAL_ANSWER: Fallback answer.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, handler)

        result = await agent.run("Task with timeout")

        assert result["answer"].startswith("Fallback answer.")
        observations = _steps(result, StepType.OBSERVATION)
        assert observations[0]["content"] == "[Delegation failed] Delegation timed out after 30s"
        assert "Delegation timed out after 30s" in model.user_contents[1]


# ---------------------------------------------------------------------------
# Test: Delegation without handler configured
# ---------------------------------------------------------------------------


class TestDelegationWithoutHandler:
    async def test_delegate_without_handler(self, mock_retrieval_agent, tool_registry):
        """When no delegation handler is set, delegate action returns an error."""
        model = ScriptedDecisionAgent(
            "THOUGHT: Delegate.\nACTION: delegate(analyst, Task)",
            "THOUGHT: Can't delegate.\nFINAL_ANSWER: No delegation available.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry)

        result = await agent.run("Try to delegate")

        observations = _steps(result, StepType.OBSERVATION)
        assert len(observations) == 1
        assert "not available" in observations[0]["content"].lower()
        # No handler, no source to cite.
        assert result["sources"] == []
        assert result["answer"] == "No delegation available."


# ---------------------------------------------------------------------------
# Test: Context chain propagated through delegation
# ---------------------------------------------------------------------------


class TestDelegationContextPropagation:
    async def test_incoming_context_forwarded_to_handler(
        self, mock_retrieval_agent, tool_registry, mock_delegation_handler
    ):
        """When _incoming_delegation_context is set, it is passed through to
        the delegation handler so the next agent receives all prior context."""
        model = ScriptedDecisionAgent(
            "THOUGHT: Delegate.\nACTION: delegate(analyst, Crunch numbers)",
            "THOUGHT: Done.\nFINAL_ANSWER: Result.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, mock_delegation_handler)

        prior_ctx = [
            {"agent_id": "agent-1", "request": "Search data", "data": {"q": "x"}},
            {"agent_id": "agent-2", "request": "Filter data", "data": {}},
        ]
        agent._incoming_delegation_context = prior_ctx

        await agent.run("Do analysis")

        mock_delegation_handler.delegate.assert_called_once_with(
            "analyst", "Crunch numbers", None, "", prior_ctx
        )

    async def test_no_context_when_not_set(
        self, mock_retrieval_agent, tool_registry, mock_delegation_handler
    ):
        """When _incoming_delegation_context is None, handler receives None."""
        model = ScriptedDecisionAgent(
            "THOUGHT: Delegate.\nACTION: delegate(analyst, Task)",
            "THOUGHT: Done.\nFINAL_ANSWER: Result.",
        )
        agent = _agent(model, mock_retrieval_agent, tool_registry, mock_delegation_handler)

        await agent.run("Simple delegation")

        mock_delegation_handler.delegate.assert_called_once_with("analyst", "Task", None, "", None)


# ---------------------------------------------------------------------------
# Test: RAGPipeline integration with delegation
# ---------------------------------------------------------------------------


class TestRAGPipelineDelegation:
    async def test_pipeline_react_mode_with_delegation(
        self, mock_retrieval_agent, tool_registry, mock_delegation_handler
    ):
        """RAGPipeline in react mode supports delegation via the ReactAgent."""
        model = ScriptedDecisionAgent(
            DELEGATE_STEP,
            "THOUGHT: I have enough information.\nFINAL_ANSWER: Answer with delegation support.",
        )
        pipeline = RAGPipeline(
            retrieval_agent=mock_retrieval_agent,
            decision_agent=model,
            tool_registry=tool_registry,
        )

        # Inject delegation handler into the react agent
        pipeline.react_agent.delegation_handler = mock_delegation_handler

        task = {
            "task_id": "test-del-001",
            "query": "Test delegation pipeline",
            "mode": "react",
        }
        result = await pipeline.process_task(task)

        assert result["status"] == "completed"
        assert result["task_id"] == "test-del-001"
        assert result["response"].startswith("Answer with delegation support.")
        assert result["sources"] == ["delegation:analyst"]
        mock_delegation_handler.delegate.assert_called_once()
        steps = result["reasoning_history"]["steps"]
        assert any(
            s["type"] == "OBSERVATION" and s["content"] == "Calculated total: $600" for s in steps
        )
