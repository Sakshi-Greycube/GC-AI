# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

"""
Whitelisted chat API for the GC AI desk page.

Note on execution model: the AI turn (including every tool call) runs
synchronously inside the whitelisted request, in the caller's own session —
not via frappe.enqueue. That means frappe.session.user is already correct for
every ToolRegistry call (see gc_ai.ai.tool_bridge), with no risk of a
background worker silently running tools as Administrator. Each event is also
opportunistically published over frappe.publish_realtime so a page with
realtime/socketio available gets live streaming; if it isn't available the
caller still gets the complete answer as the return value of send_message.
"""

import frappe
from frappe import _
from frappe.utils import cint, get_system_timezone, now_datetime

from gc_ai.ai.providers import anthropic_provider, openai_provider


@frappe.whitelist()
def get_chat_config():
	"""Models + access info the frontend needs to bootstrap the page."""
	settings = frappe.get_cached_doc("GC AI Settings")
	_check_access(settings)
	return {
		"models": settings.get_enabled_models(),
		"default_model": settings.default_model,
	}


@frappe.whitelist()
def new_conversation(model: str | None = None):
	settings = frappe.get_cached_doc("GC AI Settings")
	_check_access(settings)
	conv = frappe.get_doc(
		{
			"doctype": "GC AI Conversation",
			"user": frappe.session.user,
			"model": model or settings.default_model,
			"title": "New chat",
		}
	).insert(ignore_permissions=True)
	return {"name": conv.name, "model": conv.model, "title": conv.title}


@frappe.whitelist()
def list_conversations():
	return frappe.get_all(
		"GC AI Conversation",
		filters={"user": frappe.session.user, "archived": 0},
		fields=["name", "title", "model", "last_message_at", "modified"],
		order_by="coalesce(last_message_at, modified) desc",
		limit_page_length=100,
	)


@frappe.whitelist()
def get_messages(conversation: str):
	_get_owned_conversation(conversation)
	return frappe.get_all(
		"GC AI Message",
		filters={"conversation": conversation},
		fields=[
			"name",
			"role",
			"content",
			"is_error",
			"tool_name",
			"tool_input_json",
			"tool_result_json",
			"creation",
		],
		order_by="creation asc",
	)


@frappe.whitelist()
def rename_conversation(conversation: str, title: str):
	conv = _get_owned_conversation(conversation)
	conv.title = (title or "New chat")[:140]
	conv.save(ignore_permissions=True)
	return {"title": conv.title}


@frappe.whitelist()
def delete_conversation(conversation: str):
	_get_owned_conversation(conversation)
	frappe.db.delete("GC AI Message", {"conversation": conversation})
	frappe.delete_doc("GC AI Conversation", conversation, ignore_permissions=True, delete_permanently=True)
	return {"deleted": True}


