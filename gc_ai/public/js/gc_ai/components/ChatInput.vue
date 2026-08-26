<script setup>
import { ref, nextTick } from "vue";

const props = defineProps({
	disabled: { type: Boolean, default: false },
});
const emit = defineEmits(["send"]);

const text = ref("");
const textarea = ref(null);

function resize() {
	nextTick(() => {
		if (!textarea.value) return;
		textarea.value.style.height = "auto";
		textarea.value.style.height = Math.min(textarea.value.scrollHeight, 200) + "px";
	});
}

function submit() {
	const value = text.value.trim();
	if (!value || props.disabled) return;
	emit("send", value);
	text.value = "";
	resize();
}

function onKeydown(event) {
	if (event.key === "Enter" && !event.shiftKey) {
		event.preventDefault();
		submit();
	}
}
</script>

<template>
	<div class="gc-ai-input-wrap">
		<div class="gc-ai-input-bar">
			<textarea
				ref="textarea"
				v-model="text"
				class="gc-ai-input"
				rows="1"
				placeholder="Message GC AI… (Shift+Enter for a new line)"
				:disabled="disabled"
				@input="resize"
				@keydown="onKeydown"
			></textarea>
			<button class="gc-ai-send-btn" :disabled="disabled || !text.trim()" @click="submit">
				<svg width="16" height="16" viewBox="0 0 16 16" fill="none">
					<path d="M2 8h11M8 2l6 6-6 6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
				</svg>
			</button>
		</div>
		<div class="gc-ai-disclaimer">GC AI can make mistakes. Check important info.</div>
	</div>
</template>
