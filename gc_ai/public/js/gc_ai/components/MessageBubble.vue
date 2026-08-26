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

// Same helper that renders the top-right navbar avatar: profile photo if the
// user has one set, otherwise a colored initials circle. avatar-small is a
// built-in Frappe size class that's already exactly 28x28, matching
// .gc-ai-avatar-bot's size, so no extra sizing CSS is needed here.
const userAvatarHtml = computed(() => {
	try {
		return frappe.avatar(frappe.session.user, "avatar-small");
	} catch (e) {
		return "";
	}
});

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
		<div v-if="isUser" class="gc-ai-user-avatar" v-html="userAvatarHtml"></div>
		<div v-else class="gc-ai-avatar gc-ai-avatar-bot">AI</div>
		<div class="gc-ai-bubble" :class="{ 'gc-ai-bubble-user': isUser, 'gc-ai-bubble-error': isError }">
			<div class="gc-ai-bubble-content" v-html="html"></div>
			<span v-if="live" class="gc-ai-cursor"></span>
		</div>
	</div>
</template>
