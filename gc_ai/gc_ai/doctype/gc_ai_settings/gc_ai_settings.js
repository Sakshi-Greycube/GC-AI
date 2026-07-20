// Copyright (c) 2026, GreyCube and contributors
// For license information, please see license.txt

frappe.ui.form.on("GC AI Settings", {
	refresh(frm) {
		refresh_default_model_options(frm);
	},
	enable_anthropic(frm) {
		refresh_default_model_options(frm);
	},
	enable_openai(frm) {
		refresh_default_model_options(frm);
	},
});

frappe.ui.form.on("GC AI Model", {
	models_add: refresh_default_model_options_from_grid,
	models_remove: refresh_default_model_options_from_grid,
	provider: refresh_default_model_options_from_grid,
	model_id: refresh_default_model_options_from_grid,
	label: refresh_default_model_options_from_grid,
	enabled: refresh_default_model_options_from_grid,
});

function refresh_default_model_options_from_grid(frm) {
	refresh_default_model_options(frm);
}

function refresh_default_model_options(frm) {
	const provider_enabled = {
		Anthropic: !!frm.doc.enable_anthropic,
		OpenAI: !!frm.doc.enable_openai,
	};

	const options = (frm.doc.models || [])
		.filter((row) => row.enabled && provider_enabled[row.provider] && row.model_id)
		.map((row) => ({
			value: `${row.provider}:${row.model_id}`,
			label: `${row.label || row.model_id} (${row.provider})`,
		}));

	frm.set_df_property("default_model", "options", [
		{ value: "", label: "" },
		...options,
	]);
	frm.refresh_field("default_model");
}
