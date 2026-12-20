export function useAudioPlayback(onMessage) {
  let dynamicClipInitialized = false;

  // initDynamicClip: The segAudioPlayer button needs to play the current 
  // audio segment between start and end. However, we can only add the event listener 
  // to the structure once. We don't know future value of currentSeg.end at init, 
  // but that's OK. it's a callback.

  function initDynamicClip(currentSeg) {
    if (dynamicClipInitialized) { return; }
    const audioData = document.getElementById("segAudioPlayer");
    audioData.addEventListener("timeupdate", () => {
      if (audioData.currentTime >= currentSeg.end) {
        audioData.pause();
        audioData.currentTime = currentSeg.start;
      }
    });
    dynamicClipInitialized = true;
  }

  // setDynamicClip: the current segment can belong to the original recording or a retry. 
  // Whenever the user selects a different segment, call this fn with RecAudioPlayer or 
  // ReRecAudioPlayer  as audio source, + start time.
  
  function setDynamicClip(playerName, start) {
    const segmentAudio = document.getElementById("segAudioPlayer");
    const recordingAudio = document.getElementById(playerName);
    segmentAudio.src = recordingAudio.src;
    if (start >= 0) {
      segmentAudio.currentTime = start;
    }
  }

  // The audio element is a child of the clickable button. Gives friendly messaging.

  function playAudioInside(event) {
    try {
      const audio = event.currentTarget.getElementsByTagName("AUDIO")[0];
      audio.play();
      onMessage("playing from " + audio.currentTime);
    } catch (error) {
      onMessage("cannot play.." + error.message + " at " + event.target.id);
    }
  }

  return { initDynamicClip, playAudioInside, setDynamicClip };
}
