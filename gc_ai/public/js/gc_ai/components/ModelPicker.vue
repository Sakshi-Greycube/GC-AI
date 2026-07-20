<script setup>
const props = defineProps({
	models: { type: Array, default: () => [] },
	value: { type: String, default: "" },
	disabled: { type: Boolean, default: false },
});
const emit = defineEmits(["change"]);

function onChange(event) {
	emit("change", event.target.value);
}
</script>

<template>
	<select class="gc-ai-model-picker" :value="value" :disabled="disabled" @change="onChange">
		<option v-if="!models.length" value="">No models configured</option>
		<option v-for="m in models" :key="m.key" :value="m.key">{{ m.label }}</option>
	</select>
</template>
