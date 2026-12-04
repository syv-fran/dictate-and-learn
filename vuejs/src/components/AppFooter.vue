<script setup>
defineProps({
  visible: { type: Boolean, required: true },
  isTickyBoxTicked: { type: Boolean, required: true },
  provideContext: { type: Boolean, required: true },
});
const emit = defineEmits([
  "update:isTickyBoxTicked", 'update:provideContext'
]);
</script>

<template>
  <div v-show="visible" font-size="-2">
    <footer class="text-muted small-caps-legal lh-sm ps-2">
      Copyright 2026 SFK made with WhisperX + Espeak + Piper + Wav2Vec2 + Flask + VueJS. Includes links to audio
      files from <a href="https://commons.wikimedia.org/wiki/Main_Page">Wikimedia Commons</a> under the terms of the
      <a href="https://creativecommons.org/licenses/by-sa/3.0/deed.en">Creative
        Commons Attribution-Share Alike 3.0 Unported</a> license. See documentation.
    </footer>

  <div class="form-check">
    <input id="RandomCheckbox" :checked="isTickyBoxTicked" type="checkbox"
      @change="emit('update:isTickyBoxTicked', $event.target.checked)" />
    <label for="RandomCheckbox">[Beam search] test {{ isTickyBoxTicked }}</label>
  </div>
  <div class="form-check">
    <input id="provideContextCheckbox" :checked="provideContext" type="checkbox"
      @change="emit('update:provideContext', $event.target.checked)" />
    <label for="provideContextCheckbox">Test provide prefix {{ provideContext }}</label>
  </div>
  </div>
</template>

<style scoped>
.small-caps-legal {
  font-variant: small-caps;
  font-size: 0.75rem;
  letter-spacing: 0.05em;
}
</style>
