<script setup>
import { ref, reactive, onMounted, onBeforeUnmount } from "vue";
import ConversationSidebar from "./components/ConversationSidebar.vue";
import ChatWindow from "./components/ChatWindow.vue";

const conversations = ref([]);
const activeConversation = ref(null);
const messages = ref([]);
const models = ref([]);
const defaultModel = ref("");

const bootLoading = ref(true);
const messagesLoading = ref(false);
const sending = ref(false);
const errorMessage = ref("");

const streaming = reactive({ text: "", tools: [] });

let subscribedTo = null;

function call(method, args = {}) {
	return frappe.call({ method: `gc_ai.api.chat.${method}`, args }).then((r) => r.message);
}

function onChunk(event) {
	if (event.type === "text_delta") {
		streaming.text += event.text;
	} else if (event.type === "tool_call_start") {
		streaming.tools.push({
			id: event.id,
			name: event.name,
			input: event.input,
			status: "running",
		});
	} else if (event.type === "tool_call_end") {
		const tool = streaming.tools.find((t) => t.id === event.id);
		if (tool) {
			tool.result = event.result;
			tool.status = "done";
		}
	}
}

function subscribe(conversationName) {
	unsubscribe();
	subscribedTo = conversationName;
	frappe.realtime.on(`gc_ai:chunk:${conversationName}`, onChunk);
}

function unsubscribe() {
	if (subscribedTo) {
		frappe.realtime.off(`gc_ai:chunk:${subscribedTo}`, onChunk);
		subscribedTo = null;
	}
}

async function loadConfig() {
	const cfg = await call("get_chat_config");
	models.value = cfg.models || [];
	defaultModel.value = cfg.default_model || "";
}

async function loadConversations() {
	conversations.value = (await call("list_conversations")) || [];
}

async function selectConversation(conv) {
	activeConversation.value = conv;
	subscribe(conv.name);
	messagesLoading.value = true;
	errorMessage.value = "";
	try {
		messages.value = (await call("get_messages", { conversation: conv.name })) || [];
	} finally {
		messagesLoading.value = false;
	}
}

async function newConversation() {
	const model = activeConversation.value?.model || defaultModel.value;
	const conv = await call("new_conversation", { model });
	conversations.value.unshift({
		name: conv.name,
		title: conv.title,
		model: conv.model,
		modified: frappe.datetime.now_datetime(),
	});
	await selectConversation(conv);
}

async function deleteConversation(conv) {
	await call("delete_conversation", { conversation: conv.name });
	conversations.value = conversations.value.filter((c) => c.name !== conv.name);
	if (activeConversation.value?.name === conv.name) {
		unsubscribe();
		activeConversation.value = null;
		messages.value = [];
		if (conversations.value.length) {
			await selectConversation(conversations.value[0]);
		}
	}
}

async function changeModel(model) {
	if (!activeConversation.value) return;
	activeConversation.value.model = model;
	const row = conversations.value.find((c) => c.name === activeConversation.value.name);
	if (row) row.model = model;
}

async function sendMessage(text) {
	if (!text || !text.trim()) return;

	if (!activeConversation.value) {
		await newConversation();
	}
	const conv = activeConversation.value;

	messages.value.push({
		name: `local-${Date.now()}`,
		prompt: text,
		response: "",
		tool_calls: [],
	});

	sending.value = true;
	errorMessage.value = "";
	streaming.text = "";
	streaming.tools = [];

	try {
		const result = await call("send_message", {
			conversation: conv.name,
			content: text,
			model: conv.model,
		});

		messages.value = (await call("get_messages", { conversation: conv.name })) || [];

		if (result.title && conv.title !== result.title) {
			conv.title = result.title;
			const row = conversations.value.find((c) => c.name === conv.name);
			if (row) row.title = result.title;
		}
		if (result.error) {
			errorMessage.value = result.error;
		}
	} catch (e) {
		errorMessage.value = e?.message || "Something went wrong talking to the AI.";
	} finally {
		sending.value = false;
		streaming.text = "";
		streaming.tools = [];
	}
}

onMounted(async () => {
	try {
		await loadConfig();
		await loadConversations();
		if (conversations.value.length) {
			await selectConversation(conversations.value[0]);
		}
	} catch (e) {
		errorMessage.value = e?.message || "Failed to load GC AI.";
	} finally {
		bootLoading.value = false;
	}
});

onBeforeUnmount(() => unsubscribe());
</script>

<template>
	<div class="gc-ai-root">
		<div v-if="bootLoading" class="gc-ai-boot">
			<div class="gc-ai-spinner"></div>
			<span>Loading GC AI…</span>
		</div>
		<template v-else>
			<ConversationSidebar
				:conversations="conversations"
				:active="activeConversation"
				@select="selectConversation"
				@new-conversation="newConversation"
				@delete="deleteConversation"
			/>
			<ChatWindow
				:conversation="activeConversation"
				:messages="messages"
				:models="models"
				:loading="messagesLoading"
				:sending="sending"
				:streaming="streaming"
				:error-message="errorMessage"
				@send="sendMessage"
				@change-model="changeModel"
				@new-conversation="newConversation"
			/>
		</template>
	</div>
</template>
