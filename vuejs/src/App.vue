<script setup>
import { ref, nextTick} from 'vue'

//can change these, eg 'http://192.168.5.111:5000';
const APIHOST= import.meta.env.VITE_APP_HOSTNAME || 'http://localhost:5000';
const PRESETFILE = "preset.mp3" 

const PHONWIDTH = 60 // multiplier for column widths in rems-per-second: - smallest column produced is 1/50th second.
const mainRecorder = ref({ 
  isAudioAvail: false, // convenience booleans for UI
  isRecordingNow: false, 
  isRecordingPaused: false,
  audioChunks: [],
  mediaRecorder: null,
  element: "RecAudioPlayer", //TODO: work out init function. set up element link directly? same with rawID.Aud..
  blob: null,
});

const reRecorder = ref({
  isAudioAvail: false, //TODO: after init fn, could make a fn examining src link of element to find out this.
  isRecordingNow: false, //TODO: investigate status of mediaRecorder instead?
  isRecordingPaused: false, //TODO: ditto.
  audioChunks: [],
  mediaRecorder: null,
  element: "ReRecAudioPlayer",
  blob: null,
});

const messages = ref([]);
const wordsList = ref([]);
const currentSeg = ref({ text: "", start: 0, end: 0, audio: null, more: false, isRetry: false })
const correctText = ref("");
const tips = ref ([]);

const pho = ref({ active: -1, nButtons: 0, info: "", text: "", list: [], idPrefix: "phoID" })
const corr = ref({ active: -1, nButtons: 0, info: "", text: "", list: [], idPrefix: "corrID" })
const raw = ref({ active: -1, nButtons: 0, info: "", text: "", list: [], idPrefix: "rawID" })
const phonemePanels = [ pho, corr, raw ];
const panelMinimized = ref({ best: false, corr: false, raw: false });
const prefix = ref(''); // current sentence prefix+suff, calculated here with corrections, for use with rerecord.
const suffix = ref(''); // could move into currentSeg structure, though don't need to update until analyze/rerecord.
const onlyPartialWords = ref(false);
const isAnalyzing = ref(false);
const isRecognizing = ref(false);

const checked = ref(false); // just for testing.
const providePrefix = ref(true); //more testing
const radioFullSentence = ref(false); // status of radio buttons

const scrollContainer = ref(null); // vue language feature: initialises to element with ref scrollContainer
const RecAudioPlayer = ref(null); // ditto
const segAudioPlayer = ref(null); // ditto
const ReRecAudioPlayer = ref(null); // ditto

let currentSent = -1;
let infoDictionary = null;
let progressSource = null;

function playAudioInside(event) {
  try {
    const children = event.currentTarget.getElementsByTagName("AUDIO");
    children[0].play();
    addMessage("playing from " + children[0].currentTime);
  } catch (error) { addMessage('cannot play..' + error.message + " at " + event.target.id) }
}

function initDynamicClip(audioData) {
  if (currentSeg.value.audio != null) { return; } //only call once
  audioData.addEventListener('timeupdate', () => {
    if (audioData.currentTime >= currentSeg.value.end) {
      audioData.pause();
      audioData.currentTime = currentSeg.value.start;
    }
  });
}

function linkSynthAudio(phones, location) {
  const audioData = document.getElementById(location);
  audioData.preload = 'none';
  audioData.src = `${APIHOST}/robot?phones=${encodeURIComponent(phones)}`;
 // audioData.controls = false;
}

function soundPause(recorder) {
  recorder.isRecordingPaused = true;
  recorder.isRecordingNow = false;
  recorder.mediaRecorder.pause();
}

function soundStop(recorder) {
  //TODO: fix this! eslint says not defined ..
 // if (recorder.mediaRecorder.stream) {
 //   stream.getTracks().forEach(track => track.stop()); // just to kill browser icon
 // }
  recorder.isRecordingPaused = false;
  recorder.isRecordingNow = false;
  recorder.isAudioAvail = true;
  recorder.mediaRecorder.stop();
}

async function soundRecord(recorder) {
  if (recorder.isRecordingPaused) {
    recorder.isRecordingPaused = false;
    recorder.isRecordingNow = true;
    recorder.mediaRecorder.resume();
    return;
  }
  if (recorder.isAudioAvail) {
    const ok = confirm("Clear existing recording?");
    if (!ok) { return; }
    clearAudio(recorder);
  }
  if (!window.isSecureContext) {
    addMessage("Recording function cannot run: insecure context.");
    return;
  }
  recorder.isRecordingNow = true;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    let options = { mimeType: 'audio/webm' };

    if (!MediaRecorder.isTypeSupported('audio/webm')) {
      options = { mimeType: 'audio/mp4' };
    }
    recorder.mediaRecorder = new MediaRecorder(stream,options);
    recorder.mediaRecorder.addEventListener('dataavailable', event => {
      if (!event.data || event.data.size === 0) {
        return;
      }
      recorder.audioChunks.push(event.data);
    });
    recorder.mediaRecorder.addEventListener('stop', () => {
      // could use stream directly, but downstream need to seek, which streams can't
      recorder.blob = new Blob(recorder.audioChunks);
      recorder.audioChunks = [];
      const e = document.getElementById(recorder.element);
      e.src = URL.createObjectURL(recorder.blob);
      //TODO: is turning controls on/off even necessary? we switch display on off
      // if (recorder == mainRecorder.value) { e.controls = true; }
    });
    recorder.mediaRecorder.start();
  } catch (error) {
    recorder.isRecordingNow = false;
    addMessage(error.message)
  };
}

