import { reactive, ref } from "vue";

const APIHOST = import.meta.env.VITE_APP_HOSTNAME || "http://localhost:5000";

function mapBricks(letter, index) {
  const bricks = [];
  for (let count = 5; count > 0; --count) {
    bricks.push(letter[1] >= count ? "brickfill" : "brickempty");
  }
  return {
    text: letter[0],
    id: `${letter[0]}-${index}`,
    score: letter[2],
    bricks,
    width: letter[3],
  };
}

function createReading(idPrefix) {
  return { active: -1, nButtons: 0, info: "", text: "", list: [], idPrefix };
}

export function useAnalysis({ selection, onMessage }) {
  const { currentSeg, currentSent, correctText, updateSeg, getCurrentSegContext } = selection;
  const tips = ref([]);
  const readings = reactive({
    best: createReading("bestID"),
    corr: createReading("corrID"),
    raw: createReading("rawID"),
  });
  const phonemePanels = Object.entries(readings);
  const panelMinimized = ref({ best: false, corr: false, raw: false });
  const context = ref({ prefix: "", suffix: "" });
  const isTickyBoxTicked = ref(false);
  const provideContext = ref(true);
  const isAnalyzing = ref(false);
  let infoDictionary = null;

  function linkSynthAudio(phones, location) {
    const audio = document.getElementById(location);
    audio.preload = "none";
    audio.src = `${APIHOST}/robot?phones=${encodeURIComponent(phones)}`;
  }

  async function callAnalyze(text, reading) {
    const url = new URL(`${APIHOST}/analyze`);
    url.searchParams.set("start", currentSeg.value.start);
    url.searchParams.set("end", currentSeg.value.end);
    if (provideContext.value) {
      url.searchParams.set("useprefixes", true);
      url.searchParams.set("prefix", context.value.prefix);
      url.searchParams.set("suffix", context.value.suffix);
    }
    if (!currentSeg.value.isRetry) {
      url.searchParams.set("sent", currentSent.value);
    }
    url.searchParams.set("text", text);
    if (isTickyBoxTicked.value && text === "") {
      url.searchParams.set("beam", "true");
    }
    const response = await fetch(url);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(`problem loading analysis: ${response.status} ${data.message}`);
    }
    reading.list = data.list.map(mapBricks);
    reading.active = -1;
    linkSynthAudio(data.phones, `${reading.idPrefix}.AudioPlayer`);
    return data;
  }

  async function getLetters() {
    try {
      isAnalyzing.value = true;
      context.value = getCurrentSegContext();

      if (currentSeg.value.isRetry) {
        currentSeg.value.isRetry = false;
        updateSeg();
      }

      const bestResult = await callAnalyze(currentSeg.value.text, readings.best);
      readings.best.text = currentSeg.value.text;

      let corrected = { list: [] };
      if (correctText.value) {
        corrected = await callAnalyze(correctText.value, readings.corr);
      } else {
        readings.corr.list = [];
      }
      readings.corr.text = correctText.value;

      const original = await callAnalyze("", readings.raw);
      readings.raw.text = original.phones;

      if (!infoDictionary) {
        const response = await fetch(`${APIHOST}/phoneme_info`);
        infoDictionary = await response.json();
        if (!response.ok) {
          throw new Error(`problem loading phoneme info: ${response.status} ${infoDictionary.message}`);
        }
      }
      const content = {
        best: bestResult.list,
        corr: corrected.list,
        raw: original.list,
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
      onMessage(error.message + " during analysis");
    } finally {
      isAnalyzing.value = false;
    }
  }

  function linkDictionary({ phoneme, index, panelKey }) {
    const reading = readings[panelKey];
    if (!infoDictionary || !infoDictionary[phoneme]) {
      reading.active = index;
      reading.nButtons = 0;
      reading.info = "No info available";
      return reading;
    }
    const [url, audioSources, description] = infoDictionary[phoneme];
    document.getElementById(`${reading.idPrefix}.Dict`).href = url;
    audioSources.split(" ").slice(0, 3).forEach((source, sourceIndex) => {
      const audio = document.getElementById(`${reading.idPrefix}.WAudio${sourceIndex + 1}`);
      audio.preload = "none";
      audio.src = source;
    });
    reading.active = index;
    reading.info = `Phoneme ${phoneme}: ${description}`;
    reading.nButtons = audioSources.split(" ").length;
    return reading;
  }

  function clearReadingSelection(panelKey) {
    readings[panelKey].active = -1;
  }

  function updatePanelMinimized({ panelKey, value }) {
    panelMinimized.value[panelKey] = value;
  }

  function updateTipPanels(tip, lookup = false) {
    phonemePanels.forEach(([panelKey, reading], panelIndex) => {
      const index = tip[panelIndex + 2] ?? -1;
      if (index < 0) {
        reading.active = -1;
        return;
      }
      if (!lookup) {
        reading.active = index;
        return;
      }
      const phoneme = reading.list[index];
      if (phoneme) {
        linkDictionary({ phoneme: phoneme.text, index, panelKey });
      }
    });
  }

  function highlightTip(tip) {
    updateTipPanels(tip);
  }

  function selectTip(tip) {
    updateTipPanels(tip, true);
  }

  function isTipSelected(tip) {
    return tip.slice(2, 2 + phonemePanels.length).some(index => index >= 0) &&
      phonemePanels.every(
        ([, reading], index) => (tip[index + 2] ?? -1) === reading.active,
      );
  }

  return {
    callAnalyze,
    isTickyBoxTicked,
    clearReadingSelection,
    getLetters,
    highlightTip,
    isAnalyzing,
    isTipSelected,
    linkDictionary,
    panelMinimized,
    readings,
    context,
    provideContext,
    selectTip,
    tips,
    updatePanelMinimized,
  };
}
