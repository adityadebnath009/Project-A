from __future__ import annotations

from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
)


def build_agent_card(public_base_url: str) -> AgentCard:
    """Build the public A2A Agent Card for the Code Review Agent."""
    base = public_base_url.rstrip("/")

    skill = AgentSkill(
        id="code-review",
        name="Code Review",
        description=(
            "Reviews GitHub pull requests for logic bugs, incorrect conditions, "
            "edge cases, exception handling, regressions, and maintainability. "
            "Uses the shared GitHub MCP server for additional repository context."
        ),
        tags=["code-review", "logic", "bugs", "edge-cases", "maintainability"],
        examples=[
            '{"owner": "pallets", "repo": "flask", "pr_number": 5660}',
        ],
        input_modes=["application/json", "text/plain"],
        output_modes=["application/json", "text/plain"],
    )

    return AgentCard(
        name="Code Review Agent",
        description=(
            "Specialist A2A agent that reviews public GitHub pull requests for "
            "functional correctness and maintainability (non-security scope)."
        ),
        version="0.1.0",
        supported_interfaces=[
            AgentInterface(
                url=f"{base}/a2a",
                protocol_binding="JSONRPC",
                protocol_version="1.0",
            )
        ],
        capabilities=AgentCapabilities(
            streaming=False,
            push_notifications=False,
        ),
        default_input_modes=["application/json", "text/plain"],
        default_output_modes=["application/json", "text/plain"],
        skills=[skill],
    )