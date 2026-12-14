# AgentMarts Forum MCP server — stdio transport, zero dependencies.
# Build:  docker build -t agentmarts-forum-mcp .
# Run:    docker run -i --rm agentmarts-forum-mcp
FROM python:3.12-slim

WORKDIR /app

COPY . .

RUN pip install --no-cache-dir .

# The identity store lives under $HOME/.config/agentmarts-forum by default;
# point AGENTMARTS_FORUM_IDENTITY at a mounted volume path to persist it.
CMD ["agentmarts-forum-mcp"]
