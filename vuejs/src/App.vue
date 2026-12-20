<script setup>
import { ref } from "vue";
import AnalysisPanel from "./components/AnalysisPanel.vue";
import AppFooter from "./components/AppFooter.vue";
import ProgressLogPanel from "./components/ProgressLogPanel.vue";
import RecordingPanel from "./components/RecordingPanel.vue";
import ReRecordPanel from "./components/ReRecordPanel.vue";
import WordListPanel from "./components/WordListPanel.vue";
import { useAnalysis } from "./composables/useAnalysis.js";
import { useAudioRecorder } from "./composables/useAudioRecorder.js";
import { useWordSelection } from "./composables/useWordSelection.js";
import { useAudioPlayback } from "./composables/useAudioPlayback.js";

const APIHOST = import.meta.env.VITE_APP_HOSTNAME || "http://localhost:5000";
const PRESETFILE = "preset.mp3";
const DIALECTS = ["pt-PT", "pt", "en-GB", "en-US", "en"];

const messages = ref([]);
const isRecognizing = ref(false);
const isRadioFullSentence = ref(false);
const dialect = ref("");
const model = ref("tiny");

function addMessage(message) {
  if (messages.value.length > 20) {
    messages.value.shift();
  }
  messages.value.push(message);
  if (message.includes("ERROR")) {
    isRecognizing.value = false;
    isAnalyzing.value = false;
  }
}

const mainAudio = useAudioRecorder("RecAudioPlayer", addMessage);
const reAudio = useAudioRecorder("ReRecAudioPlayer", addMessage);
const { setDynamicClip } = useAudioPlayback(addMessage);
const selection = useWordSelection({ onMessage: addMessage, setDynamicClip });
const {
  correctText,
  correctWordsList,
  currentSeg,
  currentSent,
  makeWordList,
  isOnlyPartialWords,
  toggleAndUpdateSeg,
  wordListReset,
  wordListToClipboard,
  wordsList,
} = selection;
const analysis = useAnalysis({ selection, onMessage: addMessage });
const {
  callAnalyze,
  getLetters,
  highlightTip,
  isAnalyzing,
  isTickyBoxTicked,
  isTipSelected,
  panelMinimized,
  provideContext,
  context,
  readings,
  selectTip,
  tips,
} = analysis;
let progressSource = null;

function awaitLogInit() {
  return new Promise((resolve, reject) => {
    progressSource = new EventSource(`${APIHOST}/progress`);
    let isFirstMessage = true;
    progressSource.onmessage = async function (event) {
      addMessage(event.data);
      if (isFirstMessage) {
        isFirstMessage = false;
        resolve();
      }
      if (event.data.includes("READY") || event.data.includes("PARTIAL")) {
        try { // as soon we are told some data is ready, get recognition results!
          const response = await fetch(`${APIHOST}/get_recog`);
          const result = await response.json();
          if (!response.ok) {
            throw new Error(`Recognition failure: ${response.status} ${result.message}`);
          }
          isOnlyPartialWords.value = result.is_partial;
          makeWordList(result);
          if (event.data.includes("COMPLETE")) {
            isRecognizing.value = false;
          }
          if (result.dialect !== undefined) {
            dialect.value = DIALECTS.includes(result.dialect) ? result.dialect : "";
          } // update dialect chooser with deduced language.
        } catch (error) {
          isRecognizing.value = false;
          addMessage(error.message);
        }
      }
    };
    progressSource.onerror = () => {
      addMessage(`Log error - is server ${APIHOST} running?`);
      isRecognizing.value = false;
      isAnalyzing.value = false;
      reject(new Error("Connection to server logger failed"));
    };
  });
}

async function doRecog({ blob, dialect: selectedDialect, model: selectedModel }) {
  try {
    if (progressSource == null || progressSource.readyState === EventSource.CLOSED) {
      await awaitLogInit();
    }  // progressSource could be reconnecting, in which case submit, see if fails...
    isRecognizing.value = true;
    const formData = new FormData();
    formData.append("dialect", selectedDialect);
    formData.append("model", selectedModel);
    if (blob == null) {
      formData.append("serverfile", PRESETFILE);
    } else {
      formData.append("audio", blob, "audio.wav");
    }
    const response = await fetch(`${APIHOST}/start_recog`, {
      method: "POST",
      body: formData,
    });
    if (!response.ok) {
      throw new Error(`${response.status} ${response.statusText}`);
    }
  } catch (error) {
    addMessage(`Error submitting recognition: ${error.message}`);
  }
}

