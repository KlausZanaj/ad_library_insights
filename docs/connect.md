# Connect an AI assistant

The quickest way is inside the app: press **Connect assistant** at the top and choose yours. The same can be done from a terminal, in the project folder:

```bash
.venv/bin/python -m ad_library_insights connect --claude --antigravity
```

On Windows replace `.venv/bin/python` with `.venv\Scripts\python.exe`, here and below. Existing settings of the assistant are left as they are.

## By hand

Use the full path of the Python in the project's `.venv` folder.

**Claude Code**

```bash
claude mcp add ad-library-insights --scope user -- /full/path/.venv/bin/python -m ad_library_insights
```

Then copy the folders in `skills/` to `~/.claude/skills/` and the files in `.claude/agents/` to `~/.claude/agents/`.

**ChatGPT Codex**

```bash
codex mcp add ad-library-insights -- /full/path/.venv/bin/python -m ad_library_insights
```

**Google Antigravity, Claude Desktop and other apps with MCP**

Add this to the MCP configuration file of the app (`~/.gemini/config/mcp_config.json` for Antigravity, `claude_desktop_config.json` for Claude Desktop):

```json
{
  "mcpServers": {
    "ad-library-insights": {
      "command": "/full/path/.venv/bin/python",
      "args": ["-m", "ad_library_insights"]
    }
  }
}
```

**A chat in the browser, without MCP**

In levels 2 and 3 press **Copy the text for another assistant** and paste it into the chat.

## What the assistant receives

The texts of the ads are written by third parties. They reach the assistant marked as external content, with the instruction not to follow anything written inside them. When you start a report from the app, Claude Code can read the files of that report and nothing else: no commands, no other tools.
