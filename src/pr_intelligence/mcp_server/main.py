import uvicorn

from pr_intelligence.config import get_settings
from pr_intelligence.mcp_server.server import create_app

app = create_app()

if __name__=="__main__":
    settings = get_settings()


    uvicorn.run(
        "pr_intelligence.mcp_server.main:app",
        host=settings.mcp_host,
        port=settings.mcp_port,
        reload=False,
        )