function clearAudio(recorder) {
  const a = document.getElementById(recorder.element);
  if (a) {
    URL.revokeObjectURL(a.src);
    if (segAudioPlayer.value.src==a.src) {
      segAudioPlayer.value.removeAttribute('src');
    } // segAudioPlayer could have been attached to either recorder.
    a.removeAttribute('src');
  }
  if (recorder.mediaRecorder) {
    soundStop(recorder);
    recorder.mediaRecorder = null;
  }
  recorder.isAudioAvail = false;
  recorder.isRecordingPaused = false;
  recorder.blob = null;
  recorder.audioChunks = [];
}

function wordListReset() {
  wordsList.value.forEach(item => {
    item.active = false;
    item.disabled = false;
  });
  currentSeg.value.text = "";
}

function addMessage(data) {
  if (messages.value.length > 20) {
    messages.value.shift();
  }
  messages.value.push(data);
  if (data.includes("ERROR")) {
    isRecognizing.value=false;
    isAnalyzing.value = false;
  }
  nextTick(() => {
    scrollContainer.value.scrollTop = scrollContainer.value.scrollHeight;
  });
}

function AwaitLogInit() {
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
        try { 
          const resp = await fetch(`${APIHOST}/get_recog`);
          const result = await resp.json();
          if (!resp.ok) { throw new Error(`Recognition failure: ${resp.status} ${result.message}`); }
          onlyPartialWords.value = result.is_partial;
          if (event.data.includes("COMPLETE")) {
            isRecognizing.value=false;
          }
          makeWordList(result);
        } catch (error) {
          isRecognizing.value = false;
          addMessage(error.message);
        }
      }
    };
    progressSource.onerror = () => {
      addMessage(`Log error - is server ${APIHOST} running?`);
      isRecognizing.value=false;
      isAnalyzing.value = false;
      reject(new Error("Connection to server logger failed"));
    };
  }
  );
}

async function doRecog() {
  //top level function so catch errors here 
  try {
    //ensure text messages are arriving at log file before we ask to do recognition (avoid race)
    if (progressSource == null || progressSource.readyState === EventSource.CLOSED) {
      await AwaitLogInit();
    }
    isRecognizing.value = true;
    const formData = new FormData();
    formData.append("dialect", document.getElementById('dialectselect').value);
    formData.append("model", document.getElementById('modelselect').value);
    if (mainRecorder.value.blob == null) {
      formData.append("serverfile", PRESETFILE);
    }
    else {
      formData.append("audio", mainRecorder.value.blob, 'audio.wav');
    }
    const r = await fetch(`${APIHOST}/start_recog`, {
      method: 'POST',
      body: formData
    });
    if (!r.ok) { throw new Error(`${r.status} ${r.statusText}`); }
  } catch (error) { addMessage(`Error submitting recognition: ${error.message}`) }
}

// top level, called by button, runs recognition with audio already on server.
async function makePreset() {
  try {
    const presetPath= `${APIHOST}/static/${PRESETFILE}`
    const e = document.getElementById(mainRecorder.value.element);
    if (mainRecorder.value.isAudioAvail && e.src!=presetPath) {
      const ok = confirm("Clear existing recording?");
      if (!ok) { return; }
    }
    clearAudio(mainRecorder.value);
    e.src =presetPath ;
    e.preload='metadata';
    //mainRecorder.value.controls = true;
    mainRecorder.value.isAudioAvail = true;
    await doRecog();
  } catch (error) { addMessage("error with preset:" + error.message) }
}
 

function makeWordList(result) {
  // if result has the same text as before (old could have been partial result) just update with new info.
  // otherwise, make new list, unselected hence currentSeg will be the empty segment.
  if (wordsList.value.length == result.words.length && 
      wordsList.value.every((item, index) => item.text == result.words[index].word)) {
        wordsList.value.forEach((item,idx,array) => {
          array[idx].sent = result.words[idx].sent;  
          array[idx].start=result.words[idx].start || 0;
          array[idx].end=result.words[idx].end || 0;
          array[idx].unlikely=result.words[idx].unlikely || 0;
        });       
      } 
  else {
  wordsList.value = result.words.map(obj => ({
    text: obj.word,
    sent: obj.sent,
    start: obj.start || 0,
    end: obj.end || 0,
    unlikely: obj.unlikely || 0,
    id: 'w' + obj.idx,
    active: 0,
    disabled: 0,
    correction: '',
  })); 
  }
  segAudioPlayer.value.src = RecAudioPlayer.value.src; // js passes strings by VALUE, don't forget!
  initDynamicClip(segAudioPlayer.value); //TODO: investigate init methods, remove this call.
  updateSeg();
  currentSeg.value.audio = segAudioPlayer.value;
  if (result.dialect !== undefined) {
    const dialectSelect = document.getElementById('dialectselect');
    const returnedDialect = typeof result.dialect === 'string' ? result.dialect : '';
    const isKnownDialect = Array.from(dialectSelect.options)
      .some(option => option.value === returnedDialect);
    dialectSelect.value = isKnownDialect ? returnedDialect : '';
  }
}

function toggleAndUpdateSeg(word) {
  if (word.disabled) { return; }
  word.active = !word.active;
  updateSeg();
}

