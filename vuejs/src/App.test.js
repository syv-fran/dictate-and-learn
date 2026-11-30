import { render, screen, fireEvent } from '@testing-library/vue';
import { describe, it, expect, vi } from "vitest";
import '@testing-library/jest-dom/vitest'; // toBeVisible etc. lots of handy fns
import { nextTick } from 'vue';
import App from "./App.vue";

// say that window.isSecureContext is true so recorder  doesn't exit early
vi.stubGlobal('isSecureContext', true);

// 2. create fake  MediaStream etc so that record can work...
class FakeMediaStream {
    constructor() { this.active = true; }
    getTracks() { return []; }
}
vi.stubGlobal('MediaStream', FakeMediaStream);

class FakeMediaRecorder {
    static isTypeSupported(_mimeType) {
        return true;
    }
    constructor(stream, options) {
        this.stream = stream;
        this.options = options;
    }
    addEventListener(_event, _callback) {
    
    }
    start() { }
    resume() { }
    stop() { }
}
vi.stubGlobal('MediaRecorder', FakeMediaRecorder);

Object.defineProperty(navigator, 'mediaDevices', {
    value: {
        getUserMedia: vi.fn().mockResolvedValue(new FakeMediaStream()),
    },
    configurable: true,
})

const PRESET_WORDS = [
    "Rotei", "que", "primeiro.", "Todos", "os", "seres", "humanos", "nascem", "livros", "e",
    "iguais,", "em", "dignidade", "e", "em", "direitos.", "Doutado", "se", "trazá-lo", "de",
    "consciência,", "devem", "agir", "uns", "por", "com", "os", "outros", "em", "espírito",
    "de", "fatraidade.",
];

