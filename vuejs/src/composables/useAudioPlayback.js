export function useAudioPlayback(onMessage) {
  function playAudioInside(event) {
    try {
      const audio = event.currentTarget.getElementsByTagName("AUDIO")[0];
      audio.play();
      onMessage("playing from " + audio.currentTime);
    } catch (error) {
      onMessage("cannot play.." + error.message + " at " + event.target.id);
    }
  }

  return { playAudioInside };
}
