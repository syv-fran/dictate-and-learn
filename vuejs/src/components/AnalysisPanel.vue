<script setup>
import PhonemePanel from "./PhonemePanel.vue";

defineProps({
  isTipSelected: { type: Function, required: true },
  panelMinimized: { type: Object, required: true },
  readings: { type: Object, required: true },
  tips: { type: Array, required: true },
});
const emit = defineEmits([
  "clear-selection",
  "highlight-tip",
  "message",
  "select-phoneme",
  "select-tip",
  "update-minimized",
]);

const panelConfigs = [
  {
    key: "best",
    title: "Best Guess",
    audioTitle: "Computer Pronouncing Its Best Guess",
    audioLabel: "Play Synth of Best Guess",
  },
  {
    key: "corr",
    title: "Correct Answer",
    audioTitle: "Computer Pronouncing Correct Text",
    audioLabel: "Play Synth of Correct",
  },
  {
    key: "raw",
    title: "Raw Answer",
    audioTitle: "Computer Pronouncing What It Heard",
    audioLabel: "Play Raw",
  },
];
</script>

<template>
  <table v-if="tips.length" class="table table-sm table-borderless w-auto tip-table">
    <thead>
      <tr>
        <th scope="col">Tip</th>
        <th scope="col" class="text-end">Confidence</th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(tip, index) in tips" :key="`tip-${index}`">
        <td>
          <span
            class="tip-text"
            role="button"
            tabindex="0"
            :aria-label="'Look up phonemes for tip: ' + tip[0]"
            :aria-pressed="isTipSelected(tip)"
            @mouseenter="emit('highlight-tip', tip)"
            @click.stop="emit('select-tip', tip)"
            @keydown.enter.stop.prevent="emit('select-tip', tip)"
            @keydown.space.stop.prevent="emit('select-tip', tip)"
          >
            <font-awesome-icon
              icon="triangle-exclamation"
              :class="tip[1] >= 0.5 ? 'tip-caution-high' : 'tip-caution-low'"
              aria-hidden="true"
            />
            <span>{{ tip[0] }}</span>
          </span>
        </td>
        <td class="text-end">{{ Number(tip[1].toFixed(2)) }}</td>
      </tr>
    </tbody>
  </table>

  <PhonemePanel
    v-for="panelConfig in panelConfigs"
    :key="panelConfig.key"
    v-show="readings[panelConfig.key].list.length > 0"
    :panel-key="panelConfig.key"
    :panel-title="panelConfig.title"
    :audio-title="panelConfig.audioTitle"
    :audio-label="panelConfig.audioLabel"
    :panel="readings[panelConfig.key]"
    :minimized="panelMinimized[panelConfig.key]"
    @clear-selection="emit('clear-selection', $event)"
    @message="emit('message', $event)"
    @select-phoneme="emit('select-phoneme', $event)"
    @update:minimized="emit('update-minimized', $event)"
  />
</template>

<style scoped>
.tip-table {
  margin-bottom: 0.25rem;
}

.tip-table > :not(caption) > * > * {
  padding-top: 0.1rem;
  padding-bottom: 0.1rem;
}

.tip-text {
  cursor: pointer;
  line-height: 1.2;
  user-select: text;
}

.tip-text svg {
  margin-right: 0.25rem;
  font-size: 0.75rem;
}

.tip-caution-high {
  color: #dc3545;
}

.tip-caution-low {
  color: #d97706;
}
</style>
