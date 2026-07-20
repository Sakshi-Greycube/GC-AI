<script setup>
defineProps({
	conversations: { type: Array, default: () => [] },
	active: { type: Object, default: null },
});
const emit = defineEmits(["select", "new-conversation", "delete"]);

function onDelete(conv, event) {
	event.stopPropagation();
	frappe.confirm(
		__("Delete this conversation? This cannot be undone."),
		() => emit("delete", conv)
	);
}
</script>

<template>
	<aside class="gc-ai-sidebar">
		<button class="gc-ai-new-btn" @click="$emit('new-conversation')">
			<span class="gc-ai-new-icon">+</span>
			<span>New chat</span>
		</button>

		<div class="gc-ai-conv-list">
			<div v-if="!conversations.length" class="gc-ai-empty-hint">
				No conversations yet. Start one above.
			</div>
			<div
				v-for="conv in conversations"
				:key="conv.name"
				class="gc-ai-conv-row"
				:class="{ active: active && active.name === conv.name }"
				@click="$emit('select', conv)"
			>
				<span class="gc-ai-conv-title">{{ conv.title || "New chat" }}</span>
				<button class="gc-ai-conv-delete" title="Delete" @click="onDelete(conv, $event)">
					&times;
				</button>
			</div>
		</div>
	</aside>
</template>
