# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

import frappe

DEFAULT_MODELS = [
	{
		"provider": "Anthropic",
		"model_id": "claude-opus-4-8",
		"label": "Claude Opus 4.8",
		"description": "Most capable Claude model. Best default for complex requests.",
	},
	{
		"provider": "Anthropic",
		"model_id": "claude-sonnet-5",
		"label": "Claude Sonnet 5",
		"description": "Fast, near-Opus quality. Good default for everyday chat.",
	},
	{
		"provider": "Anthropic",
		"model_id": "claude-haiku-4-5",
		"label": "Claude Haiku 4.5",
		"description": "Fastest and cheapest Claude model.",
	},
	{
		"provider": "OpenAI",
		"model_id": "gpt-4.1",
		"label": "GPT-4.1",
		"description": "OpenAI's flagship general-purpose model.",
	},
	{
		"provider": "OpenAI",
		"model_id": "gpt-4o",
		"label": "GPT-4o",
		"description": "Fast multimodal OpenAI model.",
	},
]


def after_install():
	_ensure_role()
	_seed_settings()


def after_migrate():
	_ensure_role()
	_seed_settings()


def _ensure_role():
	if frappe.db.exists("Role", "GC AI User"):
		return
	frappe.get_doc(
		{
			"doctype": "Role",
			"role_name": "GC AI User",
			"desk_access": 1,
		}
	).insert(ignore_permissions=True)


def _seed_settings():
	"""
	Fill in defaults a brand-new GC AI Settings would already have from its
	DocField "default" — but existing installs don't get those retroactively
	when a migrate adds a new field, since defaults only apply at document
	creation. Runs on every migrate; each part is a no-op once set, so it's
	safe to call repeatedly and self-heals sites upgraded from an older
	gc_ai version.
	"""
	settings = frappe.get_single("GC AI Settings")
	dirty = False

	if not settings.models:
		for row in DEFAULT_MODELS:
			settings.append("models", {**row, "enabled": 1})
		dirty = True

	if not settings.effort:
		settings.effort = "Medium"
		dirty = True

	if not settings.history_limit:
		settings.history_limit = 20
		dirty = True

	if not settings.max_output_tokens:
		settings.max_output_tokens = 4096
		dirty = True

	if not dirty:
		return

	settings.flags.ignore_mandatory = True
	settings.save(ignore_permissions=True)
