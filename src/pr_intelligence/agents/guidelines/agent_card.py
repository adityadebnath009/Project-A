from __future__ import annotations

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill


def build_agent_card(public_base_url: str) -> AgentCard:
    base = public_base_url.rstrip("/")

    skill = AgentSkill(
        id="guidelines-check",
        name="Contribution Guidelines Check",
        description=(
             "Checks public GitHub pull requests against the repository's own "
            "CONTRIBUTING guide fetched from the base branch via the shared "
            "GitHub MCP server. Verifies every rule quote deterministically."
        ),
        tags=["guidelines", "contributing", "policy", "checklist"],
         examples=[
            '{"owner": "pallets", "repo": "flask", "pr_number": 5660}',
        ],
        input_modes=["application/json", "text/plain"],
        output_modes=["application/json", "text/plain"],
    )
    return AgentCard(
        name="Guidelines Agent",
        description=(
        "Specialist A2A agent that checks public GitHub pull requests against "
        "repository contribution guidelines (no merge/approval verdict)."
        ),
        version="0.1.0",
        default_input_modes=["application/json", "text/plain"],
        default_output_modes=["application/json", "text/plain"],
        capabilities=AgentCapabilities(streaming=False, extended_agent_card=False),
        supported_interfaces=[
            AgentInterface(
                protocol_binding="JSONRPC",
                url=f"{base}/a2a",
                protocol_version="1.0",
            )
        ],
        skills=[skill],
    )