// updateSeg(): calculate currentSeg structure, containing a span of the first word that
// the user has selected, and subsequent selected words if contiguous and in same sentence.
// ie if wordsList is A b c. D e and user selects b c. D, the segment text is "b c."
function updateSeg() { 
  let x = 0;
  let done = false;
  const oldSeg = currentSeg.value.text;

  currentSent = -1;
  currentSeg.value.text = "";
  currentSeg.value.start = -1;
  currentSeg.value.end = 0;
  currentSeg.value.more = false;
  for (x = 0; x < wordsList.value.length; ++x) {
    if (wordsList.value[x].active && !done && (currentSent == -1 || wordsList.value[x].sent == currentSent)) {
      currentSeg.value.text += wordsList.value[x].text + ' ';
      if (currentSeg.value.start == -1) {
        currentSeg.value.start = wordsList.value[x].start;
      }
      currentSeg.value.end = wordsList.value[x].end;
      currentSent = wordsList.value[x].sent;
    }
    else if (currentSent != -1) {
      done = true;
      if (currentSeg.value.text != "" && wordsList.value[x].active) {
        currentSeg.value.more = true;
        break;
      }
    }
  }
  if (onlyPartialWords.value) { currentSeg.value.text += " (not ready yet)"; }
  segAudioPlayer.value.src = RecAudioPlayer.value.src;
  segAudioPlayer.value.currentTime = currentSeg.value.start;
  currentSeg.value.audio = segAudioPlayer.value;

  if (currentSeg.value.text != oldSeg) {
    correctText.value = ''; // wipe correction box if user's choice has changed.
  }
  //  addMessage(" seq =*" + currentSeg.value.text + currentSeg.value.start + " to " + currentSeg.value.end + '*');
}

function wordListToClipboard() { // TODO: could we do with reduce or an accumulator???
  //top level: catch errors
  try {
    let text = '';
    for (let x = 0; x < wordsList.value.length; ++x) {
      text += printable(wordsList.value[x]);
    }
    navigator.clipboard.writeText(text);
  }
  catch (error) { addMessage("clipboard error:" + error.message); }
}

function printable(word) {
  if (word.disabled) {
    if (word.correction != '') {
      return word.correction + ' ';
    }
    return '';
  }
  else {
    return word.text + ' ';
  }
}

function wordsAtEnd(end, sent) {
  let text = '';
  for (let x = 0; x < wordsList.value.length; ++x) {
    if (wordsList.value[x].sent > sent) {
      break;
    }
    if (wordsList.value[x].start >= end) {
      text += printable(wordsList.value[x]);
    }
  }
  return text;
}

function wordsBeforeStart(start, sent) {
  let text = ''
  for (let x = 0; x < wordsList.value.length; ++x) {
    if (wordsList.value[x].sent > sent) {
      break;
    }
    if (wordsList.value[x].end <= start && wordsList.value[x].sent == sent) {
      text += printable(wordsList.value[x]);
    }
  }
  return text;
}

function correctWordsList() { // add user's correction to word list
  let doneWork = false;
  let x = 0;
  if (correctText.value != '') {
    for (x = 0; x < wordsList.value.length; ++x) {
      if (wordsList.value[x].start >= currentSeg.value.start &&
        wordsList.value[x].end <= currentSeg.value.end) {
        wordsList.value[x].active = false;
        wordsList.value[x].disabled = true;
        if (!doneWork) {
          wordsList.value[x].correction = correctText.value;
          doneWork = true;
        }
        else  // put entire correction in first word. blank rest.
          wordsList.value[x].correction = '';
      }
    }
  }
  correctText.value = '';
  updateSeg();
}

function mapBricks(letter, i) {
  const l = [];
  let n = 0
  for (n = 5; n > 0; --n) {
    if (letter[1] >= n) {
      l.push("brickfill");
    }
    else {
      l.push("brickempty")
    }
  }
  return {
    text: letter[0],
    id: `${letter[0]}-${i}`,
    score: letter[2],
    bricks: l,
    width: letter[3],
  };
}

async function callAnalyze(text, l) {

  const url = new URL(`${APIHOST}/analyze`);
  url.searchParams.set('start', currentSeg.value.start);
  url.searchParams.set('end', currentSeg.value.end); 
  if (providePrefix.value) {
    url.searchParams.set('useprefixes',true); 
    url.searchParams.set("prefix", prefix.value);
    url.searchParams.set("suffix", suffix.value);
} 
  if (!currentSeg.value.isRetry) {
    url.searchParams.set('sent', currentSent);
  }
  url.searchParams.set('text', text);
  if (checked.value && text == '') {
    url.searchParams.set('beam', 'true');
  }
  const r = await fetch(url);
  const data = await r.json(); // currently receive a dict: list=,phones=..
  if (!r.ok) {
    throw new Error(`problem loading analysis: ${r.status} ${data.message}`);
  } 
  l.value.list = data.list.map(mapBricks);
  l.value.active = -1;
  linkSynthAudio(data.phones, `${l.value.idPrefix}.AudioPlayer`);
  return data;
}

