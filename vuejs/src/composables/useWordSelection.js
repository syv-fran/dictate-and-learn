import { ref } from "vue";

export function useWordSelection({ onMessage }) {
  const wordsList = ref([]);
  const currentSeg = ref({ text: "", start: 0, end: 0, audio: null, more: false, isRetry: false });
  const correctText = ref("");
  const isOnlyPartialWords = ref(false);
  const currentSent = ref(-1);

  function initDynamicClip(audioData) {
    if (currentSeg.value.audio != null) { return; }
    audioData.addEventListener("timeupdate", () => {
      if (audioData.currentTime >= currentSeg.value.end) {
        audioData.pause();
        audioData.currentTime = currentSeg.value.start;
      }
    });
  }

  function makeWordList(result) {
    if (wordsList.value.length === result.words.length &&
      wordsList.value.every((item, index) => item.text === result.words[index].word)) {
      wordsList.value.forEach((item, idx, array) => {
        array[idx].sent = result.words[idx].sent;
        array[idx].start = result.words[idx].start || 0;
        array[idx].end = result.words[idx].end || 0;
        array[idx].unlikely = result.words[idx].unlikely || 0;
      });
    } else {
      wordsList.value = result.words.map(obj => ({
        text: obj.word,
        sent: obj.sent,
        start: obj.start || 0,
        end: obj.end || 0,
        unlikely: obj.unlikely || 0,
        id: "w" + obj.idx,
        active: 0,
        disabled: 0,
        correction: "",
      }));
    }

    const segmentAudio = document.getElementById("segAudioPlayer");
    const recordingAudio = document.getElementById("RecAudioPlayer");
    segmentAudio.src = recordingAudio.src;
    initDynamicClip(segmentAudio);
    updateSeg();
    currentSeg.value.audio = segmentAudio;
  }

  function toggleAndUpdateSeg(word) {
    if (word.disabled) { return; }
    word.active = !word.active;
    updateSeg();
  }

  function updateSeg() {
    let done = false;
    const oldSeg = currentSeg.value.text;

    currentSent.value = -1;
    currentSeg.value.text = "";
    currentSeg.value.start = -1;
    currentSeg.value.end = 0;
    currentSeg.value.more = false;

    for (let x = 0; x < wordsList.value.length; ++x) {
      if (wordsList.value[x].active && !done &&
        (currentSent.value === -1 || wordsList.value[x].sent === currentSent.value)) {
        currentSeg.value.text += wordsList.value[x].text + " ";
        if (currentSeg.value.start === -1) {
          currentSeg.value.start = wordsList.value[x].start;
        }
        currentSeg.value.end = wordsList.value[x].end;
        currentSent.value = wordsList.value[x].sent;
      } else if (currentSent.value !== -1) {
        done = true;
        if (currentSeg.value.text !== "" && wordsList.value[x].active) {
          currentSeg.value.more = true;
          break;
        }
      }
    }
    if (isOnlyPartialWords.value) { currentSeg.value.text += " (not ready yet)"; }
    const segmentAudio = document.getElementById("segAudioPlayer");
    const recordingAudio = document.getElementById("RecAudioPlayer");
    segmentAudio.src = recordingAudio.src;
    segmentAudio.currentTime = currentSeg.value.start;
    currentSeg.value.audio = segmentAudio;

    if (currentSeg.value.text !== oldSeg) {
      correctText.value = "";
    }
  }

  function wordListReset() {
    wordsList.value.forEach(item => {
      item.active = false;
      item.disabled = false;
    });
    currentSeg.value.text = "";
  }

  function printable(word) {
    if (word.disabled) {
      return word.correction !== "" ? word.correction + " " : "";
    }
    return word.text + " ";
  }

  function wordListToClipboard() {
    try {
      const text = wordsList.value.map(printable).join("");
      navigator.clipboard.writeText(text);
    } catch (error) {
      onMessage("clipboard error:" + error.message);
    }
  }

  function correctWordsList() {
    if (correctText.value !== "") {
      let doneWork = false;
      for (let x = 0; x < wordsList.value.length; ++x) {
        const word = wordsList.value[x];
        if (word.start >= currentSeg.value.start && word.end <= currentSeg.value.end) {
          word.active = false;
          word.disabled = true;
          if (!doneWork) {
            word.correction = correctText.value;
            doneWork = true;
          } else {
            word.correction = "";
          }
        }
      }
    }
    correctText.value = "";
    updateSeg();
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
  function getCurrentSegContext() {
    return {
      prefix: wordsBeforeStart(currentSeg.value.start, currentSent.value),
      suffix: wordsAtEnd(currentSeg.value.end, currentSent.value),
    };
  }

  return {
    correctText,
    correctWordsList,
    currentSeg,
    currentSent,
    getCurrentSegContext,
    makeWordList,
    isOnlyPartialWords,
    printable,
    toggleAndUpdateSeg,
    updateSeg,
    wordListReset,
    wordListToClipboard,
    wordsList,
  };
}
