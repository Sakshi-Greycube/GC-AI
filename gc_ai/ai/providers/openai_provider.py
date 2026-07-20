# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

"""
OpenAI tool-use loop, mirroring anthropic_provider.run_turn's shape so
gc_ai.api.chat can treat both providers identically.

No cache_control here — OpenAI caches automatically (no API param needed) for
any request whose prompt prefix is >=1024 tokens and byte-identical to a
recent prior request on the same key. That's exactly what the date-only (not
timestamped) system prompt from gc_ai.api.chat._context_header enables: the
system+tools+history prefix stays stable across a whole day of messages
instead of invalidating on every single request.
"""

import json
from collections.abc import Callable
from typing import Any

from gc_ai.ai import tool_bridge

DEFAULT_MAX_TOKENS = 4096


def run_turn(
	*,
	api_key: str,
	model_id: str,
	system_prompt: str,
	history: list[dict],
	max_tool_iterations: int,
	on_event: Callable[[dict], None],
	max_output_tokens: int = DEFAULT_MAX_TOKENS,
	effort: str = "medium",  # noqa: ARG001 - accepted for signature parity with anthropic_provider;
	# OpenAI's Chat Completions API has no equivalent for non-reasoning models like gpt-4.1/gpt-4o.
) -> dict[str, Any]:
	import openai

	client = openai.OpenAI(api_key=api_key)
	messages: list[dict] = [{"role": "system", "content": system_prompt}]
	messages += [{"role": m["role"], "content": m["content"]} for m in history]
	all_tool_calls: list[dict] = []
	tools = tool_bridge.get_tools_for_provider("OpenAI")

	final_text = ""
	for _ in range(max(1, max_tool_iterations)):
		stream = client.chat.completions.create(
			model=model_id,
			max_completion_tokens=max_output_tokens,
			messages=messages,
			tools=tools or None,
			stream=True,
		)

		text_parts: list[str] = []
		pending_calls: dict[int, dict] = {}

		for chunk in stream:
			delta = chunk.choices[0].delta
			if delta.content:
				text_parts.append(delta.content)
				on_event({"type": "text_delta", "text": delta.content})
			if delta.tool_calls:
				for tc in delta.tool_calls:
					entry = pending_calls.setdefault(tc.index, {"id": None, "name": None, "arguments": ""})
					if tc.id:
						entry["id"] = tc.id
					if tc.function and tc.function.name:
						entry["name"] = tc.function.name
					if tc.function and tc.function.arguments:
						entry["arguments"] += tc.function.arguments

		final_text = "".join(text_parts)

		if not pending_calls:
			messages.append({"role": "assistant", "content": final_text})
			break

		tool_calls_payload = [
			{
				"id": call["id"],
				"type": "function",
				"function": {"name": call["name"], "arguments": call["arguments"] or "{}"},
			}
			for call in pending_calls.values()
		]
		messages.append(
			{"role": "assistant", "content": final_text or None, "tool_calls": tool_calls_payload}
		)

		for call in pending_calls.values():
			try:
				arguments = json.loads(call["arguments"] or "{}")
			except json.JSONDecodeError:
				arguments = {}

			on_event({"type": "tool_call_start", "name": call["name"], "input": arguments, "id": call["id"]})
			result = tool_bridge.run_tool(call["name"], arguments)
			on_event(
				{
					"type": "tool_call_end",
					"name": call["name"],
					"input": arguments,
					"result": result,
					"id": call["id"],
				}
			)
			all_tool_calls.append({"name": call["name"], "input": arguments, "result": result})
			messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
	else:
		final_text = final_text or "I ran out of tool-call iterations before finishing. Please try rephrasing or breaking the request into smaller steps."

	return {"text": final_text, "tool_calls": all_tool_calls}
