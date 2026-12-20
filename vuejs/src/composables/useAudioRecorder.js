import { reactive } from "vue";

export function useAudioRecorder(elementId, onMessage) {
  const recorder = reactive({
    isAudioAvail: false,
    isRecordingNow: false,
    isRecordingPaused: false,
    audioChunks: [],
    mediaRecorder: null,
    element: elementId,
    blob: null,
  });

  function soundPause() {
    recorder.isRecordingPaused = true;
    recorder.isRecordingNow = false;
    recorder.mediaRecorder.pause();
  }

  function soundStop() {
    recorder.isRecordingPaused = false;
    recorder.isRecordingNow = false;
    recorder.isAudioAvail = true;
    recorder.mediaRecorder.stop();
    // to remove the Record button from the browser tab, must stop each track individually!
    recorder.mediaRecorder.stream.getTracks().forEach(track => track.stop());
  }

  async function soundRecord() {
    if (recorder.isRecordingPaused) {
      recorder.isRecordingPaused = false;
      recorder.isRecordingNow = true;
      recorder.mediaRecorder.resume();
      return;
    }
    if (recorder.isAudioAvail) {
      const ok = confirm("Clear existing recording?");
      if (!ok) { return; }
      clearAudio();
    }
    if (!window.isSecureContext) {
      onMessage("Recording function cannot run: insecure context.");
      return;
    }
    recorder.isRecordingNow = true;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      let options = { mimeType: "audio/webm" };

      if (!MediaRecorder.isTypeSupported("audio/webm")) {
        options = { mimeType: "audio/mp4" };
      }
      recorder.mediaRecorder = new MediaRecorder(stream, options);
      recorder.mediaRecorder.addEventListener("dataavailable", event => {
        if (!event.data || event.data.size === 0) {
          return;
        }
        recorder.audioChunks.push(event.data);
      });
      recorder.mediaRecorder.addEventListener("stop", () => {
        recorder.blob = new Blob(recorder.audioChunks);
        recorder.audioChunks = [];
        const audio = document.getElementById(recorder.element);
        audio.src = URL.createObjectURL(recorder.blob);
      });
      recorder.mediaRecorder.start();
    } catch (error) {
      recorder.isRecordingNow = false;
      onMessage(error.message);
    }
  }

  function clearAudio() {
    const audio = document.getElementById(recorder.element);
    if (audio) {
      URL.revokeObjectURL(audio.src);
      // the Play Clip button may have one of two sources (RecAudioPlayer vs ReRec) 
      // Deactivate it if it's using the source we are wiping.

      const segmentAudio = document.getElementById("segAudioPlayer");
      if (segmentAudio?.src === audio.src) {
        segmentAudio.removeAttribute("src");
      }
      audio.removeAttribute("src");
    }
    if (recorder.mediaRecorder) {
      if (recorder.mediaRecorder.state !== "inactive") {
        soundStop();
      }
      recorder.mediaRecorder = null;
    }
    recorder.isAudioAvail = false;
    recorder.isRecordingPaused = false;
    recorder.blob = null;
    recorder.audioChunks = [];
  }

  // Load a preset audio file into the recorder.

  function loadAudio(source) {
    const audio = document.getElementById(recorder.element);
    audio.src = source;
    audio.preload = "metadata";
    recorder.isAudioAvail = true;
  }

  return { recorder, soundPause, soundRecord, soundStop, clearAudio, loadAudio };
}
