frappe.pages["gc-ai"].on_page_load = function (wrapper) {
	frappe.ui.make_app_page({
		parent: wrapper,
		title: __(""),
		single_column: true,
	});
	wrapper.page.wrapper.addClass("gc-ai-page-wrapper");
	wrapper.page.wrapper
		.find(".page-title .title-area")
		.prepend(
			'<img class="gc-ai-header-logo" src="/assets/gc_ai/images/greycube_logo.png" alt="GreyCube">'
		);

	// .gc-ai-root fills exactly "viewport minus every header above it" so
	// only .gc-ai-messages / .gc-ai-conv-list scroll internally, never the
	// whole page — but that only works if it knows the *real* height of
	// Frappe's page-head bar. It used to assume a fixed 56px, which broke
	// the instant the logo (taller than a bare title) was added: page-head
	// grew past 56px, .gc-ai-root's calc() came out too tall, and the whole
	// page started scrolling instead.
	//
	// A single getBoundingClientRect() call right here isn't reliable either
	// — on_page_load can fire before the page is actually laid out/visible,
	// which reads back as 0px and, since that's a real (if wrong) value not
	// an unset one, overrides the CSS fallback and makes things *worse* than
	// the original hardcoded guess. ResizeObserver re-fires whenever
	// .page-head's real rendered size actually changes for any reason
	// (becoming visible, window resize, content change), so it self-corrects
	// regardless of when that happens instead of guessing a "safe" moment.
	sync_header_height(wrapper);
};

function sync_header_height(wrapper) {
	const page_head = wrapper.page.wrapper.find(".page-head")[0];
	if (!page_head) return;

	const apply = () => {
		const height = page_head.getBoundingClientRect().height;
		if (height > 0) {
			wrapper.page.wrapper[0].style.setProperty("--gc-ai-page-head-height", `${height}px`);
		}
	};

	apply();
	if (window.ResizeObserver) {
		new ResizeObserver(apply).observe(page_head);
	} else {
		window.addEventListener("resize", apply);
	}
}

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
