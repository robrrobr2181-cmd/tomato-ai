# Tomato MCP server
Install: `pip install -r mcp_server/requirements.txt`. Add to your MCP client's config, using a full path:

    {"mcpServers":{"tomato":{"command":"python","args":["C:\\path\\tomato-ai\\mcp_server\\server.py"],
      "env":{"TOMATO_URL":"http://localhost:8000","TOMATO_API_KEY":"your team key"}}}}

Tools: `chat`, `refund_request`, `usage`.
