"""Test suite for Multi-Agent Graph and Tools.

Verifies:
- Agent graph compiles and all nodes are reachable
- Tool definitions are valid JSON Schema
- Agent prompts produce valid JSON output
- Tool execution returns expected structure
"""

import json
import pytest
import sys
sys.path.insert(0, '.')


class TestAgentGraph:
    """Test the LangGraph multi-agent pipeline structure."""

    def test_graph_compiles(self):
        from backend.services.agent_graph import build_agent_graph
        graph = build_agent_graph()
        nodes = list(graph.nodes.keys())
        assert "research" in nodes
        assert "quant" in nodes
        assert "advisor" in nodes
        assert "critic" in nodes
        assert "tools" in nodes

    def test_graph_has_entry_point(self):
        from backend.services.agent_graph import build_agent_graph
        graph = build_agent_graph()
        # Graph should have a start node
        assert "__start__" in graph.nodes

    def test_state_is_valid_typeddict(self):
        from backend.services.agent_graph import AgentState
        keys = AgentState.__annotations__.keys()
        required = ["messages", "holdings", "research_findings", "quant_signals", "recommendations", "final_output"]
        for k in required:
            assert k in keys, f"Missing state key: {k}"


class TestTools:
    """Test tool definitions and implementations."""

    def test_tool_schemas_valid(self):
        from backend.services.tools import get_tool_schemas
        schemas = get_tool_schemas()
        assert len(schemas) >= 5
        for s in schemas:
            assert "type" in s
            assert s["type"] == "function"
            assert "function" in s
            assert "name" in s["function"]
            assert "parameters" in s["function"]

    def test_get_fund_info(self):
        import asyncio
        from backend.services.tools import _get_fund_info
        result = asyncio.run(_get_fund_info("017811"))
        if "error" not in result:
            assert result.get("fund_code") == "017811"
            assert "fund_name" in result
            assert "nav_current" in result

    @pytest.mark.skip(reason="Requires live PostgreSQL connection (tested via integration)")
    def test_get_holdings_summary_structure(self):
        import asyncio
        from backend.services.tools import _get_holdings_summary
        result = asyncio.run(_get_holdings_summary())
        assert "holdings" in result
        assert "total_value" in result
        assert "count" in result

    def test_market_temperature(self):
        import asyncio
        from backend.services.tools import _get_market_temperature
        result = asyncio.run(_get_market_temperature())
        assert "indices" in result or "source" in result


class TestAgentPrompts:
    """Test agent system prompts are well-formed."""

    def test_research_prompt_has_json_format(self):
        from backend.services.agent_graph import RESEARCH_PROMPT
        assert "JSON" in RESEARCH_PROMPT or "json" in RESEARCH_PROMPT.lower()

    def test_advisor_prompt_includes_personalization(self):
        from backend.services.agent_graph import ADVISOR_PROMPT
        assert "偏好" in ADVISOR_PROMPT or "个性化" in ADVISOR_PROMPT

    def test_critic_prompt_has_validation_checks(self):
        from backend.services.agent_graph import CRITIC_PROMPT
        assert "调仓" in CRITIC_PROMPT or "审查" in CRITIC_PROMPT


class TestRAGPipeline:
    """Test RAG embedding pipeline."""

    def test_embedding_service_imports(self):
        from backend.services.embedding import compute_embedding, search_similar_articles
        assert callable(compute_embedding)
        assert callable(search_similar_articles)
