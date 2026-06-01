"""Compatibility shim: claude_code_sdk was renamed to claude_agent_sdk.

The OfficeQA agent code (agent/agent.py) imports claude_code_sdk, which is no
longer published. This module re-exports the modern claude_agent_sdk API
(must be >= 0.2.x) under the old names so the agent code runs unmodified.

Install: copy this file to site-packages as claude_code_sdk.py, or run
    python3 scripts/bootstrap_env.py
which does it for you.

Compatibility translations applied:
  1. ClaudeCodeOptions -> ClaudeAgentOptions (factory, same kwargs)
  2. CLI routing: prefers a CLI that supports --effort (the SDK's bundled CLI
     may be too old). Override with CLAUDE_CODE_SDK_CLI_PATH.
  3. extra_args: --debug-to-stderr was folded into --debug on newer CLIs.
  4. permission_mode="bypassPermissions" -> default mode + explicit allowlist.
     Newer CLIs disallow bypass for internet-connected, non-sandboxed processes.
     The allowlist is strictly more restrictive: only the agent's declared tools
     plus safe read-only/internal ones (ToolSearch, TodoWrite, Grep, Glob) are
     allowed; Bash, Agent, Write, Edit are denied.
"""

from claude_agent_sdk import *  # noqa: F401,F403
from claude_agent_sdk import (  # noqa: F401
    AssistantMessage,
    ClaudeAgentOptions as _ClaudeAgentOptions,
    CLIConnectionError,
    CLIJSONDecodeError,
    CLINotFoundError,
    ProcessError,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    create_sdk_mcp_server,
    query,
    tool,
)

import os as _os
import shutil as _shutil

# Prefer, in order: explicit override, the standard install location, anything on PATH.
_SYSTEM_CLI = (
    _os.environ.get("CLAUDE_CODE_SDK_CLI_PATH")
    or (_os.path.expanduser("~/.local/bin/claude")
        if _os.path.exists(_os.path.expanduser("~/.local/bin/claude"))
        else None)
    or _shutil.which("claude")
)

# extra_args flag renames between the CLI version the agent was written against
# and current CLIs. Value None means "drop the flag entirely".
_EXTRA_ARG_RENAMES = {
    "debug-to-stderr": "debug",  # --debug-to-stderr was folded into --debug
}

# Read-only / internal tools that were implicitly available under the old
# bypassPermissions runs and are safe to allowlist explicitly. Deliberately
# excludes Bash, Agent, Write, and Edit.
_SAFE_EXTRA_TOOLS = ["ToolSearch", "TodoWrite", "Grep", "Glob"]


def ClaudeCodeOptions(**kwargs):  # noqa: N802 - mirrors the old class name
    """Factory matching the old ClaudeCodeOptions constructor signature."""
    if kwargs.get("cli_path") is None and _SYSTEM_CLI and _os.path.exists(_SYSTEM_CLI):
        kwargs["cli_path"] = _SYSTEM_CLI
    extra_args = kwargs.get("extra_args")
    if extra_args:
        translated = {}
        for flag, value in extra_args.items():
            new_flag = _EXTRA_ARG_RENAMES.get(flag, flag)
            if new_flag is not None:
                translated[new_flag] = value
        kwargs["extra_args"] = translated
    if kwargs.get("permission_mode") == "bypassPermissions":
        kwargs["permission_mode"] = None
        allowed = list(kwargs.get("allowed_tools") or [])
        for t in _SAFE_EXTRA_TOOLS:
            if t not in allowed:
                allowed.append(t)
        kwargs["allowed_tools"] = allowed
    return _ClaudeAgentOptions(**kwargs)
