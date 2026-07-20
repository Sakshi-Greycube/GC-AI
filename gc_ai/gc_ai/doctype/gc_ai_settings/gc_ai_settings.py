# Copyright (c) 2026, GreyCube and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class GCAISettings(Document):
	def validate(self):
		if not self.enable_anthropic and not self.enable_openai:
			return

		provider_enabled = {"Anthropic": bool(self.enable_anthropic), "OpenAI": bool(self.enable_openai)}
		enabled_rows = [
			row for row in self._model_rows() if row.enabled and provider_enabled.get(row.provider)
		]
		enabled_ids = {row.provider_key for row in enabled_rows}

		if self.default_model and self.default_model not in enabled_ids:
			# Model list changed under the current default; fall back quietly instead
			# of blocking save, the client will re-populate the dropdown on refresh.
			self.default_model = ""

		if not self.default_model and enabled_rows:
			# First enabled row in table order (admins put their preferred default first).
			self.default_model = enabled_rows[0].provider_key

	def _model_rows(self):
		for row in self.models or []:
			row.provider_key = f"{row.provider}:{row.model_id}"
			yield row

	def get_enabled_models(self) -> list[dict]:
		"""Models available to end users: provider must be enabled AND the row enabled."""
		provider_enabled = {
			"Anthropic": bool(self.enable_anthropic),
			"OpenAI": bool(self.enable_openai),
		}
		out = []
		for row in self._model_rows():
			if row.enabled and provider_enabled.get(row.provider):
				out.append(
					{
						"key": row.provider_key,
						"provider": row.provider,
						"model_id": row.model_id,
						"label": row.label,
					}
				)
		return out

	def get_provider_api_key(self, provider: str) -> str:
		fieldname = "anthropic_api_key" if provider == "Anthropic" else "openai_api_key"
		key = self.get_password(fieldname, raise_exception=False)
		if not key:
			frappe.throw(
				_("No {0} API key configured in GC AI Settings.").format(provider),
				frappe.ValidationError,
			)
		return key