async function getLetters() {
  try { // catch errors as this is top level call
    let data2;
    isAnalyzing.value=true;
    prefix.value = wordsBeforeStart(currentSeg.value.start, currentSent);
    suffix.value = wordsAtEnd(currentSeg.value.end, currentSent); // could even move this logic earlier.
    if (currentSeg.value.isRetry) {
      currentSeg.value.isRetry = false;
      updateSeg();
    }

    const data = await callAnalyze(currentSeg.value.text, pho);
    pho.value.text = currentSeg.value.text;

    if (correctText.value) {
      data2 = await callAnalyze(correctText.value, corr)
    }
    else { 
      corr.value.list = [];
      data2 = { list: [] };
    }
    corr.value.text = correctText.value;

    const data3 = await callAnalyze("", raw);
    raw.value.text = data3.phones;
       
    if (!infoDictionary) {
      const response = await fetch(`${APIHOST}/phoneme_info`)

      infoDictionary = await response.json();   
      if (!response.ok) {
        throw new Error(`problem loading phoneme info: ${response.status} ${infoDictionary.message}`);
      }
    }
    const content= {
      best: data.list,
      corr: data2.list,
      raw: data3.list,
      dialect: document.getElementById('dialectselect').value,
    };
    const r = await fetch( `${APIHOST}/tips`, {
      method:'POST', 
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify(content)
    });
    tips.value= await r.json(); 
    if (!r.ok) { throw new Error("no tips available:"+tips.value.message); }
  }
  catch (error) {
    addMessage(error.message+" during analysis");
  }
  finally {
    isAnalyzing.value = false;
  } 
} 

async function callRetry() {
  //ensure text messages are arriving at log file before we ask to do recognition (avoid race)
  if (progressSource == null || progressSource.readyState === EventSource.CLOSED) {
     await AwaitLogInit();
  }
  const formData = new FormData();
  formData.append("prefix", prefix.value);
  formData.append("suffix", suffix.value);
  formData.append("is_sentence", radioFullSentence.value);
  formData.append("sent", currentSent);
  formData.append("orig_seg_start", currentSeg.value.start);
  formData.append("orig_seg_end", currentSeg.value.end);
  formData.append("audio", reRecorder.value.blob, 'audio.wav');

  const r = await fetch(`${APIHOST}/retry`, {
    method: 'POST',
    body: formData
  });
  const data = await r.json(); // currently receive a dict: text=,start=,
  if (!r.ok) {
    throw new Error("analysis returned " + r.status + data.messsage);
  }
  //probably don't want to update seg text? Confusion with analyze in UI?
  //currentSeg.value.text=data.text; 
  currentSeg.value.start = data.start;
  currentSeg.value.end = data.end;
  currentSeg.value.isRetry = true;
  segAudioPlayer.value.src = ReRecAudioPlayer.value.src;
  segAudioPlayer.value.currentTime = currentSeg.value.start;
  return data;
}

async function getRetry() {
  try { // catch errors as this is top level call
    //rerecognize audio first
    const retryData = await callRetry();
    pho.value.text = retryData.text;

    //now update two of the three analysis panels, like getLetters() does.
    //correct panel does not change
    const _data = await callAnalyze(pho.value.text,pho);

    const data2 = await callAnalyze("", raw);
    raw.value.text = data2.phones;
  }
  catch (error) {
    addMessage(error.message);
  }
}

function linkDictionary(ph, index, struct) {
  let i;

  const idPrefix = struct.idPrefix;
  let e = document.getElementById(idPrefix + ".Dict");
  if (!infoDictionary || !infoDictionary[ph]) {
    struct.active = index;
    struct.nButtons = 0;
    struct.info = "No info available";
    return struct;
  }
  e.href = infoDictionary[ph][0];
  const array = infoDictionary[ph][1].split(' ');
  for (i = 0; i < array.length && i < 3; i += 1) {
    e = document.getElementById(idPrefix + ".WAudio" + String(i + 1));
    e.preload = 'none';
    e.src = array[i];
    //e.controls = false;
  }
  struct.active = index;
  struct.info = "Phoneme " + ph + ": " + infoDictionary[ph][2];
  struct.nButtons = array.length
  return struct;
}

function highlightTip(tip) {
  updateTipPanels(tip);
}

function selectTip(tip) {
  updateTipPanels(tip, true);
}

function updateTipPanels(tip, lookup = false) {
  phonemePanels.forEach((panel, panelIndex) => {
    const state = panel.value;
    const index = tip[panelIndex + 2] ?? -1;
    if (index < 0) {
      state.active = -1;
      return;
    }
    if (!lookup) {
      state.active = index;
      return;
    }
    const phoneme = state.list[index];
    if (phoneme) {
      linkDictionary(phoneme.text, index, state);
    }
  });
}

function isTipSelected(tip) { // does each panel have that phoneme selected. only true for useful tips ie ones with phonemes
  return phonemePanels.some((_, index) => tip[index + 2] >= 0) &&
    phonemePanels.every(
      (panel, index) => (tip[index + 2] ?? -1) === panel.value.active,
    );
}

