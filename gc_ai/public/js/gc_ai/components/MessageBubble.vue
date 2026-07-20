<script setup>
import { computed } from "vue";
import showdown from "showdown";

// frappe.markdown() instantiates showdown with zero options, so GFM tables
// (and a few other things AI answers commonly use) never render — they come
// back as flattened pipe-delimited text. Use our own converter instead.
const converter = new showdown.Converter({
	tables: true,
	strikethrough: true,
	tasklists: true,
	simplifiedAutoLink: true,
	openLinksInNewWindow: true,
	simpleLineBreaks: true,
});

const props = defineProps({
	role: { type: String, required: true },
	content: { type: String, default: "" },
	isError: { type: Boolean, default: false },
	live: { type: Boolean, default: false },
});

const isUser = computed(() => props.role === "User");

const html = computed(() => {
	if (!props.content) return "";
	try {
		return converter.makeHtml(props.content);
	} catch (e) {
		return frappe.utils.escape_html(props.content);
	}
});
</script>

<template>
	<div class="gc-ai-row" :class="{ 'gc-ai-row-user': isUser }">
		<div class="gc-ai-avatar" :class="isUser ? 'gc-ai-avatar-user' : 'gc-ai-avatar-bot'">
			{{ isUser ? "" : "AI" }}
		</div>
		<div class="gc-ai-bubble" :class="{ 'gc-ai-bubble-user': isUser, 'gc-ai-bubble-error': isError }">
			<div class="gc-ai-bubble-content" v-html="html"></div>
			<span v-if="live" class="gc-ai-cursor"></span>
		</div>
	</div>
</template>
