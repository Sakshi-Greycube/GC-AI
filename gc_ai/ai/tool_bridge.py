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
import math
import re
from typing import Any

import frappe


def _get_registry():
	from frappe_assistant_core.core.tool_registry import get_tool_registry

	return get_tool_registry()


def get_available_tools() -> list[dict]:
	"""Raw Frappe Assistant Core tool metadata for the current user."""
	registry = _get_registry()
	return registry.get_available_tools(user=frappe.session.user)


# Loaded into every request regardless of tool search — the tools nearly every
# turn needs, so common questions skip the search round-trip entirely.
ALWAYS_LOADED = {"list_documents", "get_document", "search_documents"}


# Words too common across the tool registry itself (get/list/search/run/...)
# or in ordinary English requests to tell tools apart by. Excluded from
# scoring in both the prompt and the tool corpus — see select_tool_names.
_STOPWORDS = {
	"a", "an", "the", "this", "that", "these", "those", "is", "are", "was",
	"were", "be", "been", "to", "of", "in", "on", "for", "and", "or", "with",
	"my", "me", "i", "you", "your", "please", "can", "could", "would", "it",
	"its", "do", "does", "did", "if", "so", "at", "as", "by", "from",
}


def _tokenize(text: str) -> set[str]:
	return set(re.findall(r"[a-z0-9]+", (text or "").lower())) - _STOPWORDS


def latest_user_content(history: list[dict]) -> str:
	"""The just-appended new message (see gc_ai.api.chat.send_message — history
	already includes it), used as the query for select_tool_names by both
	providers' run_turn."""
	for m in reversed(history):
		if m.get("role") == "user":
			return m.get("content") or ""
	return ""


def select_tool_names(prompt: str, limit: int = 8) -> set[str]:
	"""
	Which tools are worth sending for this prompt, for a provider with no
	server-side deferred-tool-loading of its own (see get_tools_for_provider —
	Anthropic doesn't need this, it has the Tool Search Tool below).

	TF-IDF-style local scoring against tool name/description — no extra API
	call, so unlike an LLM-based classifier this can only ever shrink the
	token bill, never add to it on the way there. Plain word-overlap was
	tried first and measured (via bench console) to be nearly useless: tool
	names/descriptions share generic verbs (get/list/search/run/document)
	with almost any user request, so most of the 20 tools tied near the top
	of the ranking regardless of prompt. Weighting each word by how rare it
	is *across the tool registry* (idf) fixes that — a word every tool's
	description uses contributes ~0 to any tool's score, while a word only
	`run_workflow` or `generate_report` use is worth a lot.

	Selection is threshold-based, not a flat top-N: also measured (via bench
	console) was that a flat cutoff pads out a single clear winner (e.g.
	create_document scoring 3-4x everything else) with irrelevant low-score
	ties just to fill the count. Keeping only tools within `RELATIVE_CUTOFF`
	of the best score lets one obvious match stay alone, while several
	genuinely close contenders (e.g. run_workflow and create_document for
	"run the approval workflow on this document") all survive together.
	`limit` is just a safety cap for the rare case many tools tie near the top.

	Always includes ALWAYS_LOADED. Falls back to the full registry when the
	prompt gives no usable signal (empty, or every candidate scores 0)
	rather than risk silently hiding a tool the model actually needed.
	"""
	tools = get_available_tools()
	prompt_tokens = _tokenize(prompt)
	if not prompt_tokens:
		return {t["name"] for t in tools}

	corpus = {t["name"]: _tokenize(t["name"]) | _tokenize(t.get("description") or "") for t in tools}
	doc_freq: dict[str, int] = {}
	for tokens in corpus.values():
		for word in tokens:
			doc_freq[word] = doc_freq.get(word, 0) + 1
	idf = {word: math.log(len(tools) / count) for word, count in doc_freq.items()}

	scored: list[tuple[float, str]] = []
	for name, tokens in corpus.items():
		if name in ALWAYS_LOADED:
			continue
		score = sum(idf.get(word, 0) for word in prompt_tokens & tokens)
		if score > 0:
			scored.append((score, name))

	if not scored:
		# No confident signal at all (e.g. "thanks", "what can you do?") —
		# offering everything is safer than guessing wrong on a short prompt.
		return {t["name"] for t in tools}

	scored.sort(reverse=True)
	top_score = scored[0][0]
	threshold = max(top_score * RELATIVE_CUTOFF, MIN_SCORE)
	kept = [name for score, name in scored if score >= threshold][:limit]
	return set(ALWAYS_LOADED) | set(kept)


# A tool must score at least half of the best-matching tool's score to ride
# along with it — high enough that a single clear winner (score ~3-4x the
# next candidate) stays alone, low enough that genuinely close contenders
# survive together. MIN_SCORE additionally drops matches that only cleared
# 0 because of one very common domain word (e.g. "document" alone, idf~1) —
# not distinctive enough to justify sending that tool's full schema.
RELATIVE_CUTOFF = 0.5
MIN_SCORE = 1.5


def get_tools_for_provider(provider: str, query: str | None = None) -> list[dict]:
	"""Tool definitions reshaped for either Claude or OpenAI's tool-use APIs.

	`query` (typically the latest user message) narrows what's sent on both
	providers now, though for different reasons/mechanisms — see below.
	"""
	tools = get_available_tools()

	if provider == "Anthropic":
		# Anthropic already has a server-side Tool Search Tool (below) that
		# can find any deferred tool mid-turn — but doing so costs a whole
		# extra loop iteration (reprocess system+tools+history, plus the
		# search call/result). ALWAYS_LOADED alone was measured to defer
		# every write/action tool (create/update/delete/submit/run_workflow
		# etc.), so nearly any real request paid that round-trip. Folding in
		# select_tool_names' local prediction here pre-loads the tools that
		# guess is confident about — skipping the round-trip for the common,
		# predictable case — while everything else stays deferred and
		# reachable through the search tool exactly as before, so a wrong
		# or low-confidence guess costs nothing beyond what defer_loading
		# already cost pre-emptively.
		non_deferred = set(ALWAYS_LOADED)
		if query:
			non_deferred |= select_tool_names(query)

		formatted = [
			{
				"name": tool["name"],
				"description": tool.get("description") or tool["name"],
				"input_schema": tool.get("inputSchema") or {"type": "object", "properties": {}},
				"defer_loading": tool["name"] not in non_deferred,
			}
			for tool in tools
		]
		# Tool Search Tool (generally available, no beta header needed): tools
		# marked defer_loading above are excluded from the model's context —
		# and don't count as input tokens — until Claude searches for and finds
		# them via this tool. bm25 (natural-language queries) fits our tool
		# count better than the regex variant. Do not put cache_control on any
		# individual tool here — that combined with defer_loading is a 400.
		formatted.append({"type": "tool_search_tool_bm25_20251119", "name": "tool_search_tool_bm25"})
		return formatted

	if provider == "OpenAI":
		if query:
			wanted = select_tool_names(query)
			tools = [t for t in tools if t["name"] in wanted]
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
