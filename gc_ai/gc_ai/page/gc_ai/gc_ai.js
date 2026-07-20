frappe.pages["gc-ai"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: __("GC AI"),
		single_column: true,
	});
	wrapper.page.wrapper.addClass("gc-ai-page-wrapper");
};

frappe.pages["gc-ai"].on_page_show = function (wrapper) {
	load_gc_ai(wrapper);
};

function load_gc_ai(wrapper) {
	const $parent = $(wrapper).find(".layout-main-section");
	$parent.empty();

	frappe.require("gc_ai.bundle.js").then(() => {
		frappe.gc_ai_app = new frappe.ui.GCAIApp({
			wrapper: $parent,
			page: wrapper.page,
		});
	});
}
