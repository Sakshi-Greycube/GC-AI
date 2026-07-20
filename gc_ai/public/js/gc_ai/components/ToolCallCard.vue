<script setup>
import { ref, computed } from "vue";

const props = defineProps({
	name: { type: String, default: "" },
	input: { type: [String, Object], default: null },
	result: { type: [String, Object], default: null },
	isError: { type: Boolean, default: false },
	running: { type: Boolean, default: false },
});

const open = ref(false);

function asJson(value) {
	if (value == null) return "";
	if (typeof value === "string") {
		try {
			return JSON.stringify(JSON.parse(value), null, 2);
		} catch (e) {
			return value;
		}
	}
	try {
		return JSON.stringify(value, null, 2);
	} catch (e) {
		return String(value);
	}
}

const inputText = computed(() => asJson(props.input));
const resultText = computed(() => asJson(props.result));

const statusLabel = computed(() => {
	if (props.running) return "Running…";
	if (props.isError) return "Failed";
	return "Done";
});
</script>

<template>
	<div class="gc-ai-tool-card" :class="{ 'gc-ai-tool-error': isError, 'gc-ai-tool-running': running }">
		<button class="gc-ai-tool-header" @click="open = !open">
			<span class="gc-ai-tool-caret" :class="{ open }">&#9656;</span>
			<span class="gc-ai-tool-icon">&#9881;</span>
			<span class="gc-ai-tool-name">{{ name }}</span>
			<span class="gc-ai-tool-status">{{ statusLabel }}</span>
		</button>
		<div v-if="open" class="gc-ai-tool-body">
			<div class="gc-ai-tool-block">
				<div class="gc-ai-tool-block-label">Input</div>
				<pre>{{ inputText }}</pre>
			</div>
			<div v-if="resultText" class="gc-ai-tool-block">
				<div class="gc-ai-tool-block-label">Result</div>
				<pre>{{ resultText }}</pre>
			</div>
		</div>
	</div>
</template>
