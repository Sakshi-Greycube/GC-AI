# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

"""
Claude tool-use loop. A manual loop (not the beta Tool Runner) because each tool
call has to be executed through Frappe Assistant Core's ToolRegistry and every
chunk needs to be published to the browser in real time as it happens.

Tool loading: ALWAYS_LOADED alone (see tool_bridge.py) defers every
write/action tool (create/update/delete/submit/run_workflow/...), so nearly
any real request had to pay for a whole extra loop iteration — Claude calling
its own Tool Search Tool to find the tool it actually needed before it could
use it. tool_bridge.get_tools_for_provider("Anthropic", query=...) now folds
in the same local scorer OpenAI's path uses to pre-load whatever it predicts
is relevant, skipping that round-trip for the common case while everything
else stays deferred and reachable through the search tool exactly as before.

Extended thinking: only requested on the loop's first API call, not every
iteration. The first call is where Claude decides an approach and picks
tool(s); once a tool result comes back, subsequent calls are mostly relaying
or continuing that plan, which benefits far less from paying for another
round of thinking tokens.

Not every model supports adaptive thinking (Haiku 4.5 rejects it outright
with a 400 invalid_request_error), and Anthropic doesn't expose which models
do via any API we can check upfront. Rather than maintain a model allowlist
that goes stale, the first call is tried with thinking and, on that specific
error, retried once without it — and the model_id is remembered in
_NO_ADAPTIVE_THINKING for the rest of this process's life so later turns for
the same model skip straight to the no-thinking call instead of paying for
a failed request every time.

Prompt caching: two cache_control breakpoints keep the request cheap.
1. On the system prompt (below) — this also caches `tools`, since Anthropic
   renders tools -> system -> messages and a breakpoint caches everything
   before it. System+tools are identical on every iteration of this turn's
   loop AND across every future turn in the conversation (the system prompt
   is date-only, not timestamped — see gc_ai.api.chat._context_header), so
   this one breakpoint is reused far more than it's rewritten.
2. On the last message of the incoming `history` (right below) — caches the
   whole prior conversation prefix so next turn only pays full price for
   whatever's genuinely new, instead of re-processing the entire transcript
   from scratch on every message.
Below the Opus/Haiku 4096-token minimum, cache_control is a harmless no-op —
it just doesn't activate yet (e.g. on a short system prompt + few tools).
"""

from collections.abc import Callable
from typing import Any

from gc_ai.ai import tool_bridge

DEFAULT_MAX_TOKENS = 4096

# Models discovered (at runtime, this process only) to reject adaptive
# thinking — see module docstring.
_NO_ADAPTIVE_THINKING: set[str] = set()


def run_turn(
	*,
	api_key: str,
	model_id: str,
	system_prompt: str,
	history: list[dict],
	max_tool_iterations: int,
	on_event: Callable[[dict], None],
	max_output_tokens: int = DEFAULT_MAX_TOKENS,
	effort: str = "medium",
) -> dict[str, Any]:
	"""
	history: prior turns as [{"role": "user"|"assistant", "content": "..."}], ending
	with the new user message already appended by the caller.

	on_event receives: {"type": "text_delta", "text": ...},
	{"type": "tool_call_start", "name", "input", "id"},
	{"type": "tool_call_end", "name", "input", "result", "id"}.

	Returns {"text": final assistant text, "tool_calls": [{"name","input","result"}]}.
	"""
	import anthropic

	client = anthropic.Anthropic(api_key=api_key)
	messages: list[dict] = [{"role": m["role"], "content": m["content"]} for m in history]
	if messages:
		last = messages[-1]
		last["content"] = [
			{"type": "text", "text": last["content"], "cache_control": {"type": "ephemeral"}}
		]

	all_tool_calls: list[dict] = []
	tools = tool_bridge.get_tools_for_provider("Anthropic", query=tool_bridge.latest_user_content(history))
	system = [{"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}]

	usage = {"input_tokens": 0, "output_tokens": 0, "cache_creation_tokens": 0, "cache_read_tokens": 0}
	final_text = ""
	for iteration in range(max(1, max_tool_iterations)):
		want_thinking = iteration == 0 and model_id not in _NO_ADAPTIVE_THINKING
		extra = {"thinking": {"type": "adaptive"}, "output_config": {"effort": effort}} if want_thinking else {}
		try:
			response = _stream_turn(
				client,
				model_id=model_id,
				max_output_tokens=max_output_tokens,
				system=system,
				tools=tools,
				messages=messages,
				extra=extra,
				on_event=on_event,
			)
		except anthropic.BadRequestError as e:
			if want_thinking and "thinking" in str(e).lower():
				_NO_ADAPTIVE_THINKING.add(model_id)
				response = _stream_turn(
					client,
					model_id=model_id,
					max_output_tokens=max_output_tokens,
					system=system,
					tools=tools,
					messages=messages,
					extra={},
					on_event=on_event,
				)
			else:
				raise

		usage["input_tokens"] += response.usage.input_tokens
		usage["output_tokens"] += response.usage.output_tokens
		usage["cache_creation_tokens"] += response.usage.cache_creation_input_tokens or 0
		usage["cache_read_tokens"] += response.usage.cache_read_input_tokens or 0

		messages.append({"role": "assistant", "content": response.content})
		final_text = "".join(block.text for block in response.content if block.type == "text")

		if response.stop_reason != "tool_use":
			break

		tool_result_blocks = []
		for block in response.content:
			if block.type != "tool_use":
				continue
			on_event({"type": "tool_call_start", "name": block.name, "input": block.input, "id": block.id})
			result = tool_bridge.run_tool(block.name, block.input)
			on_event(
				{
					"type": "tool_call_end",
					"name": block.name,
					"input": block.input,
					"result": result,
					"id": block.id,
				}
			)
			all_tool_calls.append({"name": block.name, "input": block.input, "result": result})
			tool_result_blocks.append(
				{
					"type": "tool_result",
					"tool_use_id": block.id,
					"content": _stringify(result),
					"is_error": not result.get("success", True),
				}
			)
		messages.append({"role": "user", "content": tool_result_blocks})
	else:
		final_text = final_text or "I ran out of tool-call iterations before finishing. Please try rephrasing or breaking the request into smaller steps."

	return {"text": final_text, "tool_calls": all_tool_calls, "usage": usage}


def _stream_turn(client, *, model_id, max_output_tokens, system, tools, messages, extra, on_event):
	with client.messages.stream(
		model=model_id,
		max_tokens=max_output_tokens,
		system=system,
		tools=tools,
		messages=messages,
		**extra,
	) as stream:
		for event in stream:
			if event.type != "content_block_delta":
				continue
			if event.delta.type == "text_delta":
				on_event({"type": "text_delta", "text": event.delta.text})
			elif event.delta.type == "thinking_delta":
				# Claude's actual extended-thinking trace, streamed live — lets
				# the UI show a real "thinking about X" status instead of a
				# generic spinner. Only fires when thinking was requested (see
				# module docstring on _NO_ADAPTIVE_THINKING) — OpenAI turns and
				# non-thinking Anthropic turns simply never emit this event,
				# so the frontend falls back to its plain dots automatically.
				on_event({"type": "thinking_delta", "text": event.delta.thinking})
		return stream.get_final_message()


def _stringify(result: dict) -> str:
	import json

	return json.dumps(result)