describe("Tabs.vue", () => {
    it("records audio", async () => {
 
        const { container } = render(App);

        const audioPlayer = container.querySelector('#RecAudioPlayer');
        // screen.debug(audioPlayer);
        expect(audioPlayer).not.toBeVisible();
        const clearButton = screen.getByRole("button", { name: "Clear" });
        const recordButton = screen.getByRole("button", { name: "Record" });
        const stopButton = screen.getByRole("button", { name: "Stop" });
        expect(clearButton).toBeDisabled();
        expect(stopButton).toBeDisabled();
        expect(recordButton).toBeInTheDocument();
        await fireEvent.click(recordButton);
        await nextTick();  
        expect(stopButton).toBeEnabled();
        expect(screen.getByRole("button", { name: "Pause" })).toBeInTheDocument();
        await fireEvent.click(stopButton);
        expect(stopButton).toBeDisabled();
        expect(clearButton).toBeEnabled();
        expect(audioPlayer).toBeVisible();
        expect(audioPlayer).toHaveAttribute("aria-label", "User Audio Recording");
    });

    it("gets Happy Path from preset as far as clicking on phoneme info", async () => {
        class FakeEventSource {
            static CLOSED = 2;
            static instances = [];

            constructor(url) {
                this.url = url;
                this.readyState = 1;
                FakeEventSource.instances.push(this);
            }

            emit(data) {
                return this.onmessage({ data });
            }
        }

        const recognition = {
            is_partial: false,
            dialect: "pt-PT",
            words: PRESET_WORDS.map((word, idx) => ({
                word, sent: Math.trunc(idx/5), start: idx, end: idx + 0.5, idx,
            })),
        };
        const NativeURL = globalThis.URL; 
        const analysisPhoneText = 'aba';
        const analysisLetterList = [['a', 5, -0.5, 0.2], ['b', 5, -0.5, 0.2], ['a', 5, -0.8, 0.2]];
        const tips = [ 
            ['Adjust b sound', 0.8, 1, 1, 1],
            ["Adjust a sound", 0.8, 2, 2, 2],
        ];
        const phonemeInfo = {
            a: ["https://dictionary.test/a", "https://audio.test/a.mp3", "phoneme a"],
            b: ["https://dictionary.test/b", "https://audio.test/b.mp3", "phoneme b"],
        };
        const fetchMock = vi.fn(async (input) => {
            const url = new NativeURL(String(input));
            if (url.pathname.endsWith("/start_recog")) {
                return { ok: true, status: 202, statusText: "ACCEPTED" };
            }
            if (url.pathname.endsWith("/get_recog")) {
                return { ok: true, json: async () => recognition };
            }
            if (url.pathname.endsWith("/analyze")) {

                return {
                    ok: true,
                    json: async () => ({
                        list: analysisLetterList,
                        phones: analysisPhoneText
                    }),
                };
            }
            if (url.pathname.endsWith("/phoneme_info")) {
                return { ok: true, json: async () => phonemeInfo };
            }
            if (url.pathname.endsWith("/tips")) {
                return {
                    ok: true,
                    json: async () => tips
                };
            }
            throw new Error(`Unexpected request: ${url}`);
        });

        vi.stubGlobal("EventSource", FakeEventSource);
        const URLWithObjectURL = class extends NativeURL {};
        URLWithObjectURL.revokeObjectURL = vi.fn();
        vi.stubGlobal("URL", URLWithObjectURL);
        vi.stubGlobal("fetch", fetchMock);

        const { container } = render(App);

        await fireEvent.click(screen.getByRole("button", { name: "Preset" }));
        const progress = FakeEventSource.instances[0];
        await progress.emit("Starting log and so on");

        await screen.findByRole("button", { name: "Recognizing..." });

        const startRequest = fetchMock.mock.calls.find(
            ([url]) => String(url).endsWith("/start_recog"),
        );
        expect(startRequest).toBeDefined();
        expect(startRequest[1].method).toBe("POST");
        expect(startRequest[1].body.get("serverfile")).toBe("preset.mp3");
        expect(startRequest[1].body.get("audio")).toBeNull();
        expect(startRequest[1].body.get("dialect")).toBe("");
        expect(startRequest[1].body.get("lang")).toBeNull();

        await progress.emit("READY COMPLETE");
        expect(container.querySelector("#dialectselect").value).toBe("pt-PT");

        expect(fetchMock).toHaveBeenCalledWith(
            expect.stringMatching(/get_recog/),
        );
        const wordButtons = container.querySelectorAll(".token-btn");
        expect(wordButtons).toHaveLength(PRESET_WORDS.length);
        expect(Array.from(wordButtons).every(button =>
            !button.disabled && button.getAttribute("aria-pressed") === "false")).toBe(true);
        expect(screen.queryByRole("textbox", { name: /Correction for/ })).not.toBeInTheDocument();
        await fireEvent.click(wordButtons[0]);
        expect(wordButtons[0].getAttribute("aria-pressed")==="true").toBe(true);
        expect(screen.getByRole("textbox", { name: /Correction for Rotei/ })).toBeInTheDocument();
        await fireEvent.click(wordButtons[0]);
        await fireEvent.click(wordButtons[4]);
        await fireEvent.click(wordButtons[5]);
        expect(screen.getByRole("textbox", { name: /Correction for os/ })).toBeInTheDocument();
        await fireEvent.click(wordButtons[4]);
        await fireEvent.click(wordButtons[6]);
        await fireEvent.click(wordButtons[8]);
        expect(screen.getByRole("textbox", { name: /Correction for seres humanos/ })).toBeInTheDocument();

        expect(screen.getByRole("button", { name: "Copy to Clipboard" }))
            .toHaveAttribute("title", "Copy to Clipboard");
        expect(screen.getByRole("button", { name: "Clear Selection" }))
            .toHaveAttribute("title", "Clear Selection");
        expect(screen.getByRole("button", { name: "Recognize" })).toBeInTheDocument();

        await fireEvent.update(
            screen.getByRole("textbox", { name: /Correction for seres humanos/ }),
            "corrected",
        );
        await fireEvent.click(screen.getByRole("button", { name: "Analyze" }));
        const tipButton = await screen.findByRole("button", {
            name: "Look up phonemes for tip: Adjust b sound",
        });
        expect(tipButton).toHaveAttribute("aria-pressed", "false");

        await fireEvent.click(tipButton);
        expect(tipButton).toHaveAttribute("aria-pressed", "true");
        const corrPanel = screen.getByRole("heading", { name: "Correct Answer" })
            .closest(".position-relative");
        const phoPanel = screen.getByRole("heading", { name: "Best Guess" })
            .closest(".position-relative");
        const corrItems = corrPanel.querySelectorAll(
            '[role="button"][aria-label^="Look up phoneme "]',
        );
        const phoItems = phoPanel.querySelectorAll(
            '[role="button"][aria-label^="Look up phoneme "]',
        );
        expect(corrItems).toHaveLength(3);
        expect(corrItems[1].querySelector(".myphoneme-active")).toHaveTextContent("b");
        expect(corrItems[1]).toHaveAttribute("aria-pressed", "true");
        expect(phoItems[1].querySelector(".myphoneme-active")).toHaveTextContent("b");
        expect(phoPanel).toHaveTextContent("Phoneme b: phoneme b");

        await fireEvent.keyDown(tipButton, { key: "Enter" });
        await fireEvent.keyDown(tipButton, { key: " " });
        expect(tipButton).toHaveAttribute("aria-pressed", "true");

        const secondTipButton = await screen.findByRole("button", {
            name: "Look up phonemes for tip: Adjust a sound",
        });
        await fireEvent.click(secondTipButton);
        expect(secondTipButton).toHaveAttribute("aria-pressed", "true");
        expect(tipButton).toHaveAttribute("aria-pressed", "false");
        expect(corrItems[1]).toHaveAttribute("aria-pressed", "false");
        expect(corrItems[2].querySelector(".myphoneme-active")).toHaveTextContent("a");
        expect(corrItems[2]).toHaveAttribute("aria-pressed", "true");
        expect(phoItems[2].querySelector(".myphoneme-active")).toHaveTextContent("a");
        expect(phoPanel).toHaveTextContent("Phoneme a: phoneme a");

        recognition.dialect = "unknown";
        await progress.emit("READY COMPLETE");
        expect(container.querySelector("#dialectselect").value).toBe("");
    });
});