</script>
<template>
  <div class="bg-white rounded-3 border border-2 border-slate-200 shadow-sm ">
    <div class="container-fluid px-1 text-center justify-content-center">
      <h2 class="text-center">
        Record Audio 
      </h2>
      <div class="row pb-1 mx-0 justify-content-center">
        <div class="col-auto">
          <label for="dialectselect">Language:</label>
        </div>
        <div class="col-auto">
          <select
            id="dialectselect"
            class="form-select-sm"
          >
            <option
              selected
              value=""
            >
              Automatic
            </option>
            <option value="pt-PT">
              Portuguese (European)
            </option>
            <option value="pt">
              Portuguese (Uncalibrated)
            </option>
            <option value="en-GB">
              English (Great Britain)
            </option>
            <option value="en-US">
              English (US)
            </option>
            <option value="en">
              English (Uncalibrated)
            </option>
          </select>
        </div>
        <div class="col-auto">
          <label for="modelselect">Model size:</label>
        </div>
        <div class="col-auto">
          <select
            id="modelselect"
            class="form-select-sm"
          >
            <option value="tiny">
              Tiny
            </option>
            <option value="small">
              Small
            </option>
            <option value="large-v3-turbo">
              Large Turbo
            </option>
          </select>
        </div>
      </div>
      <!-- <div class="row justify-content-sm-center">
      <div class="col-sm-auto">
       Available:{{ isAudioAvail }} Recording Now:{{ isRecordingNow }} Paused:{{ isRecordingPaused }} 
   </div> 
       </div> -->
      <div class="myaudio">
        <div v-if="mainRecorder.isRecordingNow">
          RECORDING
        </div>
        <div v-else-if="mainRecorder.isRecordingPaused">
          PAUSED
        </div>
        <div v-show="mainRecorder.isAudioAvail">
          <audio
            id="RecAudioPlayer"
            ref="RecAudioPlayer"
            aria-label="User Audio Recording"
            preload="none"
            controls
          ></audio>
        </div>
      </div>
      <p class="text-center">
        <button
          class=" btn btn-secondary"
          :disabled="!mainRecorder.isAudioAvail && !mainRecorder.isRecordingPaused"
          @click="clearAudio(mainRecorder)"
        >
          <font-awesome-icon icon="circle-xmark" /> Clear
        </button>
        <button
          class="btn btn-danger"
          @click="mainRecorder.isRecordingNow ? soundPause(mainRecorder) : soundRecord(mainRecorder)"
        >
          <font-awesome-icon :icon="mainRecorder.isRecordingNow ? 'circle-pause' : 'microphone'" />
          {{ mainRecorder.isRecordingNow ? "Pause" : "Record" }}
        </button>
        <button
          class="btn btn-secondary"
          :disabled="!mainRecorder.isRecordingNow && !mainRecorder.isRecordingPaused"
          @click="soundStop(mainRecorder)"
        >
          <font-awesome-icon icon="circle-stop" />
          Stop
        </button>
        <button
          class="btn btn-secondary"
          :disabled="!mainRecorder.isAudioAvail"
          @click="doRecog()"
        >
          <font-awesome-icon icon="circle-check" />
          {{ isRecognizing? "Recognizing..." : "Recognize" }}
        </button>
        <button
          class="btn btn-secondary"
          @click="makePreset()"
        >
          Preset
        </button>
      </p>
    </div>
  </div>
  <!---- WORD LIST PANEL ---->
  <div
    v-show="wordsList.length > 0"
    class="bg-white rounded-3 border border-2 border-slate-200 shadow-sm "
    style="margin-top:10px"
  >
    <span justify-content="left">{{ onlyPartialWords ? "Click to correct words, or wait for analysis:" :
      "Click on words to analyze and correct:" }}</span>
    <button
      justify-content="right"
      class="btn btn-secondary myclearbutton"
      title="Copy to Clipboard"
      aria-label="Copy to Clipboard"
      @click="wordListToClipboard()"
    >
      <font-awesome-icon icon="copy" />
    </button>
    <button
      justify-content="right"
      class="btn btn-secondary myclearbutton"
      title="Clear Selection"
      aria-label="Clear Selection"
      @click="wordListReset()"
    >
      <font-awesome-icon icon="circle-xmark" />
    </button>
    <div
      class="container "
      style="flex-wrap: wrap; min-height: 120px"
    >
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
  <!--CORRECTION PANEL -->
  <div
    v-show="currentSeg.text"
    class="bg-white container rounded-3 border border-2 border-slate-200 shadow-sm "
  >
    <label for="corrText">Correction for <strong>{{ currentSeg.text }} </strong>:</label>
    <div class="hstack gap-1">
      <input
        id="corrText"
        v-model="correctText"
        type="text"
        name="corrText"
        class="form-control"
        :placeholder="currentSeg.text"
      />
      <button
        class="btn btn-primary"
        :disabled="onlyPartialWords || isAnalyzing"
        @click="getLetters"
      >
        {{ isAnalyzing?"Analyzing...":"Analyze" }} 
      </button>
      <button
        class="btn btn-secondary"
        :disabled="(correctText == '' && !currentSeg.more)"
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
        <font-awesome-icon icon="circle-play" /> <audio
          id="segAudioPlayer"
          ref="segAudioPlayer"
        > </audio> Clip
      </button>
    </div>
  </div>
  <!---- LETTERS LIST PANEL ---->
  <!--- TIPS -->
  <table
    v-if="tips.length"
    class="table table-sm table-borderless w-auto tip-table"
  >
    <thead>
      <tr>
        <th scope="col">Tip</th>
        <th scope="col" class="text-end">Confidence</th>
      </tr>
    </thead>
    <tbody>
      <tr
        v-for="(tip, index) in tips"
        :key="`tip-${index}`"
      >
        <td>
          <span
            class="tip-text"
            role="button"
            tabindex="0"
            :aria-label="'Look up phonemes for tip: ' + tip[0]"
            :aria-pressed="isTipSelected(tip)"
            @mouseenter="highlightTip(tip)"
            @click.stop="selectTip(tip)"
            @keydown.enter.stop.prevent="selectTip(tip)"
            @keydown.space.stop.prevent="selectTip(tip)"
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
  <!--BEST GUESS-->
  <div
    v-show="pho.list.length > 0"
    class="bg-white rounded-3 border border-2 border-slate-200 shadow-sm position-relative"
    @click="pho.active = -1"
  >
    <div class="container analysis-panel-header">
      <h5 class="mb-0">Best Guess</h5>
      <span class="analysis-panel-text">{{ pho.text }}</span>
      <button
        class="btn btn-secondary analysis-panel-synth"
        title="Computer Pronouncing Its Best Guess"
        aria-label="Play Synth of Best Guess"
        @click.stop="playAudioInside"
      >
        <font-awesome-icon icon="circle-play" /> <audio id="phoID.AudioPlayer"></audio> Synth
      </button>
    </div>
    <button
      type="button"
      class="analysis-panel-minimize btn btn-sm btn-link text-secondary"
      :aria-label="panelMinimized.best ? 'Expand Best Guess' : 'Minimize Best Guess'"
      :title="panelMinimized.best ? 'Expand Best Guess' : 'Minimize Best Guess'"
      @click.stop="panelMinimized.best = !panelMinimized.best"
    >
      <font-awesome-icon :icon="panelMinimized.best ? 'plus' : 'minus'" />
    </button>
    <div v-show="!panelMinimized.best" class="container phon-row">
      <div
        v-for="(l, index) in pho.list"
        :key="`ph-${index}`"
        class="col myletter" 
        :style="{ 'flex': ' 0 0 ' + l.width * PHONWIDTH + 'rem' }"
        role="button"
        tabindex="0"
        :aria-label="'Look up phoneme ' + (l.text || 'silence')"
        :aria-pressed="index === pho.active"
        @click.stop="linkDictionary(l.text, index, pho)"
        @keydown.enter.stop.prevent="linkDictionary(l.text, index, pho)"
        @keydown.space.stop.prevent="linkDictionary(l.text, index, pho)"
      >
        <div
          v-for="(brick, index2) in l.bricks"
          :key="`ph-${index}-${index2}`"
          class="row"
          :class="brick"
          :title="l.score"
        >
        </div>
        <div :class="index == pho.active ? 'myphoneme-active' : l.text == '' ? 'myphoneme-blank' : 'myphoneme'">
          {{ l.text }}
        </div>
      </div> 
    </div>
    <div
      v-show="!panelMinimized.best && pho.active >= 0"
      @click.stop=""
    >
      <div class="container d-flex flex-nowrap justify-content-between align-items-center">
        <div> {{ pho.info }} </div>
        <div class="text-end">
          <a
            id="phoID.Dict"
            href=""
            target="wikiTab"
          >Wikipedia</a>
          <button
            class="btn btn-secondary"
            title="Wikipedia Sample Recording"
            aria-label="Play from Wikipedia"
            @click.stop="playAudioInside"
          >
            <font-awesome-icon icon="circle-play" />Wiki<audio id="phoID.WAudio1"></audio>
          </button>
          <button
            v-show="pho.nButtons > 1"
            class="btn btn-secondary"
            title="Wikipedia Sample Recording 2"
            aria-label="Play from Wikipedia 2"
            @click="playAudioInside"
          >
            <font-awesome-icon icon="circle-play" />(2)<audio id="phoID.WAudio2"></audio>
          </button>
          <button
            v-show="pho.nButtons > 2"
            class="btn btn-secondary"
            title="Wikipedia Sample Recording 3"
            aria-label="Play from Wikipedia 3"
            @click="playAudioInside"
          >
            <font-awesome-icon icon="circle-play" />(3)<audio id="phoID.WAudio3"></audio>
          </button>
        </div>
      </div>
    </div>
    <hr v-show="!panelMinimized.best" />
    <!--CORRECT ANSWER-->
    <div
      v-show="corr.list.length > 0"
      class="position-relative"
      @click="corr.active = -1"
    >
      <div class="container analysis-panel-header">
        <h5 class="mb-0">Correct Answer</h5>
        <span class="analysis-panel-text">{{ corr.text }}</span>
        <button
          class="btn btn-secondary analysis-panel-synth"
          title="Computer Pronouncing Correct Text"
          aria-label="Play Synth of Correct"
          @click.stop="playAudioInside"
        >
          <font-awesome-icon icon="circle-play" /> <audio id="corrID.AudioPlayer"> </audio>Synth
        </button>
      </div>
      <button
        type="button"
        class="analysis-panel-minimize btn btn-sm btn-link text-secondary"
        :aria-label="panelMinimized.corr ? 'Expand Correct Answer' : 'Minimize Correct Answer'"
        :title="panelMinimized.corr ? 'Expand Correct Answer' : 'Minimize Correct Answer'"
        @click.stop="panelMinimized.corr = !panelMinimized.corr"
      >
        <font-awesome-icon :icon="panelMinimized.corr ? 'plus' : 'minus'" />
      </button>
      <div v-show="!panelMinimized.corr" class="container phon-row">
        <div
          v-for="(l, index) in corr.list"
          :key="`cor-${index}`" 
          class="col myletter"
          :style="{'flex': ' 0 0 ' + l.width * PHONWIDTH +'rem' } "
          role="button"
          tabindex="0"
          :aria-label="'Look up phoneme ' + (l.text || 'silence')"
          :aria-pressed="index === corr.active"
          @click.stop="linkDictionary(l.text, index, corr)"
          @keydown.enter.stop.prevent="linkDictionary(l.text, index, corr)"
          @keydown.space.stop.prevent="linkDictionary(l.text, index, corr)"
        >
          <div
            v-for="(brick, index2) in l.bricks"
            :key="`cor-${index}-${index2}`"
            class="row"
            :class="brick"
            :title="l.score"
          >
          </div>
          <div :class="index == corr.active ? 'myphoneme-active' : l.text == '' ? 'myphoneme-blank' : 'myphoneme'">
            {{ l.text }}
          </div> 
        </div>
      </div>
      <div
        v-show="!panelMinimized.corr && corr.active >= 0"
        @click.stop=""
      >
        <div class="container d-flex flex-nowrap justify-content-between align-items-center">
          <div>{{ corr.info }}</div>
          <div class="text-end">
            <a
              id="corrID.Dict"
              href=""
              target="wikiTab"
            >Wikipedia</a>
            <button
              class="btn btn-secondary"
              title="Wikipedia Sample Recording"
              aria-label="Play from Wikipedia"
              @click.stop="playAudioInside"
            >
              <font-awesome-icon icon="circle-play" />Wiki<audio id="corrID.WAudio1"></audio>
            </button>
            <button
              v-show="corr.nButtons > 1"
              class="btn btn-secondary"
              title="Wikipedia Sample Recording 2"
              aria-label="Play from Wikipedia 2"
              @click="playAudioInside"
            >
              <font-awesome-icon icon="circle-play" />(2)<audio id="corrID.WAudio2"></audio>
            </button>
            <button
              v-show="corr.nButtons > 2"
              class="btn btn-secondary"
              title="Wikipedia Sample Recording 3"
              aria-label="Play from Wikipedia 3"
              @click="playAudioInside"
            >
              <font-awesome-icon icon="circle-play" />(3)<audio id="corrID.WAudio3"></audio>
            </button>
          </div>
        </div>
      </div>
    </div>
    <hr v-show="!panelMinimized.corr" />
    <!--RAW ANSWER-->
    <div
      v-show="raw.list.length > 0"
      class="position-relative"
      @click="raw.active = -1"
    >
      <div class="container analysis-panel-header">
        <h5 class="mb-0">Raw Answer</h5>
        <span class="analysis-panel-text">{{ raw.text }}</span>
        <button
          id="rawSynth"
          class="btn btn-secondary analysis-panel-synth"
          title="Computer Pronouncing What It Heard"
          aria-label="Play Raw"
          @click="playAudioInside"
        >
          <font-awesome-icon icon="circle-play" /> <audio id="rawID.AudioPlayer"> </audio>Synth
        </button>
      </div>
      <button
        type="button"
        class="analysis-panel-minimize btn btn-sm btn-link text-secondary"
        :aria-label="panelMinimized.raw ? 'Expand Raw Answer' : 'Minimize Raw Answer'"
        :title="panelMinimized.raw ? 'Expand Raw Answer' : 'Minimize Raw Answer'"
        @click.stop="panelMinimized.raw = !panelMinimized.raw"
      >
        <font-awesome-icon :icon="panelMinimized.raw ? 'plus' : 'minus'" />
      </button>
      <div v-show="!panelMinimized.raw" class="container phon-row">
        <div
          v-for="(l, index) in raw.list"
          :key="`raw-${index}`"
          class="col myletter"
          :style="{'flex': ' 0 0 ' + l.width * PHONWIDTH +'rem' } "
          role="button"
          tabindex="0"
          :aria-label="'Look up phoneme ' + (l.text || 'silence')"
          :aria-pressed="index === raw.active"
          @click.stop="linkDictionary(l.text, index, raw)"
          @keydown.enter.stop.prevent="linkDictionary(l.text, index, raw)"
          @keydown.space.stop.prevent="linkDictionary(l.text, index, raw)"
        >
          <div
            v-for="(brick, index2) in l.bricks"
            :key="`raw-${index}-${index2}`"
            class="row"
            :class="brick"
            :title="l.score"
          >
          </div>
          <div :class="index == raw.active ? 'myphoneme-active' : l.text == '' ? 'myphoneme-blank' : 'myphoneme'">
            {{
              l.text }}
          </div>
        </div>
      </div>
      <div
        v-show="!panelMinimized.raw && raw.active >= 0"
        @click.stop=""
      >
        <div class="container d-flex flex-nowrap justify-content-between align-items-center">
          <div>{{ raw.info }}</div>
          <div class="text-end">
            <a
              id="rawID.Dict"
              href=""
              target="wikiTab"
            >Wikipedia</a>
            <button
              class="btn btn-secondary"
              title="Wikipedia Sample Recording"
              aria-label="Play from Wikipedia"
              @click="playAudioInside"
            >
              <font-awesome-icon icon="circle-play" />Wiki<audio id="rawID.WAudio1"></audio>
            </button>
            <button
              v-show="raw.nButtons > 1"
              class="btn btn-secondary"
              title="Wikipedia Sample Recording 2"
              aria-label="Play from Wikipedia 2"
              @click="playAudioInside"
            >
              <font-awesome-icon icon="circle-play" />(2)<audio id="rawID.WAudio2"></audio>
            </button>
            <button
              v-show="raw.nButtons > 2"
              class="btn btn-secondary"
              title="Wikipedia Sample Recording 3"
              aria-label="Play from Wikipedia 3"
              @click="playAudioInside"
            >
              <font-awesome-icon icon="circle-play" />(3)<audio id="rawID.WAudio3"></audio>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
 
  <!--TODO: RERECORD PANEL-->
  <div
    v-show="corr.text != ''"
    class="bg-white rounded-3 border border-2 border-slate-200 p-3 shadow-sm"
  >
    <div class="d-flex align-items-start justify-content-between rounded bg-white">
      <button
        class="btn btn-danger text-nowrap"
        @click="reRecorder.isRecordingNow ? soundStop(reRecorder) : soundRecord(reRecorder)"
      >
        <font-awesome-icon :icon="reRecorder.isRecordingNow ? 'circle-stop' : 'microphone'" />
        {{ reRecorder.isRecordingNow ? "Stop" : "ReRecord" }}
        <audio
          id="ReRecAudioPlayer"
          ref="ReRecAudioPlayer"
        ></audio>
      </button>
      Carefully repeat one of the options below.
      <div>
        <button
          class="btn btn-secondary px-4 text-nowrap"
          :disabled="!reRecorder.isAudioAvail"
          @click="getRetry()"
        >
          <font-awesome-icon icon="circle-check" /> Retry
        </button>
      </div>
    </div>
    <div class="form-check">
      <input
        id="radio1"
        v-model="radioFullSentence"
        class="form-check-input"
        type="radio"
        name="radioReRec"
        :value="false"
      />
      <label
        class="form-check-label d-block text-wrap"
        for="radio1"
      >
        &ldquo;{{ corr.text }}&rdquo;
      </label>
    </div>
    <div class="form-check">
      <input
        id="radio2"
        v-model="radioFullSentence"
        class="form-check-input"
        type="radio"
        name="radioReRec"
        :value="true"
      />
      <label
        class="form-check-label d-block text-wrap"
        for="radio2"
      >
        &ldquo;{{ prefix }} {{ corr.text }} {{ suffix }}&rdquo;
      </label>
    </div>
    <div class="form-check">
      <input
        id="beamSearchCheckbox"
        v-model="checked"
        type="checkbox"
      />
      <label for="beamSearchCheckbox">Beam search test {{ checked }}</label>
    </div>
    <div class="form-check">
      <input
        id="providePrefixCheckbox"
        v-model="providePrefix"
        type="checkbox"
      />
      <label for="providePrefixCheckbox">Test provide prefix {{ providePrefix }}</label>
    </div>
  </div>
  <!---- PROGRESS LOG PANEL ---->
  <div class="bg-light w-100  rounded-3 border border-2 border-slate-200 shadow-sm">
    <p>Server Info:</p>
    <div
      ref="scrollContainer"
      style="height: 120px; scroll-behavior: smooth;"
      class="bg-light overflow-y-scroll w-100 "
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
  <div
    v-show="raw.list.length > 0"
    font-size="-2"
  >
    <footer class="text-muted small-caps-legal lh-sm ps-2">
      Copyright 2026 SFK made with WhisperX + Espeak + Piper + Wav2Vec2 + Flask + VueJS. Includes links to audio
      files from <a href="https://commons.wikimedia.org/wiki/Main_Page">Wikimedia Commons</a> under the terms of the
      <a href="https://creativecommons.org/licenses/by-sa/3.0/deed.en">Creative
        Commons Attribution-Share Alike 3.0 Unported</a> license. See documentation.
    </footer>
  </div>
  <!-- <RouterView /> -->
