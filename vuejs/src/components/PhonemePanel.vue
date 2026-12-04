<script setup>
import { useAudioPlayback } from "../composables/useAudioPlayback.js";

const PHONWIDTH = 60;

defineProps({
  audioLabel: { type: String, required: true },
  audioTitle: { type: String, required: true },
  minimized: { type: Boolean, required: true },
  panel: { type: Object, required: true },
  panelKey: { type: String, required: true },
  panelTitle: { type: String, required: true },
});
const emit = defineEmits(["clear-selection", "message", "select-phoneme", "update:minimized"]);
const { playAudioInside } = useAudioPlayback(message => emit("message", message));

function selectPhoneme(phoneme, index, panelKey) {
  emit("select-phoneme", { phoneme, index, panelKey });
}
</script>

<template>
  <div
    class="bg-white rounded-3 border border-2 border-slate-200 shadow-sm position-relative mb-2"
    @click="emit('clear-selection', panelKey)"
  >
    <div class="container analysis-panel-header">
      <h5 class="mb-0">{{ panelTitle }}</h5>
      <span class="analysis-panel-text">{{ panel.text }}</span>
      <button
        class="btn btn-secondary analysis-panel-synth"
        :title="audioTitle"
        :aria-label="audioLabel"
        @click.stop="playAudioInside"
      >
        <font-awesome-icon icon="circle-play" />
        <audio :id="`${panel.idPrefix}.AudioPlayer`"></audio>
        Synth
      </button>
    </div>
    <button
      type="button"
      class="analysis-panel-minimize btn btn-sm btn-link text-secondary"
      :aria-label="minimized ? `Expand ${panelTitle}` : `Minimize ${panelTitle}`"
      :title="minimized ? `Expand ${panelTitle}` : `Minimize ${panelTitle}`"
      @click.stop="emit('update:minimized', { panelKey, value: !minimized })"
    >
      <font-awesome-icon :icon="minimized ? 'plus' : 'minus'" />
    </button>
    <div v-show="!minimized" class="container phon-row">
      <div
        v-for="(phoneme, index) in panel.list"
        :key="`${panelKey}-${index}`"
        class="col myletter"
        :style="{ flex: '0 0 ' + phoneme.width * PHONWIDTH + 'rem' }"
        role="button"
        tabindex="0"
        :aria-label="'Look up phoneme ' + (phoneme.text || 'silence')"
        :aria-pressed="index === panel.active"
        @click.stop="selectPhoneme(phoneme.text, index, panelKey)"
        @keydown.enter.stop.prevent="selectPhoneme(phoneme.text, index, panelKey)"
        @keydown.space.stop.prevent="selectPhoneme(phoneme.text, index, panelKey)"
      >
        <div
          v-for="(brick, brickIndex) in phoneme.bricks"
          :key="`${panelKey}-${index}-${brickIndex}`"
          class="row"
          :class="brick"
          :title="phoneme.score"
        ></div>
        <div
          :class="index === panel.active
            ? 'myphoneme-active'
            : phoneme.text === '' ? 'myphoneme-blank' : 'myphoneme'"
        >
          {{ phoneme.text }}
        </div>
      </div>
    </div>
    <div v-show="!minimized && panel.active >= 0" @click.stop="">
      <div class="container d-flex flex-nowrap justify-content-between align-items-center">
        <div>{{ panel.info }}</div>
        <div class="text-end">
          <a :id="`${panel.idPrefix}.Dict`" href="" target="wikiTab">Wikipedia</a>
          <button
            class="btn btn-secondary"
            title="Wikipedia Sample Recording"
            aria-label="Play from Wikipedia"
            @click.stop="playAudioInside"
          >
            <font-awesome-icon icon="circle-play" />Wiki
            <audio :id="`${panel.idPrefix}.WAudio1`"></audio>
          </button>
          <button
            v-show="panel.nButtons > 1"
            class="btn btn-secondary"
            title="Wikipedia Sample Recording 2"
            aria-label="Play from Wikipedia 2"
            @click.stop="playAudioInside"
          >
            <font-awesome-icon icon="circle-play" />(2)
            <audio :id="`${panel.idPrefix}.WAudio2`"></audio>
          </button>
          <button
            v-show="panel.nButtons > 2"
            class="btn btn-secondary"
            title="Wikipedia Sample Recording 3"
            aria-label="Play from Wikipedia 3"
            @click.stop="playAudioInside"
          >
            <font-awesome-icon icon="circle-play" />(3)
            <audio :id="`${panel.idPrefix}.WAudio3`"></audio>
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.analysis-panel-header {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr) auto;
  align-items: center;
}

.analysis-panel-text {
  min-width: 0;
  text-align: center;
}

.analysis-panel-synth {
  justify-self: end;
  margin-right: 2.75rem;
}

.analysis-panel-minimize {
  position: absolute;
  top: 0.1rem;
  right: 0.2rem;
  padding: 0.1rem 0.25rem;
  font-size: 0.75rem;
  line-height: 1;
  z-index: 1;
}

.brickfill {
  width: auto;
  height: 6px;
  background-color: #2a66ff;
  margin: 2px;
}

.brickempty {
  width: auto;
  height: 6px;
  margin: 2px;
}

.myletter {
  min-width: 0;
  overflow: hidden;
}

.myphoneme {
  background-color: #e2e8f0;
  text-align: center;
  border-style: solid;
  border-color: #e2e8f0;
  font-weight: bold;
  margin: 2px;
}

.myphoneme-blank {
  background-color: white;
  border-style: solid;
  border-color: white;
  margin: 2px;
}

.myphoneme-active {
  background-color: #e2e8f0;
  border-style: solid;
  border-color: #303030;
  text-align: center;
  font-weight: bold;
  margin: 2px;
}

.myphoneme:hover {
  background-color: #adb0b4;
  margin: 2px;
}

.phon-row {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-start;
  width: 100%;
}
</style>