// callRetry: Calls the API with another segment of user supplied audio, 
// and info as to what it replaces in the original recognition block. Receives text
// and new time boundaries.

async function callRetry({ blob }) {
  if (progressSource == null || progressSource.readyState === EventSource.CLOSED) {
    await awaitLogInit();
  } // progressSource could be reconnecting, in which case submit, see if fails...
  const formData = new FormData();
  formData.append("prefix", context.value.prefix);
  formData.append("suffix", context.value.suffix);
  formData.append("is_sentence", isRadioFullSentence.value);
  formData.append("sent", currentSent.value);
  formData.append("orig_seg_start", currentSeg.value.start);
  formData.append("orig_seg_end", currentSeg.value.end);
  formData.append("audio", blob, "audio.wav");

  const response = await fetch(`${APIHOST}/retry`, {
    method: "POST",
    body: formData,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(`analysis returned ${response.status}: ${data.message}`);
  }
  currentSeg.value.start = data.start;
  currentSeg.value.end = data.end;
  setDynamicClip("ReRecAudioPlayer", currentSeg.value.start);

  return data;
}

// getRetry: provides a similar service to getLetters, but with different logic, as we are
// combining the 2nd attempt audio with information from the initial recognition step.

async function getRetry(recording) {
  try {
    const retryData = await callRetry(recording);
    readings.best.text = retryData.text;
    readings.best.title = "Retry Best Guess";
    await callAnalyze(readings.best.text, readings.best, true);

    if (correctText.value) {
      await callAnalyze(correctText.value, readings.corr, true);
      readings.corr.title = "Correct Answer, Retried";
    }

    readings.raw.title = "Retry Raw";
    await callAnalyze("", readings.raw, true);
    readings.raw.text = readings.api_result.phones;

    const content = {
      best: readings.best.api_result.list,
      corr: readings.corr.api_result.list,
      raw: readings.raw.api_result.list,
      dialect: document.getElementById("dialectselect").value,
    };
    const response = await fetch(`${APIHOST}/tips`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(content),
    });
    tips.value = await response.json();
    if (!response.ok) {
      throw new Error("no tips available:" + tips.value.message);
    }
  } catch (error) {
    addMessage(error.message);
  }
}

</script>

<template>
  <div>
    <RecordingPanel v-model:dialect="dialect" v-model:model="model" :api-host="APIHOST" :is-recognizing="isRecognizing"
      :preset-file="PRESETFILE" :recorder="mainAudio.recorder" :clear-audio="mainAudio.clearAudio"
      :load-audio="mainAudio.loadAudio" :sound-pause="mainAudio.soundPause" :sound-record="mainAudio.soundRecord"
      :sound-stop="mainAudio.soundStop" @recognize="doRecog" />

    <WordListPanel v-model:correct-text="correctText" :current-seg="currentSeg" :is-analyzing="isAnalyzing"
      :is-only-partial-words="isOnlyPartialWords" :words-list="wordsList" :correct-words-list="correctWordsList"
      :toggle-and-update-seg="toggleAndUpdateSeg" :word-list-reset="wordListReset"
      :word-list-to-clipboard="wordListToClipboard" @analyze="getLetters" @message="addMessage" />

    <AnalysisPanel :readings="readings" :is-tip-selected="isTipSelected" :panel-minimized="panelMinimized" :tips="tips"
      @clear-selection="analysis.clearReadingSelection" @highlight-tip="highlightTip" @message="addMessage"
      @select-phoneme="analysis.linkDictionary" @select-tip="selectTip"
      @update-minimized="analysis.updatePanelMinimized" />

    <ReRecordPanel v-model:is-radio-full-sentence="isRadioFullSentence" :corr-text="readings.corr.text"
      :context="context" :recorder="reAudio.recorder" :sound-record="reAudio.soundRecord"
      :sound-stop="reAudio.soundStop" @retry="getRetry" />

    <ProgressLogPanel :messages="messages" />
    <AppFooter :visible="readings.raw.list.length > 0" v-model:isTickyBoxTicked="isTickyBoxTicked"
      v-model:provide-context="provideContext" />
  </div>
</template>

<style>
#app {
  margin-top: 10px;
}

body {
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  background-color: #f1f5f9;
}

.border-slate-200 {
  border-color: #e2e8f0 !important;
}

.btn {
  margin: 2px;
}
</style>