</template>

<style>
#app {
  margin-top: 10px
}

body {
  font-family: system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
  background-color: #f1f5f9;
}

/* Custom interactive word/token button styling */
.border-slate-200 {
  border-color: #e2e8f0 !important;
}

.token-btn {
  background-color: #f8fafc !important;
  border-color: #e2e8f0 !important;
  color: #334155 !important;
  transition: all 0.15s ease-in-out;
  margin: 2px
}

.token-btn-unlikely {
  background-color: #f8fafc !important;
  border-color: #e2e8f0 !important;
  color: #8f8f8f !important;
  font-style: italic;
  margin: 2px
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
  margin: 2px
}


.token-btn-disabled {
  background-color: #ffffff !important;
  border-color: #ffffff !important;
  color: green !important;
  box-shadow: none;
  transition: none;
  margin: 0
}


.token-btn-active:hover {
  background-color: #4338ca !important;
  border-color: #4338ca !important;
  color: #ffffff !important;
}

/* Indicators */
.indicator-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  display: inline-block;
}

.myaudio {
  height: 54px;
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

.myclearbutton {
  float: right;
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

.myletter {
  min-width:0;
  overflow:hidden;
}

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

.phon-row {
    display: flex;
      flex-wrap: wrap;
      justify-content: flex-start;
      width: 100%;
}
.indicator-dot-active {
  background-color: #10b981 !important;
  box-shadow: 0 0 6px rgba(16, 185, 129, 0.9);
}

.indicator-dot-inactive {
  background-color: #cbd5e1 !important;
}

.small-caps-legal {
  font-variant: small-caps;
  font-size: 0.75rem;
  letter-spacing: 0.05em;
}

.small-caps {
  font-variant: small-caps;
  letter-spacing: 0.05em;
}

.btn {
  margin: 2px;
}

.hover-bg:hover {
  background-color: #e2e8f0 !important;
}

.hover-entry:hover {
  border-color: #334155 !important;
  background-color: #1e293b !important;
}

.btn-reset-style {
  background: none;
  cursor: pointer;
}

.btn-reset-style:focus {
  outline: none;
}

.hover-light:hover {
  background-color: #f8fafc !important;
} 

.focus-outline:focus {
  outline: none;
  border-color: #6366f1 !important;
}
</style>