---
sidebar_position: 2
title: Installation
---

# Installation Guide

Get CSV Editor up and running in just 2 minutes! This guide covers all installation methods and client configurations.

## Prerequisites

- **Python 3.8+** (3.11+ recommended for best performance)
- **Operating System**: Windows, macOS, or Linux
- **Package Manager**: uv (recommended), pip, or conda

## Quick Install (Recommended)

### Using uv (Fastest)

[uv](https://github.com/astral-sh/uv) is an ultra-fast Python package manager that makes installation simple:

```bash
# Install uv (one-time setup)
curl -LsSf https://astral.sh/uv/install.sh | sh
# Or on Windows: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"

# Clone and install CSV Editor
git clone https://github.com/santoshray02/csv-editor.git
cd csv-editor
uv sync

# Run the server
uv run csv-editor
```

### Using pip

```bash
# Clone the repository
git clone https://github.com/santoshray02/csv-editor.git
cd csv-editor

# Create virtual environment
python -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -e .

# Run the server
python -m csv_editor.server
```

## Client Configuration

### Claude Desktop

Configure Claude Desktop to use CSV Editor as an MCP server.

#### macOS
Edit `~/Library/Application Support/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "csv-editor": {
      "command": "uv",
      "args": ["tool", "run", "csv-editor-mcp"],
      "cwd": "/path/to/csv-editor",
      "env": {
        "CSV_EDITOR_ALLOWED_DIRS": "/path/to/your/data",
        "CSV_EDITOR_MAX_FILE_SIZE_MB": "1024"
      }
    }
  }
}
```

#### Windows
Edit `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "csv-editor": {
      "command": "uv",
      "args": ["tool", "run", "csv-editor-mcp"],
      "cwd": "C:\\path\\to\\csv-editor",
      "env": {
        "CSV_EDITOR_ALLOWED_DIRS": "/path/to/your/data",
        "CSV_EDITOR_MAX_FILE_SIZE_MB": "1024"
      }
    }
  }
}
```

#### Linux
Edit `~/.config/Claude/claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "csv-editor": {
      "command": "uv",
      "args": ["tool", "run", "csv-editor-mcp"],
      "cwd": "/home/user/csv-editor",
      "env": {
        "CSV_EDITOR_ALLOWED_DIRS": "/path/to/your/data",
        "CSV_EDITOR_MAX_FILE_SIZE_MB": "1024"
      }
    }
  }
}
```

### VS Code Extensions

#### Continue
Edit `~/.continue/config.json`:

```json
{
  "mcpServers": {
    "csv-editor": {
      "command": "uv",
      "args": ["tool", "run", "csv-editor-mcp"],
      "cwd": "/path/to/csv-editor"
    }
  }
}
```

#### Cline
Add to VS Code settings (`settings.json`):

```json
{
  "cline.mcpServers": {
    "csv-editor": {
      "command": "uv",
      "args": ["tool", "run", "csv-editor-mcp"],
      "cwd": "/path/to/csv-editor"
    }
  }
}
```

### Other Clients

For detailed configuration of other clients (Windsurf, Zed, etc.), see [MCP_CONFIG.md](https://github.com/santoshray02/csv-editor/blob/main/MCP_CONFIG.md).

## Advanced Installation

### Install with All Features

```bash
# With uv
uv sync --all-extras

# With pip
pip install -e ".[all]"
```

### Install for Development

```bash
# With uv
uv sync --all-extras
uv run pre-commit install

# With pip
pip install -e ".[dev]"
pre-commit install
```

### Global Installation with pipx

```bash
pipx install git+https://github.com/santoshray02/csv-editor.git
```

## Environment Variables

Configure CSV Editor behavior with these environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `CSV_EDITOR_ALLOWED_DIRS` | working directory | Directories the server may read and write. Separate entries with `;` on Windows and `:` elsewhere. |
| `CSV_EDITOR_ALLOW_PRIVATE_URLS` | `false` | Allow URL loads from loopback, private and link-local hosts |
| `CSV_EDITOR_MAX_FILE_SIZE_MB` | `1024` | Maximum file or download size in MB (legacy name: `CSV_MAX_FILE_SIZE`) |
| `CSV_EDITOR_SESSION_TIMEOUT_MINUTES` | `60` | Idle minutes before a session expires (legacy name: `CSV_SESSION_TIMEOUT`) |
| `CSV_EDITOR_MAX_SESSIONS` | `100` | Maximum concurrent sessions. The oldest is evicted when full. |
| `CSV_EDITOR_MAX_HISTORY` | `100` | Undo steps kept per session |
| `CSV_EDITOR_HISTORY_MEMORY_MB` | `512` | Snapshot memory per session for undo |
| `CSV_EDITOR_PREVIEW_ROWS` | `5` | Sample rows in load results |
| `CSV_EDITOR_MAX_RESULT_ROWS` | `1000` | Most rows a tool returns inline |
| `CSV_EDITOR_AUTO_SAVE` | `false` | Turn on after-operation auto-save for new sessions |
| `CSV_EDITOR_AUTO_SAVE_STRATEGY` | `backup` | `backup`, `versioned`, `overwrite` or `custom` |
| `CSV_EDITOR_CSV_HISTORY_DIR` | `.csv_history` | Persisted operation history |
| `CSV_EDITOR_BACKUP_DIR` | `.csv_backups` | Auto-save backups |
| `CSV_EDITOR_EXPORT_DIR` | system temp directory | Default export location |

Logging is set with the `--log-level` command-line flag.

## Verification

### Test the Installation

```bash
# Check if server starts
uv run csv-editor --help

# Run with verbose output
CSV_LOG_LEVEL=DEBUG uv run csv-editor
```

### Test with MCP Inspector

```bash
# Install MCP Inspector
npm install -g @modelcontextprotocol/inspector

# Test the server
mcp-inspector uv tool run csv-editor-mcp
```

### Verify in Your Client

1. **Claude Desktop**: Look for "csv-editor" in the MCP servers list
2. **VS Code**: Check the extension's MCP panel
3. **Command Line**: Run a test command

## Troubleshooting

### Common Issues

#### Server not starting
- Check Python version: `python --version` (must be 3.8+)
- Verify installation: `uv run csv-editor --version`
- Check logs: `CSV_LOG_LEVEL=DEBUG uv run csv-editor`

#### Client can't connect
- Verify the path in your configuration is correct
- Ensure the server is running
- Check firewall settings for local connections

#### Permission errors
- On macOS/Linux: Check file permissions
- On Windows: Run as administrator if needed

### Getting Help

- [GitHub Issues](https://github.com/santoshray02/csv-editor/issues)
- [GitHub Discussions](https://github.com/santoshray02/csv-editor/discussions)
- [Documentation](https://csv-editor-docs.vercel.app)

## Next Steps

Now that CSV Editor is installed, continue to:
- [Quick Start Tutorial](./tutorials/quickstart) - Learn the basics
- [API Reference](./api/overview) - Explore all available tools
- [Examples](./examples) - See real-world use cases