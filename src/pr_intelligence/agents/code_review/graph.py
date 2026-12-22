from langchain_core.language_models.chat_models import BaseChatModel

from pr_intelligence.agents.code_review.prompt import (
    PLANNING_SYSTEM_PROMPT,
    REVIEW_SYSTEM_PROMPT,
)
from pr_intelligence.config import Settings, get_settings
from pr_intelligence.shared.llm import build_chat_model
from pr_intelligence.shared.mcp_client import GitHubMCPClient
from pr_intelligence.shared.review_graph import build_review_graph


def build_code_review_graph(settings: Settings | None = None,
                            model: BaseChatModel | None = None,
                            mcp_client: GitHubMCPClient | None = None):
    resolved_settings = settings or get_settings()
    resolved_mcp_client = mcp_client or GitHubMCPClient(resolved_settings.mcp_server_url)
    model = model or build_chat_model(resolved_settings)
   

    return build_review_graph(
        agent_name = "code-review-agent",
        planning_system_prompt=PLANNING_SYSTEM_PROMPT,
        review_system_prompt=REVIEW_SYSTEM_PROMPT,
        model = model,
        mcp_client=resolved_mcp_client,
        max_context_files=resolved_settings.max_context_files
    )