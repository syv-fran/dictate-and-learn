<script setup>
const props = defineProps({
  corrText: { type: String, required: true },
  isRadioFullSentence: { type: Boolean, required: true },
  context: { type: Object, required: true },
  recorder: { type: Object, required: true },
  soundRecord: { type: Function, required: true },
  soundStop: { type: Function, required: true },
});

const emit = defineEmits([
  "retry",
  "update:isRadioFullSentence",
]);

function retry() {
  const audio = document.getElementById(props.recorder.element);
  emit("retry", { blob: props.recorder.blob, audioSrc: audio.src });
}
</script>

<template>
  <div
    v-show="corrText !== ''"
    class="bg-white rounded-3 border border-2 border-slate-200 p-3 shadow-sm"
  >
    <div class="d-flex align-items-start justify-content-between rounded bg-white">
      <button
        class="btn btn-danger text-nowrap"
        @click="recorder.isRecordingNow ? soundStop() : soundRecord()"
      >
        <font-awesome-icon :icon="recorder.isRecordingNow ? 'circle-stop' : 'microphone'" />
        {{ recorder.isRecordingNow ? "Stop" : "ReRecord" }}
        <audio id="ReRecAudioPlayer"></audio>
      </button>
      Carefully repeat one of the options below.
      <div>
        <button
          class="btn btn-secondary px-4 text-nowrap"
          :disabled="!recorder.isAudioAvail"
          @click="retry"
        >
          <font-awesome-icon icon="circle-check" /> Retry
        </button>
      </div>
    </div>
    <div class="form-check">
      <input
        id="radio1"
        :checked="!isRadioFullSentence"
        class="form-check-input"
        type="radio"
        name="radioReRec"
        :value="false"
        @change="emit('update:isRadioFullSentence', false)"
      />
      <label class="form-check-label d-block text-wrap" for="radio1">
        &ldquo;{{ corrText }}&rdquo;
      </label>
    </div>
    <div class="form-check">
      <input
        id="radio2"
        :checked="isRadioFullSentence"
        class="form-check-input"
        type="radio"
        name="radioReRec"
        :value="true"
        @change="emit('update:isRadioFullSentence', true)"
      />
      <label class="form-check-label d-block text-wrap" for="radio2">
        &ldquo;{{ context.prefix }} {{ corrText }} {{ context.suffix }}&rdquo;
      </label>
    </div>
    </div>
</template>
