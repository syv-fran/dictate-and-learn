<script setup>
const props = defineProps({
  apiHost: { type: String, required: true },
  dialect: { type: String, required: true },
  isRecognizing: { type: Boolean, required: true },
  model: { type: String, required: true },
  presetFile: { type: String, required: true },
  recorder: { type: Object, required: true },
  clearAudio: { type: Function, required: true },
  loadAudio: { type: Function, required: true },
  soundPause: { type: Function, required: true },
  soundRecord: { type: Function, required: true },
  soundStop: { type: Function, required: true },
});
const emit = defineEmits(["recognize", "update:dialect", "update:model"]);

function makePreset() {
  const presetPath = `${props.apiHost}/static/${props.presetFile}`;
  const audio = document.getElementById(props.recorder.element);
  if (props.recorder.isAudioAvail && audio.src !== presetPath) {
    const ok = confirm("Clear existing recording?");
    if (!ok) { return; }
  }
  props.clearAudio();
  props.loadAudio(presetPath);
  emit("recognize", {
    blob: null,
    dialect: props.dialect,
    model: props.model,
    isPreset: true,
  });
}
</script>

<template>
  <div class="bg-white rounded-3 border border-2 border-slate-200 shadow-sm">
    <div class="container-fluid px-1 text-center justify-content-center">
      <h2 class="text-center">Record Audio</h2>
      <div class="row pb-1 mx-0 justify-content-center">
        <div class="col-auto">
          <label for="dialectselect">Language:</label>
        </div>
        <div class="col-auto">
          <select
            id="dialectselect"
            class="form-select-sm"
            :value="dialect"
            @change="emit('update:dialect', $event.target.value)"
          >
            <option value="">Automatic</option>
            <option value="pt-PT">Portuguese (European)</option>
            <option value="pt">Portuguese (Uncalibrated)</option>
            <option value="en-GB">English (Great Britain)</option>
            <option value="en-US">English (US)</option>
            <option value="en">English (Uncalibrated)</option>
          </select>
        </div>
        <div class="col-auto">
          <label for="modelselect">Model size:</label>
        </div>
        <div class="col-auto">
          <select
            id="modelselect"
            class="form-select-sm"
            :value="model"
            @change="emit('update:model', $event.target.value)"
          >
            <option value="tiny">Tiny</option>
            <option value="small">Small</option>
            <option value="large-v3-turbo">Large Turbo</option>
          </select>
        </div>
      </div>
      <div class="myaudio">
        <div v-if="recorder.isRecordingNow">RECORDING</div>
        <div v-else-if="recorder.isRecordingPaused">PAUSED</div>
        <div v-show="recorder.isAudioAvail">
          <audio
            id="RecAudioPlayer"
            aria-label="User Audio Recording"
            preload="none"
            controls
          />
        </div>
      </div>
      <p class="text-center">
        <button
          class="btn btn-secondary"
          :disabled="!recorder.isAudioAvail && !recorder.isRecordingPaused"
          @click="clearAudio"
        >
          <font-awesome-icon icon="circle-xmark" /> Clear
        </button>
        <button
          class="btn btn-danger"
          @click="recorder.isRecordingNow ? soundPause() : soundRecord()"
        >
          <font-awesome-icon :icon="recorder.isRecordingNow ? 'circle-pause' : 'microphone'" />
          {{ recorder.isRecordingNow ? "Pause" : "Record" }}
        </button>
        <button
          class="btn btn-secondary"
          :disabled="!recorder.isRecordingNow && !recorder.isRecordingPaused"
          @click="soundStop"
        >
          <font-awesome-icon icon="circle-stop" /> Stop
        </button>
        <button
          class="btn btn-secondary"
          :disabled="!recorder.isAudioAvail"
          @click="emit('recognize', {
            blob: recorder.blob,
            dialect,
            model,
            isPreset: false,
          })"
        >
          <font-awesome-icon icon="circle-check" />
          {{ isRecognizing ? "Recognizing..." : "Recognize" }}
        </button>
        <button class="btn btn-secondary" @click="makePreset">Preset</button>
      </p>
    </div>
  </div>
</template>

<style scoped>
.myaudio {
  height: 54px;
}
</style>
