import { createApp } from "vue";
import App from "./App.vue";

class GCAIApp {
	constructor({ page, wrapper }) {
		this.$wrapper = $(wrapper);
		this.page = page;
		this.init();
	}

	init() {
		let app = createApp(App);
		this.$gc_ai = app.mount(this.$wrapper.get(0));
	}
}

frappe.provide("frappe.ui");
frappe.ui.GCAIApp = GCAIApp;
export default GCAIApp;
