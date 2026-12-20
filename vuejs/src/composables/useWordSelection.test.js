import { describe, expect, it, vi } from "vitest";
import { useWordSelection } from "./useWordSelection.js";

describe("useWordSelection", () => {
  it("resets the selected segment and correction state", () => {
    const setDynamicClip = vi.fn();
    const selection = useWordSelection({
      onMessage: vi.fn(),
      setDynamicClip,
    });
    selection.isOnlyPartialWords.value = true;
    selection.makeWordList({
      words: [{ word: "hello", sent: 0, start: 2, end: 3, idx: 0 }],
    });
    selection.toggleAndUpdateSeg(selection.wordsList.value[0]);
    selection.correctText.value = "hullo";

    selection.wordListReset();

    expect(selection.wordsList.value[0].active).toBe(false);
    expect(selection.wordsList.value[0].disabled).toBe(false);
    expect(selection.currentSeg.value).toMatchObject({
      text: "",
      start: -1,
      end: 0,
      more: false,
    });
    expect(selection.currentSent.value).toBe(-1);
    expect(selection.correctText.value).toBe("");
    expect(setDynamicClip).toHaveBeenLastCalledWith("RecAudioPlayer", -1);
  });

  it("reports clipboard write failures", async () => {
    const onMessage = vi.fn();
    const selection = useWordSelection({
      onMessage,
      setDynamicClip: vi.fn(),
    });
    const originalClipboard = Object.getOwnPropertyDescriptor(navigator, "clipboard");
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText: vi.fn().mockRejectedValue(new Error("permission denied")) },
    });

    try {
      await selection.wordListToClipboard();
    } finally {
      if (originalClipboard) {
        Object.defineProperty(navigator, "clipboard", originalClipboard);
      } else {
        Reflect.deleteProperty(navigator, "clipboard");
      }
    }

    expect(onMessage).toHaveBeenCalledWith("clipboard error:permission denied");
  });
});
