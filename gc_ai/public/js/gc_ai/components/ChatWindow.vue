<script setup>
import { ref, watch, nextTick, computed } from "vue";
import MessageBubble from "./MessageBubble.vue";
import ToolCallCard from "./ToolCallCard.vue";
import ModelPicker from "./ModelPicker.vue";
import ChatInput from "./ChatInput.vue";

const props = defineProps({
	conversation: { type: Object, default: null },
	messages: { type: Array, default: () => [] },
	models: { type: Array, default: () => [] },
	loading: { type: Boolean, default: false },
	sending: { type: Boolean, default: false },
	streaming: { type: Object, default: () => ({ text: "", tools: [], thinking: "" }) },
	errorMessage: { type: String, default: "" },
});
const emit = defineEmits(["send", "change-model", "new-conversation"]);

const scrollArea = ref(null);
const isStreamingActive = computed(
	() => props.sending && (props.streaming.text || props.streaming.tools.length)
);

// Claude's real extended-thinking trace, live — trimmed to a single-line
// tail (not the start) so what's visible is always the most recent thought,
// not stale text scrolling off the front. Collapses newlines/whitespace
// since raw thinking is often multi-paragraph. Empty for OpenAI turns and
// any Anthropic turn thinking wasn't requested for — see anthropic_provider.
const thinkingPreview = computed(() => {
	const raw = (props.streaming.thinking || "").replace(/\s+/g, " ").trim();
	if (!raw) return "";
	const maxLen = 160;
	return raw.length > maxLen ? "…" + raw.slice(-maxLen) : raw;
});

function scrollToBottom() {
	nextTick(() => {
		if (scrollArea.value) {
			scrollArea.value.scrollTop = scrollArea.value.scrollHeight;
		}
	});
}

watch(() => props.messages.length, scrollToBottom);
watch(() => props.streaming.text, scrollToBottom);
watch(() => props.streaming.tools.length, scrollToBottom);
watch(thinkingPreview, scrollToBottom);
watch(
	() => props.conversation?.name,
	() => scrollToBottom()
);

function handleSend(text) {
	emit("send", text);
}

function toolCalls(msg) {
	return Array.isArray(msg.tool_calls) ? msg.tool_calls : [];
}
</script>

<template>
	<section class="gc-ai-chat">
		<header class="gc-ai-chat-header">
			<div class="gc-ai-chat-title">
				{{ conversation ? conversation.title || "New chat" : "GC AI" }}
			</div>
			<ModelPicker
				:models="models"
				:value="conversation ? conversation.model : ''"
				:disabled="sending"
				@change="(m) => $emit('change-model', m)"
			/>
		</header>

		<div class="gc-ai-messages" ref="scrollArea">
			<div v-if="!conversation && !loading" class="gc-ai-welcome">
				<div class="gc-ai-welcome-badge">GC AI</div>
				<h2>Chat with your ERP</h2>
				<p>
					Ask questions or ask me to look up, create, or update records &mdash;
					I only see and touch what <b>you</b> have permission to.
				</p>
				<button class="gc-ai-new-btn" @click="$emit('new-conversation')">
					Start a new chat
				</button>
			</div>

			<div v-else-if="loading" class="gc-ai-boot">
				<div class="gc-ai-spinner"></div>
			</div>

			<template v-else>
				<template v-for="msg in messages" :key="msg.name">
					<MessageBubble role="User" :content="msg.prompt" />
					<ToolCallCard
						v-for="(call, i) in toolCalls(msg)"
						:key="msg.name + '-tool-' + i"
						:name="call.tool_name"
						:input="call.input_json"
						:result="call.result_json"
						:is-error="!!call.is_error"
					/>
					<MessageBubble
						v-if="msg.response"
						role="Assistant"
						:content="msg.response"
						:is-error="!!msg.is_error"
					/>
				</template>

				<template v-if="isStreamingActive">
					<ToolCallCard
						v-for="t in streaming.tools"
						:key="t.id"
						:name="t.name"
						:input="t.input"
						:result="t.result"
						:is-error="t.result && !t.result.success"
						:running="t.status === 'running'"
					/>
					<MessageBubble
						v-if="streaming.text"
						role="Assistant"
						:content="streaming.text"
						:live="true"
					/>
				</template>

				<div v-else-if="sending && thinkingPreview" class="gc-ai-thinking-status">
					<span class="gc-ai-thinking-icon">✦</span>
					<span class="gc-ai-thinking-text">{{ thinkingPreview }}</span>
				</div>

				<div v-else-if="sending" class="gc-ai-thinking">
					<span class="gc-ai-dot"></span>
					<span class="gc-ai-dot"></span>
					<span class="gc-ai-dot"></span>
				</div>
			</template>
		</div>

		<div v-if="errorMessage" class="gc-ai-error-banner">{{ errorMessage }}</div>

		<ChatInput :disabled="sending" @send="handleSend" />
	</section>
</template>
