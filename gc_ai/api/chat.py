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
		"theme_color": settings.theme_color or "#0f9488",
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
	"""One row per turn: the user's prompt, the assistant's reply, and every
	tool call in between, all in a single GC AI Message doc — see send_message.
	Tool calls live in the child table GC AI Tool Call; frappe.get_all doesn't
	join child tables automatically, so they're fetched in one extra query and
	grouped onto their parent message here.
	"""
	_get_owned_conversation(conversation)
	messages = frappe.get_all(
		"GC AI Message",
		filters={"conversation": conversation},
		fields=[
			"name",
			"user",
			"model",
			"prompt",
			"response",
			"is_error",
			"input_tokens",
			"output_tokens",
			"cache_creation_tokens",
			"cache_read_tokens",
			"total_tokens",
			"creation",
		],
		order_by="creation asc",
	)
	if not messages:
		return messages

	tool_calls = frappe.get_all(
		"GC AI Tool Call",
		filters={"parent": ["in", [m.name for m in messages]]},
		fields=["parent", "tool_name", "input_json", "result_json", "is_error"],
		order_by="parent asc, idx asc",
	)
	by_parent: dict[str, list] = {}
	for tc in tool_calls:
		by_parent.setdefault(tc.parent, []).append(tc)

	for m in messages:
		m["tool_calls"] = by_parent.get(m.name, [])
	return messages


@frappe.whitelist()
def rename_conversation(conversation: str, title: str):
	conv = _get_owned_conversation(conversation)
	conv.title = (title or "New chat")[:140]
	conv.save(ignore_permissions=True)
	return {"title": conv.title}


@frappe.whitelist()
def delete_conversation(conversation: str):
	_get_owned_conversation(conversation)
	# frappe.db.delete is a raw bulk DELETE, not the ORM — it won't cascade to
	# child tables, so GC AI Tool Call rows need clearing explicitly first or
	# they'd be orphaned (parent pointing at a deleted GC AI Message).
	message_names = frappe.get_all("GC AI Message", filters={"conversation": conversation}, pluck="name")
	if message_names:
		frappe.db.delete("GC AI Tool Call", {"parent": ["in", message_names]})
		frappe.db.delete("GC AI Message", {"name": ["in", message_names]})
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

	# Prior turns only — this turn's own prompt isn't a saved doc yet (the
	# whole turn, prompt through tool calls through reply, becomes ONE GC AI
	# Message doc below, once it's actually finished), so it's appended to
	# the in-memory history here instead of being read back from the DB.
	history = _build_history(conversation, limit=cint(settings.history_limit) or 20)
	history.append({"role": "user", "content": content})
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
		msg = frappe.get_doc(
			{
				"doctype": "GC AI Message",
				"conversation": conversation,
				"user": frappe.session.user,
				"model": f"{provider}:{model_id}",
				"prompt": content,
				"response": f"Something went wrong talking to {provider}: {e}",
				"is_error": 1,
			}
		).insert(ignore_permissions=True)
		conv.model = f"{provider}:{model_id}"
		conv.last_message_at = now_datetime()
		conv.message_count = (conv.message_count or 0) + 1
		conv.save(ignore_permissions=True)
		_safe_publish(conversation, {"type": "error", "message": str(e)})
		return {"message": msg.name, "error": str(e)}

	usage = result.get("usage") or {}
	tool_call_rows = [
		{
			"tool_name": call["name"],
			"input_json": frappe.as_json(call["input"]),
			"result_json": frappe.as_json(call["result"]),
			"is_error": 0 if call["result"].get("success") else 1,
		}
		for call in result["tool_calls"]
	]
	msg = frappe.get_doc(
		{
			"doctype": "GC AI Message",
			"conversation": conversation,
			"user": frappe.session.user,
			"model": f"{provider}:{model_id}",
			"prompt": content,
			"response": result["text"],
			"tool_calls": tool_call_rows,
			"input_tokens": usage.get("input_tokens") or 0,
			"output_tokens": usage.get("output_tokens") or 0,
			"cache_creation_tokens": usage.get("cache_creation_tokens") or 0,
			"cache_read_tokens": usage.get("cache_read_tokens") or 0,
			"total_tokens": sum(usage.values()),
		}
	).insert(ignore_permissions=True)

	conv.model = f"{provider}:{model_id}"
	conv.last_message_at = now_datetime()
	conv.message_count = (conv.message_count or 0) + 1
	conv.total_tokens = (conv.total_tokens or 0) + sum(usage.values())
	if conv.title in (None, "", "New chat"):
		conv.title = content[:60]
	conv.save(ignore_permissions=True)

	_safe_publish(conversation, {"type": "done", "message": msg.name})

	return {
		"message": msg.name,
		"tool_calls": result["tool_calls"],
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
		f"Today: {today}, timezone: {get_system_timezone()} — use as authoritative "
		f'"today" for relative dates.\n\n'
		f"For list-returning tools (e.g. list_documents), request only needed fields "
		f"and a reasonable limit — avoid fetching whole tables for narrow questions."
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
	# turns in chronological order. (asc + limit would silently keep the
	# OLDEST turns once a conversation grows past `limit` — backwards.) Tool
	# calls aren't replayed into cross-turn history — same as before this
	# became one doc per turn — only the prompt/response text the model
	# actually needs to remember the conversation.
	rows = frappe.get_all(
		"GC AI Message",
		filters={"conversation": conversation},
		fields=["prompt", "response"],
		order_by="creation desc",
		limit_page_length=limit,
	)
	rows.reverse()
	history = []
	for r in rows:
		if r.prompt:
			history.append({"role": "user", "content": r.prompt})
		if r.response:
			history.append({"role": "assistant", "content": r.response})
	return history


def _safe_publish(conversation: str, event: dict):
	try:
		frappe.publish_realtime(f"gc_ai:chunk:{conversation}", event, user=frappe.session.user)
	except Exception:
		# Realtime/socketio isn't guaranteed to be running in every deployment;
		# the caller always gets the full result back from send_message regardless.
		pass