@frappe.whitelist()
def send_message(conversation: str, content: str, model: str | None = None):
	settings = frappe.get_cached_doc("GC AI Settings")
	_check_access(settings)
	conv = _get_owned_conversation(conversation)

	content = (content or "").strip()
	if not content:
		frappe.throw(_("Message cannot be empty"))

	if model:
		conv.model = model
	provider, model_id = _split_model(conv.model or settings.default_model)
	if not provider:
		frappe.throw(_("No AI model selected. Ask a System Manager to configure GC AI Settings."))

	api_key = settings.get_provider_api_key(provider)

	user_msg = frappe.get_doc(
		{
			"doctype": "GC AI Message",
			"conversation": conversation,
			"role": "User",
			"content": content,
		}
	).insert(ignore_permissions=True)

	# Includes the message just inserted above, since it's already visible
	# within this same DB transaction.
	history = _build_history(conversation, limit=cint(settings.history_limit) or 20)
	base_prompt = (settings.system_prompt or "").replace("{{ user }}", frappe.session.user)
	system_prompt = f"{base_prompt}\n\n{_context_header()}"

	def on_event(event):
		_safe_publish(conversation, event)

	runner = anthropic_provider if provider == "Anthropic" else openai_provider

	try:
		result = runner.run_turn(
			api_key=api_key,
			model_id=model_id,
			system_prompt=system_prompt,
			history=history,
			max_tool_iterations=cint(settings.max_tool_iterations) or 12,
			max_output_tokens=cint(settings.max_output_tokens) or 4096,
			effort=(settings.effort or "Medium").lower(),
			on_event=on_event,
		)
	except Exception as e:
		frappe.log_error(title="GC AI turn failed", message=frappe.get_traceback())
		error_msg = frappe.get_doc(
			{
				"doctype": "GC AI Message",
				"conversation": conversation,
				"role": "Assistant",
				"content": f"Something went wrong talking to {provider}: {e}",
				"is_error": 1,
			}
		).insert(ignore_permissions=True)
		conv.model = f"{provider}:{model_id}"
		conv.last_message_at = now_datetime()
		conv.message_count = (conv.message_count or 0) + 2
		conv.save(ignore_permissions=True)
		_safe_publish(conversation, {"type": "error", "message": str(e)})
		return {"user_message": user_msg.name, "assistant_message": error_msg.name, "error": str(e)}

	tool_messages = []
	for call in result["tool_calls"]:
		tm = frappe.get_doc(
			{
				"doctype": "GC AI Message",
				"conversation": conversation,
				"role": "Tool",
				"tool_name": call["name"],
				"tool_input_json": frappe.as_json(call["input"]),
				"tool_result_json": frappe.as_json(call["result"]),
				"is_error": 0 if call["result"].get("success") else 1,
			}
		).insert(ignore_permissions=True)
		tool_messages.append(tm.name)

	assistant_msg = frappe.get_doc(
		{
			"doctype": "GC AI Message",
			"conversation": conversation,
			"role": "Assistant",
			"content": result["text"],
		}
	).insert(ignore_permissions=True)

	conv.model = f"{provider}:{model_id}"
	conv.last_message_at = now_datetime()
	conv.message_count = (conv.message_count or 0) + 2 + len(tool_messages)
	if conv.title in (None, "", "New chat"):
		conv.title = content[:60]
	conv.save(ignore_permissions=True)

	_safe_publish(conversation, {"type": "done", "assistant_message": assistant_msg.name})

	return {
		"user_message": user_msg.name,
		"assistant_message": assistant_msg.name,
		"tool_messages": tool_messages,
		"text": result["text"],
		"title": conv.title,
	}


def _context_header() -> str:
	"""
	Anchors relative dates ("last 10 days", "this week", "yesterday") in the
	model's prompt, and nudges token-efficient tool use. Deliberately date-only
	(no time-of-day) so this string — and therefore the whole system prompt —
	stays byte-identical for an entire day. That matters a lot for cost: it's
	what lets Anthropic prompt caching (see anthropic_provider.py) and OpenAI's
	automatic prefix caching actually hit instead of missing on every single
	message because of a forever-changing timestamp.
	"""
	today = now_datetime().strftime("%Y-%m-%d (%A)")
	return (
		f"Current date: {today}, site time zone: {get_system_timezone()}. Treat this as "
		f"authoritative \"today\" for any relative date in the user's request.\n\n"
		f"When using tools that return lists (e.g. list_documents), request only the fields "
		f"you actually need and a reasonable limit — don't fetch entire tables when the user "
		f"asked a narrow question."
	)


def _check_access(settings):
	if "System Manager" in frappe.get_roles():
		return
	if settings.restrict_to_role and settings.allowed_role:
		if settings.allowed_role not in frappe.get_roles():
			frappe.throw(_("You are not permitted to use GC AI."), frappe.PermissionError)


def _get_owned_conversation(conversation: str):
	conv = frappe.get_doc("GC AI Conversation", conversation)
	if conv.user != frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	return conv


def _split_model(model_value: str | None):
	if not model_value or ":" not in model_value:
		return None, None
	provider, model_id = model_value.split(":", 1)
	return provider, model_id


def _build_history(conversation: str, limit: int = 20):
	# order_by desc + limit, then reverse: this gets the most RECENT `limit`
	# messages in chronological order. (asc + limit would silently keep the
	# OLDEST messages once a conversation grows past `limit` — backwards.)
	rows = frappe.get_all(
		"GC AI Message",
		filters={"conversation": conversation, "role": ["in", ["User", "Assistant"]]},
		fields=["role", "content"],
		order_by="creation desc",
		limit_page_length=limit,
	)
	rows.reverse()
	return [{"role": r.role.lower(), "content": r.content} for r in rows if r.content]


def _safe_publish(conversation: str, event: dict):
	try:
		frappe.publish_realtime(f"gc_ai:chunk:{conversation}", event, user=frappe.session.user)
	except Exception:
		# Realtime/socketio isn't guaranteed to be running in every deployment;
		# the caller always gets the full result back from send_message regardless.
		pass
