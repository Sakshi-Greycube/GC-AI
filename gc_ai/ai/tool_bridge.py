# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

"""
Bridge between GC AI's chat loop and Frappe Assistant Core's tool registry.

Every call in this module runs against `frappe.session.user` — the caller is
responsible for making sure that's the chatting user (see gc_ai.api.chat, which
does `frappe.set_user(user)` before touching any of this inside a background job).
Frappe Assistant Core's ToolRegistry itself checks permissions against
frappe.session.user (see tool_registry.py), so document tools naturally run with
that user's ACL — no extra permission plumbing needed here.
"""

import json
from typing import Any

import frappe


def _get_registry():
	from frappe_assistant_core.core.tool_registry import get_tool_registry

	return get_tool_registry()


def get_available_tools() -> list[dict]:
	"""Raw Frappe Assistant Core tool metadata for the current user."""
	registry = _get_registry()
	return registry.get_available_tools(user=frappe.session.user)


def get_tools_for_provider(provider: str) -> list[dict]:
	"""Tool definitions reshaped for either Claude or OpenAI's tool-use APIs."""
	tools = get_available_tools()

	if provider == "Anthropic":
		return [
			{
				"name": tool["name"],
				"description": tool.get("description") or tool["name"],
				"input_schema": tool.get("inputSchema") or {"type": "object", "properties": {}},
			}
			for tool in tools
		]

	if provider == "OpenAI":
		return [
			{
				"type": "function",
				"function": {
					"name": tool["name"],
					"description": tool.get("description") or tool["name"],
					"parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
				},
			}
			for tool in tools
		]

	frappe.throw(f"Unknown provider: {provider}")


def run_tool(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
	"""
	Execute a Frappe Assistant Core tool and return a JSON-safe result envelope
	suitable for feeding straight back to the model as a tool result. Permission
	denials and validation errors are turned into a normal (non-crashing) result
	so the AI can explain the failure to the user instead of the whole turn dying.
	"""
	registry = _get_registry()

	if not registry.has_tool(tool_name):
		return {"success": False, "error": f"Unknown tool '{tool_name}'"}

	try:
		result = registry.execute_tool(tool_name, arguments or {})
		return {"success": True, "result": _jsonable(result)}
	except frappe.PermissionError as e:
		return {"success": False, "error": f"Permission denied: {e}"}
	except frappe.ValidationError as e:
		return {"success": False, "error": f"Validation error: {e}"}
	except Exception as e:  # noqa: BLE001 - must never raise into the model loop
		frappe.log_error(title="GC AI tool execution failed", message=frappe.get_traceback())
		return {"success": False, "error": str(e)}


def _jsonable(value: Any) -> Any:
	"""Round-trip through frappe.as_json so dates/Decimals/etc. serialize cleanly."""
	try:
		return json.loads(frappe.as_json(value))
	except Exception:
		return str(value)
