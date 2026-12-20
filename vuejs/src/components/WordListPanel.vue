<script setup>
import { onMounted } from "vue";
import { useAudioPlayback } from "../composables/useAudioPlayback.js";

const props = defineProps({
  correctText: { type: String, required: true },
  currentSeg: { type: Object, required: true },
  isAnalyzing: { type: Boolean, required: true },
  isOnlyPartialWords: { type: Boolean, required: true },
  wordsList: { type: Array, required: true },
  correctWordsList: { type: Function, required: true },
  toggleAndUpdateSeg: { type: Function, required: true },
  wordListReset: { type: Function, required: true },
  wordListToClipboard: { type: Function, required: true },
});
const emit = defineEmits(["analyze", "message", "update:correctText"]);
const { initDynamicClip, playAudioInside } =
  useAudioPlayback(message => emit("message", message));

onMounted(() => initDynamicClip(props.currentSeg));
</script>

<template>
  <div
    v-show="wordsList.length > 0"
    class="bg-white rounded-3 border border-2 border-slate-200 shadow-sm word-list-panel"
  >
    <span>
      {{ isOnlyPartialWords ? "Click to correct words, or wait for analysis:" : "Click on words to analyze and correct:" }}
    </span>
    <button
      class="btn btn-secondary myclearbutton"
      title="Copy to Clipboard"
      aria-label="Copy to Clipboard"
      @click="wordListToClipboard"
    >
      <font-awesome-icon icon="copy" />
    </button>
    <button
      class="btn btn-secondary myclearbutton"
      title="Clear Selection"
      aria-label="Clear Selection"
      @click="wordListReset"
    >
      <font-awesome-icon icon="circle-xmark" />
    </button>
    <div class="container" style="flex-wrap: wrap; min-height: 120px">
      <button
        v-for="(word, index) in wordsList"
        :key="`w-${index}`"
        class="px-2.5 py-2.5 rounded-3 fw-bold border text-start align-items-center gap-2 select-none"
        :class="word.active ? 'token-btn-active' :
          word.disabled ? 'token-btn-disabled' : word.unlikely ? 'token-btn-unlikely' : 'token-btn'"
        :aria-pressed="Boolean(word.active)"
        @click="toggleAndUpdateSeg(word)"
      >
        {{ word.disabled ? word.correction : word.text }}
      </button>
    </div>
  </div>

  <div
    v-show="currentSeg.text"
    class="bg-white container rounded-3 border border-2 border-slate-200 shadow-sm"
  >
    <label for="corrText">Correction for <strong>{{ currentSeg.text }} </strong>:</label>
    <div class="hstack gap-1">
      <input
        id="corrText"
        :value="correctText"
        type="text"
        name="corrText"
        class="form-control"
        :placeholder="currentSeg.text"
        @input="emit('update:correctText', $event.target.value)"
      />
      <button
        class="btn btn-primary"
        :disabled="isOnlyPartialWords || isAnalyzing"
        @click="emit('analyze')"
      >
        {{ isAnalyzing ? "Analyzing..." : "Analyze" }}
      </button>
      <button
        class="btn btn-secondary"
        :disabled="(correctText === '' && !currentSeg.more)"
        @click="correctWordsList"
      >
        Continue
      </button>
      <button
        class="text-nowrap btn btn-secondary"
        title="Clip From Original Audio"
        aria-label="Selected Audio Clip"
        @click="playAudioInside"
      >
        <font-awesome-icon icon="circle-play" />
        <audio id="segAudioPlayer"></audio>
        Clip
      </button>
    </div>
  </div>
</template>

<style scoped>
.word-list-panel {
  margin-top: 10px;
}

.token-btn {
  background-color: #f8fafc !important;
  border-color: #e2e8f0 !important;
  color: #334155 !important;
  transition: all 0.15s ease-in-out;
  margin: 2px;
}

.token-btn-unlikely {
  background-color: #f8fafc !important;
  border-color: #e2e8f0 !important;
  color: #8f8f8f !important;
  font-style: italic;
  margin: 2px;
}

.token-btn:hover {
  background-color: #f1f5f9 !important;
  border-color: #cbd5e1 !important;
  color: #0f172a !important;
}

.token-btn-active {
  background-color: #4f46e5 !important;
  border-color: #4f46e5 !important;
  color: #ffffff !important;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
  transition: all 0.15s ease-in-out;
  margin: 2px;
}

.token-btn-disabled {
  background-color: #ffffff !important;
  border-color: #ffffff !important;
  color: green !important;
  box-shadow: none;
  transition: none;
  margin: 0;
}

.token-btn-active:hover {
  background-color: #4338ca !important;
  border-color: #4338ca !important;
  color: #ffffff !important;
}

.myclearbutton {
  float: right;
}
</style>
