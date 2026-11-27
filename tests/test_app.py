import io
import json
import logging
import time

import pytest
from flask import Response

from backend import app as app_module
from backend import tts, words
from backend.words import to_basiclist


def wait_for_log(caplog, target_message, expecting_error=False, timeout=30.0):
    start_time = time.time()
    while time.time() - start_time < timeout:
        t: str = caplog.text
        if (not expecting_error) and "ERROR" in t:
            pytest.fail(f"ERROR received: {t}")
        elif target_message in t:
            return True
        time.sleep(0.1)
    pytest.fail(f"Thread failed to log '{target_message}' within {timeout} seconds.")


def test_home_page(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Dictate" in response.data
    response2 = client.get("/index.html")
    response3 = client.get("/static/")
    response4 = client.get("/static/index.html")
    assert response.data == response2.data == response3.data == response4.data


def test_unknown_page(client):
    response = client.get("/abeoib")
    assert response.status_code == 404

raw = [
    {"text": "s", "start": 0.0, "end": 0.2, "score": -0.22},
    {"text": "o", "start": 0.2, "end": 0.5, "score": -1.6},
]
corr = [
    {"text": "k", "start": 0.0, "end": 0.2, "score": -1.2},
    {"text": "a", "start": 0.2, "end": 0.5, "score": -1.6},
]
best = [
    {"text": "t", "start": 0.0, "end": 0.2, "score": -0.22},
    {"text": "e", "start": 0.2, "end": 0.5, "score": -0.92},
]

def create_tip_payload(dialect=None):
    with app_module.app.app_context():
        payload = {
            "corr": list(map(to_basiclist, corr)),
            "best": list(map(to_basiclist, best)),
            "raw": list(map(to_basiclist, raw)),
        }
    if dialect:
        payload["dialect"] = dialect
    return payload

def test_no_gop_tips(client, caplog, monkeypatch):
    monkeypatch.setattr(app_module.speechfunc, "GOP", False)

    response = client.post("/tips", json=create_tip_payload())
    assert response.status_code == 200
    tips = response.get_json()
    assert any("Adjust your speech from o to a" in tip for tip in tips)

def test_gop_tips(client, monkeypatch):
    monkeypatch.setattr(app_module.speechfunc, "GOP", True)

    response = client.post("/tips", json=create_tip_payload())
    assert response.status_code == 200
    tips = response.get_json()
    tip = next(tip for tip in tips if "Adjust your speech from e to a" in tip[0])
    assert len(tip) == 4
    assert tip[1] == pytest.approx(0.6)
    assert tip[2:] == [1, 1]

    response2 = client.post("/tips", json=create_tip_payload("xy-ZZ"))
    assert response2.status_code == 200
    tips2 = response2.get_json()
    assert any("Adjust your speech from e to a" in tip[0] for tip in tips2)
    assert tips2 == tips

    response3 = client.post("/tips", json=create_tip_payload("pt-PT"))
    assert response3.status_code == 200
    tips3 = response3.get_json()
    assert any("Adjust your speech from e to a" in tip[0] for tip in tips3)
    assert tips3 != tips


def test_analyze_sentence_ignores_padding_and_preserves_indices(app):
    pad = {"text": "", "start": 0.0, "end": 0.2, "score": -9999}
    sound = {"text": "a", "start": 0.2, "end": 0.5, "score": -1.5}
    other_sound = {"text": "s", "start": 0.0, "end": 0.2, "score": -0.5}

    with app.app_context():
        matched = words.analyze_sentence(
            [pad, sound],
            [pad.copy(), sound.copy()],
            calibration=None,
        )
        insertion = words.analyze_sentence(
            [pad, sound],
            [other_sound, sound.copy()],
            calibration=None,
        )
        deletion = words.analyze_sentence(
            [other_sound, sound.copy()],
            [pad, sound.copy()],
            calibration=None,
        )

    assert len(matched) == 1
    assert matched[0].reason == "weak attempt at target sound"
    assert (matched[0].correct_idx, matched[0].best_idx) == (1, 1)
    assert [
        (problem.kind, problem.best_idx, problem.correct_idx) for problem in insertion
    ] == [("insertion", 0, None), ("unclear", 1, 1)]
    assert insertion[1].reason == "weak attempt at target sound"
    assert [
        (problem.kind, problem.best_idx, problem.correct_idx) for problem in deletion
    ] == [("deletion", None, 0), ("unclear", 1, 1)]
    assert deletion[1].reason == "weak attempt at target sound"


def test_calibration_json_round_trip(tmp_path):
    calibration_file = tmp_path / "calibration.json"
    calibration = words.Dialect_calibration(
        p={"t": words.Phon_calibration(-0.1, [-4.0, -3.0, -2.0, -1.0])},
        percent=[-9.0, -7.0, -6.0, -4.0],
    )
    words.save_calibrations(calibration_file, {"pt-PT": calibration})
    calibrations = words.load_calibrations(calibration_file)

    loaded = calibrations["pt-PT"]
    assert loaded.get_mean("t") == -0.1
    assert loaded.get_percent("t") == [-4.0, -3.0, -2.0, -1.0]

@pytest.mark.parametrize(
    ("dialect", "language"),
    [("pt-PT", "pt"), ("pt", "pt"), ("en-GB", "en"), ("en-US", "en"), ("en", "en"), (None, "")],
)
def test_whisper_language_uses_base_language(dialect, language):
    assert app_module.whisper_language_for_dialect(dialect) == language

@pytest.mark.parametrize(
    ("dialect", "expected"),
    [("pt-PT", "pt"), ("en-GB", "en-gb"), ("en-US", "en-us")],
)
def test_phonemize_uses_preferred_dialect(monkeypatch, dialect, expected):
    calls = {}

    def fake_phonemize(_sentence, language, **_kwargs):
        calls["language"] = language
        return "x\t"

    monkeypatch.setattr(words.phonemizer, "phonemize", fake_phonemize)

    assert words.phonemize_words(["", "word", ""], dialect) == "x"
    assert calls["language"] == expected

def test_piper_voice_uses_underscore_dialect(monkeypatch, tmp_path):
    selected = {}

    def fake_pick_voice(lang, _voice_list):
        selected["lang"] = lang
       

    monkeypatch.setattr(tts, "pick_voice", fake_pick_voice)

    assert tts.voice_model("pt-PT", str(tmp_path), True) is None
    assert selected["lang"] == "pt_PT"


def test_recognize_preset(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        caplog.clear()
        response = client.post("/start_recog", data={"model": "tiny"})
        assert response.status_code == 202
        assert app_module.state.dialect == app_module.STATIC_FILE_DIALECT
        wait_for_log(caplog, "READY ANALYSIS")
        response = client.get("/get_recog")
        assert response.status_code == 200
        json_data = response.get_json()
        wordlist = json_data["words"]
        ok = (
            json_data["is_partial"] == False
            and len(wordlist) > 10
            and len(wordlist) < 40
            and any(x["word"] == "dignidade" and x["sent"] == 1 for x in wordlist)
        )
        if not ok:
            pretty_json = json.dumps(json_data, indent=4)
            print(f"{pretty_json}")
            assert False, "Bad json conditions!"
        wait_for_log(caplog, "READY COMPLETE")
        wait_for_log(caplog, "Loaded synthesis model")

        w = wordlist[10]
        print(w)
        response = client.get(
            "/analyze",
            query_string={
                "start": w["start"],
                "end": w["end"],
                "sent": w["sent"],
                "text": w["word"],
            },
        )
        print(response)
        assert response.status_code == 200
        json_data = response.get_json()
        l = json_data["list"]
        p = json_data["phones"]
        assert l
        assert p

        response = client.get(
            "/analyze",
            query_string={"start": w["start"], "end": w["end"], "sent": w["sent"]},
        )
        assert response.status_code == 200
        json_data = response.get_json()
        l = json_data["list"]
        p = json_data["phones"]
        assert l
        assert p

        response = client.get(
            "/analyze",
            query_string={
                "start": w["start"],
                "end": w["end"],
                "sent": w["sent"],
                "beam": 1,
            },
        )
        assert response.status_code == 200
        json_data = response.get_json()
        l = json_data["list"]
        p = json_data["phones"]
        assert l
        assert p

        assert "ERROR" not in caplog.text  # final check, avoid race conditions


def test_phoneme(client):
    response = client.get("/phoneme_info")
    assert response.status_code == 200
    json_data = response.get_json()
    assert json_data["n"]
    assert len(json_data["n"]) == 3


def test_bad_analysis_request(client):
    response = client.get("/analyze", query_string={"start": 1})
    assert response.status_code == 400


def test_analysis_empty(client):
    response = client.get(
        "/analyze", query_string={"start": "0", "end": "0", "sent": "0"}
    )
    json_data = response.get_json()
    assert json_data["list"] == [] and json_data["phones"] == ""


def test_actual_audio(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        caplog.clear()
        response: Response = client.get("/static/preset.mp3")
        assert response.status_code == 200
        audio = response.get_data()
        assert len(audio)
        print(len(audio))
        response = client.post(
            "/start_recog",
            data={
                "model": "tiny",
                "audio": (io.BytesIO(audio), "myinput.mp3"),
            },
        )
        assert response.status_code == 202
        wait_for_log(caplog, "PARTIAL")
        wait_for_log(caplog, "READY COMPLETE")
        response = client.get("/get_recog")
        assert response.status_code == 200
        json_data = response.get_json()
        assert json_data["dialect"] == 'pt'
        wordlist = json_data["words"]
        ok = (
            json_data["is_partial"] == False
            and len(wordlist) > 10
            and len(wordlist) < 40
            and "unlikely" in wordlist[0]
            and "score" in wordlist[0]
        )
        if not ok:
            pretty_json = json.dumps(json_data, indent=4)
            print(f"{pretty_json}")
            assert False, "Bad json conditions!"


def test_recognize_unknown_lang(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        caplog.clear()
        response = client.post("/start_recog", data={"dialect": "xxx"})
        assert response.status_code == 202
        wait_for_log(caplog, "not a valid language code", expecting_error=True)


def test_recognize_unknown_model(client, caplog):
    with caplog.at_level(logging.INFO, logger="app"):
        caplog.clear()
        response = client.post("/start_recog", data={"model": "notamodel"})
        assert response.status_code == 202
        wait_for_log(caplog, "Invalid model size", expecting_error=True)


# to do later: voice synth test
# to do later: testsuite for retry analysis
