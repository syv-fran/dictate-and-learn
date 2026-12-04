<script setup>
import { nextTick, ref, watch } from "vue";

const props = defineProps({
  messages: { type: Array, required: true },
});
const scrollContainer = ref(null);

watch(
  () => props.messages,
  async () => {
    await nextTick();
    scrollContainer.value.scrollTop = scrollContainer.value.scrollHeight;
  },
  { deep: true, flush: "post" },
);
</script>

<template>
  <div class="bg-light w-100 rounded-3 border border-2 border-slate-200 shadow-sm">
    <p>Server Info:</p>
    <div
      ref="scrollContainer"
      class="bg-light overflow-y-scroll w-100"
      style="height: 120px; scroll-behavior: smooth;"
    >
      <div
        v-for="(message, index) in messages"
        :key="`mess-${index}`"
        class="text-muted font-monospace small ps-1 lh-1"
      >
        {{ message }}
      </div>
    </div>
  </div>
</template>
