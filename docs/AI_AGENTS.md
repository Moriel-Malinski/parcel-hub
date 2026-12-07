# Use ParcelHub from your AI assistant

ParcelHub comes with a plugin (an **MCP server**, the standard way AI assistants connect to tools). With it you can ask your assistant things like:

- "When is my AliExpress order coming?"
- "Is anything waiting for me at the pickup point?"
- "Which packages are stuck?"
- "Track RR123456785IL, it's the running shoes from Temu."

The assistant looks it up in **your** ParcelHub and answers. Nothing goes through anyone else's server.

## What the assistant can do

| Tool | What it does |
|---|---|
| `list_packages` | Packages on the way (optionally delivered/archived too) with status and ETA |
| `find_packages` | Search by store, item, tracking number, carrier or email subject |
| `get_package` | Full journey of one package |
| `add_package` | Start tracking a number (only when you ask) |
| `refresh_packages` | Fetch fresh tracking data now |

The plugin can't see or change your settings, password, API keys or Gmail password. Its token only reads and adds packages, and you can revoke it any time.

## 1. Create a token

ParcelHub → **Settings → AI agents** → type a name (e.g. "Claude Desktop") → **Create token**.

ParcelHub shows a ready-to-paste setup with the token, your Python path and the plugin path already filled in. Copy it; the token is shown only once.

## 2. Connect your assistant

### Claude Desktop

1. Claude Desktop → **Settings → Developer → Edit Config**. This opens `claude_desktop_config.json`.
2. Paste the setup from ParcelHub. If the file already has an `mcpServers` section, add the `parcelhub` entry inside it.
3. Restart Claude Desktop. Ask: *"When is my AliExpress order coming?"*

It looks like this:

```json
{
  "mcpServers": {
    "parcelhub": {
      "command": "C:\\Users\\you\\AppData\\Local\\Programs\\Python\\Python314\\python.exe",
      "args": ["C:\\Users\\you\\parcel-hub\\parcelhub_mcp.py"],
      "env": {
        "PARCELHUB_URL": "http://localhost:8787",
        "PARCELHUB_TOKEN": "ph_…"
      }
    }
  }
}
```

### Claude Code

```bash
claude mcp add parcelhub -e PARCELHUB_URL=http://localhost:8787 -e PARCELHUB_TOKEN=ph_… -- python /path/to/parcel-hub/parcelhub_mcp.py
```

### Cursor, Windsurf, VS Code and other MCP clients

Use the same `mcpServers` block (Cursor: `~/.cursor/mcp.json`). Any client that supports MCP over stdio works.

### Over the network (Streamable HTTP)

```bash
PARCELHUB_TOKEN=ph_… python parcelhub_mcp.py --http      # serves http://127.0.0.1:8788/mcp
```

Set `PARCELHUB_MCP_HOST=0.0.0.0` to reach it from other devices in your Tailscale network. Keep it private: don't expose it to the internet.

> **ChatGPT** connectors need a public HTTPS address. ParcelHub is private by design, so ChatGPT isn't supported out of the box.

## ParcelHub on another computer

The plugin talks to ParcelHub over HTTP, so ParcelHub can run on your home computer while the assistant runs on a laptop elsewhere. Install the plugin's requirements on the laptop (`pip install mcp httpx`), copy `parcelhub_mcp.py`, and set `PARCELHUB_URL` to the home computer's Tailscale address, e.g. `http://100.x.y.z:8787`.

## Troubleshooting

- **"Can't reach ParcelHub"**: ParcelHub isn't running, or `PARCELHUB_URL` is wrong.
- **"rejected the token"**: the token was revoked or mistyped. Create a new one.
- Test it yourself: `curl -H "Authorization: Bearer ph_…" http://localhost:8787/api/packages`
