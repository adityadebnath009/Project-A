from __future__ import annotations

from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill


def build_agent_card(public_base_url: str) -> AgentCard:
    base = public_base_url.rstrip("/")

    skill = AgentSkill(
            id="security-review",
            name="Security Review",
            description=(
                "Reviews GitHub pull requests for security vulnerabilities including "
                "injection flaws, authentication and authorization issues, exposed secrets, "
                "insecure input handling, unsafe deserialization, and unsafe configurations. "
                "Uses the shared GitHub MCP server for additional repository context."
            ),
            tags=["security", "appsec","auth","injection","secrets"],
            examples=[
                '{"owner": "pallets", "repo": "flask", "pr_number": 5660}',
            ],
            input_modes=["application/json", "text/plain"],
            output_modes=["application/json", "text/plain"],
        )

    return AgentCard(
    name='Security Agent',  
    description= ( "Specialist A2A agent that reviews public GitHub pull requests for "
    "application security vulnerabilities and unsafe patterns (security-only scope)."),
    version='0.1.0',
 
    default_input_modes=["application/json", "text/plain"],
    default_output_modes=["application/json", "text/plain"],
 
    capabilities=AgentCapabilities(streaming=False, extended_agent_card=False),
   
    supported_interfaces=[
        AgentInterface(
            protocol_binding='JSONRPC',
            url=f"{base}/a2a",
            protocol_version='1.0',
        )
    ],
 
    skills=[skill],
                       
    )

