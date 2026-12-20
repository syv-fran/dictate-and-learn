import collections
import collections.abc
import dataclasses
import json
from pathlib import Path

import flask
import numpy as np
import panphon
import panphon.distance

BLOCKNOS = 5  # Number to multiply score by for UI.
DEFAULT_BLOCK_VALS = [
    -16,
    -14,
    -12,
    -10,
]  # if no calibration file or unknown language, make a base scale for logprobs.


@dataclasses.dataclass
class Phon_calibration:
    mean: float
    percent: list[float]

 
@dataclasses.dataclass
class Dialect_calibration:
    default: Phon_calibration
    p: dict[str, Phon_calibration] = dataclasses.field(default_factory=dict)

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Dialect_calibration":
        phoneme_data: dict = data["p"]
        rebuilt_p: dict[str, Phon_calibration] = {
            phoneme_key: Phon_calibration(**value)
            for phoneme_key, value in phoneme_data.items()
        }
        return cls(
            p=rebuilt_p,
            default=Phon_calibration(**data["default"]),
        )

    def get_mean(self, phon):
        pc = self.p.get(phon)
        return pc.mean if pc else self.default.mean

    def get_percent(self, phon):
        pc = self.p.get(phon)
        return pc.percent if pc else self.default.percent

import panphon

ft = panphon.FeatureTable()

ARTICULATORY_TIPS = {
    ("round", 1): "round your lips",
    ("round", -1): "unround or spread your lips",
    ("voi", 1): "turn on your voice (vibrate your vocal cords)",
    ("voi", -1): "turn off your voice (whisper the sound)",
    ("nas", 1): "let air flow through your nose",
    ("nas", -1): "block air from your nose (keep it oral)",
    ("hi", 1): "raise your tongue higher toward the roof of your mouth",
    ("hi", -1): "lower your tongue slightly",
    ("lo", 1): "open your jaw and lower your tongue",
    ("lo", -1): "close your jaw slightly and raise your tongue",
    ("back", 1): "pull your tongue further back",
    ("back", -1): "push your tongue further forward",
    ("tense", 1): "tense your tongue and mouth muscles",
    ("tense", -1): "relax your tongue and mouth muscles",
    ("cont", 1): "let the air flow continuously without blocking it",
    ("cont", -1): "briefly block the airflow completely",
    ("ant", 1): "move your tongue tip forward toward your teeth/alveolar ridge",
    ("ant", -1): "pull your tongue tip slightly back behind the ridge",
}


def get_feature_tip(
    corr: str,
    best: str,
    raw: str,
    max_diffs: int = 3,
    min_shared_features: int = 15,
) -> str:
    """
    Look at different articulation features of phonemes and produce text tip
    """
    corr_seg,best_seg,raw_seg= ft.word_fts(corr),ft.word_fts(best),ft.word_fts(raw)
    if not corr_seg:
        return ""
    c_seg = corr_seg[0]
    b_seg= best_seg[0]
    r_seg= raw_seg[0]
    shared= b_seg.intersection(r_seg) # pyright: ignore[reportAttributeAccessIssue]

    if len(shared) < min_shared_features:
        return "" 

     # ideally use only the high-confidence shared features against the target
    diffs = {}
    for feature, shared_val in shared.items():
        c_val = c_seg[feature]
        if shared_val != c_val and c_val != 0:
            diffs[feature] = (shared_val, c_val)

    if not diffs:
        return ""
    
    if len(diffs) > max_diffs:
        return ""

    tips = [
        ARTICULATORY_TIPS.get((feat, c_val), f"adjust '{feat}' to {c_val}")
        for feat, (_, c_val) in diffs.items()
    ]

    return f"Reach {corr} :  " + ", and ".join(tips) + "."

def load_calibrations(fname=None) -> dict[str, Dialect_calibration]:
    calibration_fname = Path(__file__).resolve().parent / "calibration.json" if not fname else fname
    if not calibration_fname.is_file():
        return {}
    with open(calibration_fname, mode="r") as infile:
        dict_data: dict = json.load(infile)
    return {
        dialect: Dialect_calibration.from_dict(dialect_data)
        for dialect, dialect_data in dict_data.items()
    }


# Mapping: could be dict or something fancier!
def save_calibrations(
    path, calibrations: collections.abc.Mapping[str, Dialect_calibration]
) -> None:
    data = {
        dialect: calibration.to_dict() for dialect, calibration in calibrations.items()
    }
    with open(path, mode="w") as outfile:
        json.dump(data, outfile, indent=4)


@dataclasses.dataclass
class Problem:
    kind: str  # "substitution" | "insertion" | "deletion" | "unclear"
    confidence: float  # 0..1, low is uncertain
    reason: str  # human-readable, for wording
    best_idx: int | None = None  # index into best
    correct_idx: int | None = None  # ditto
    raw_idx: int | None = None


def insertion_problem(
    best_idx: int, best_phoneme: dict, raw_idx: int | None, confidence: float = 0.7
) -> Problem:
    if raw_idx is not None:
        confidence *= 1.2
    return Problem(
        kind="insertion",
        best_idx=best_idx,
        raw_idx=raw_idx,
        correct_idx=None,
        confidence=confidence,
        reason=f"Extra sound {best_phoneme['text']} ",
    )


def deletion_problem(
    correct_idx: int,
    correct_phoneme: dict,
    raw_idx: int | None,
    confidence: float = 0.7,
) -> Problem:
    if raw_idx is not None:
        confidence *= 0.5
    return Problem(
        kind="deletion",
        best_idx=None,
        correct_idx=correct_idx,
        raw_idx=raw_idx,
        confidence=confidence,
        reason=f"You left out {correct_phoneme['text']}",
    )


def substitution_problem(
    best_phoneme: dict,
    correct_phoneme: dict,
    raw_phoneme: dict | None,
    confidence: float = 0.7,
) -> Problem:

    if confidence == 0.0:
        reason = "Recognizer missed it! It's OK."
    elif correct_phoneme["text"] != best_phoneme["text"]:
        reason = f"Adjust your speech from {best_phoneme['text']} to {correct_phoneme['text']}"
    else:
        assert raw_phoneme
        reason = f"Your {correct_phoneme['text']} was recognized, but sounds closer to {raw_phoneme['text']} "

    return Problem(kind="substitution", confidence=confidence, reason=reason)


# Return number of blocks, representing the strength of the match
# 0 = poor match, BLOCKNOS-1 = best match. Uses phoneme percentiles to calibrate when possible.
def to_blocks(score: float, phon: str, calibration: Dialect_calibration | None) -> int:

    bounds = calibration.get_percent(phon) if calibration else DEFAULT_BLOCK_VALS
    assert len(bounds) + 1 == BLOCKNOS   
    idx = next((i for i, v in enumerate(bounds) if v > score), len(bounds))
    return idx


def unclear_problem(
    same_symbol: bool, raw_different: bool, confidence: float = 0.3
) -> Problem:
    if same_symbol and raw_different:
        reason = "Target was recognised, but a closer match elsewhere"
    elif same_symbol:
        reason = "Weak attempt at target sound"
    else:
        reason = "Unclear audio; neither recognized nor target sound is confident"

    return Problem(kind="unclear", confidence=confidence, reason=reason)

def other_problem(text) -> list[Problem]: 
    return [Problem(kind="unclear",confidence=0.0,reason=text)]

panphon_dist = panphon.distance.Distance()  # initialise panphon distance measurer
panphon_feat = panphon.FeatureTable()
# Building sub_cost: For a start, use articulatory features via panphon  It maps IPA symbols to feature vectors;
# Could also get confusion matrix from someone's real data.

sub_cost_cache = collections.defaultdict(dict)


# keeping symbols:
# WEFR as described in https://koellabs.com/blog/phonemic-transcription-metrics
def sub_cost(x: str, y: str) -> float:
    cost = sub_cost_cache[x].get(y)
    if cost:
        return cost
    sub_cost_cache[x][y] = panphon_dist.weighted_feature_edit_distance([x], [y]) / (
        sum(panphon_feat.weights) * 2
    )

    # else (0.0 if a_ids[i] == b_ids[j] else 1.0)
    return sub_cost_cache[x][y]


# If panphon doesn't cover a symbol (rare languages), fall back to 0/1 for that pair??? or find confusion matrix somewhere for when phoneme X is recognized as Y in correct pronunciations.


# UX potential improvement change:
# rather than using raw, correct, best, can I reconstruct something with best, correct, and runner-up once I know which phonemes have problems?
# eg start with correct, and alter just the phonemes where p(best)>p(correct).


# Sequence alignment: Needleman-Wunsch over phoneme IDs
# Needleman–Wunsch over phoneme IDs with a substitution cost + gap penalty.
# DTW matching - option for boundary-tolerant matching, but since these are discrete symbol sequences, NW better. DTW is for continuous/time series.
# Output: pairs of matched positions plus gaps.


def match_two_sequences_nw(a: list, b: list, gap=1.0, sub_cost_fn=sub_cost,remove_padding:bool=False) -> list[tuple[str,int,int]]:
    """
    Returns list of (i, j) matched pairs and gap operations.
    op list: ('match', i, j) | ('ins', i, None) | ('del', None, j)
    i indexes a (= correct), j indexes b (= best).
    """
    n, m = len(a), len(b)
    # dp[i][j] = cost of aligning a[:i] with b[:j]
    dp = np.full((n + 1, m + 1), np.inf)
    dp[0, 0] = 0.0
    for i in range(1, n + 1):
        dp[i, 0] = dp[i - 1, 0] + gap
    for j in range(1, m + 1):
        dp[0, j] = dp[0, j - 1] + gap

    def cost(x: dict, y: dict):
        x_is_padding = x["text"] == ""
        y_is_padding = y["text"] == ""
        if x_is_padding or y_is_padding:
            # Padding can align with padding, but real phonemes must become gaps.
            return 0.0 if x_is_padding and y_is_padding else float("inf")

        base = sub_cost_fn(x["text"], y["text"])
        sa = x["start"]
        sb = y["start"]
        ea = x["end"]
        eb = y["end"]
        overlap = min(ea, eb) - max(sa, sb)
        min_len = min(ea - sa, eb - sb)

        if overlap <= 0:
            base += 10
        elif overlap < 0.2 * min_len:
            base += 2.0
        return base

    for i in range(1, n + 1):
        for j in range(1, m + 1):
            dp[i, j] = min(
                dp[i - 1, j - 1] + cost(a[i - 1], b[j - 1]),
                dp[i - 1, j] + gap,  # deletion in b (extra in best)
                dp[i, j - 1] + gap,  # insertion in b (missing in best)
            )

    # traceback
    ops = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0 and dp[i, j] == dp[i - 1, j - 1] + cost(a[i - 1], b[j - 1]):
            ops.append(("match", i - 1, j - 1))
            i -= 1
            j -= 1
        elif i > 0 and dp[i, j] == dp[i - 1, j] + gap:
            ops.append(("ins", i - 1, None))  # gap in best: target sound missing
            i -= 1
        else:
            ops.append(("del", None, j - 1))  # gap in correct: extra best sound
            j -= 1
    result = ops[::-1]
    return remove_padding_artefacts(result,a,b) if remove_padding else result


def classify_pair(
    correct: dict,
    best: dict,
    raw: dict | None,
    calibration: Dialect_calibration | None,
    tau_norm: float,
    tau_low_frames: int,
) -> Problem | None:
    """
    correct and best:phonemes, identified as comparable by NW algorithm earlier.
    raw: optional phoneme - the raw output can aid decision.
    calibration: dict trained on tts difficulty of phoneme.
    tau_norm: threshold on normalized GOP below which a phoneme is "bad".
    tau_low_frames: below this number, lower confidence.
    Return a Problem, or None if it's ok.
    """

    # Normalize GOP by the Piper reference for the same target phoneme.
    ref_c: float = calibration.get_mean(correct["text"]) if calibration else 0
    ref_b: float = calibration.get_mean(best["text"]) if calibration else 0
    ref_r: float = calibration.get_mean(raw["text"]) if calibration and raw else 0

    gop_c: float = correct["score"]
    gop_b: float = best["score"]
    gop_r: float = raw["score"] if raw else 0
    flask.current_app.logger.info(
        f"attempting to classify pair :  {correct['text']} , {best['text']}"
    )
    gop_c_norm: float = gop_c - ref_c
    gop_b_norm: float = gop_b - ref_b
    gop_r_norm: float = gop_r - ref_r if raw else 0

    # Too few frames -> low confidence, route to sentence retry later.
    few_frames = (
        (correct["end"] - correct["start"]) / 0.02
        < tau_low_frames  # TODO: take the 0.02 value from model
        or (best["end"] - best["start"]) / 0.02 < tau_low_frames
    )
    same_symbol = correct["text"] == best["text"]
    raw_unlike_best = raw is not None and best["text"] != raw["text"]
    raw_is_correct = raw is not None and raw["text"] == correct["text"]
    good_correct = gop_c_norm > tau_norm
    good_best = gop_b_norm > tau_norm

    flask.current_app.logger.info(
        f"looking at {gop_c_norm=} and {gop_b_norm=} {gop_r_norm=}"
    )
    if not good_correct and not good_best:
        conf = 0.3 * (0.5 if few_frames else 1.0)
        return unclear_problem(same_symbol, raw_unlike_best, confidence=conf)

    if same_symbol and raw_unlike_best:
        conf = 0.1 * (0.5 if few_frames else 1.0)
        # near miss, low confidence suggestion
        return substitution_problem(best, correct, raw, confidence=conf)

    if (good_correct and good_best) or same_symbol:
        # same symbol can be unclear or near miss, but not a substitution
        return None

    if (good_correct and not good_best) or raw_is_correct:
        # Learner realized the intended phoneme; if best is bad, it's a Whisper miss.
        # flag it, but it's not a real problem!
        return substitution_problem(best, correct, raw, confidence=0.0)

    assert good_best and not good_correct
    # Learner produces the recognized phoneme, not target - real substitution.
    conf = min(1.0, abs(tau_norm - gop_c_norm) / max(1e-6, abs(tau_norm)))
    if few_frames:
        conf *= 0.5
    return substitution_problem(best, correct, raw, confidence=conf)


def analyze_sentence(
    correct: list[dict],
    best: list[dict],
    optional_raw: list[dict] | None,
    calibration: Dialect_calibration | None,
    tau_norm=-1.0,
    tau_low_frames=2,
) -> list[Problem]:
    """
    correct: list[dict] for corrected transcript (GOP computed)
    best:    list[dict] for Whisper transcript (GOP computed)
    raw : optional list[dict] for greedy best phonemes
    calibration: language-specific per-phoneme reference difficulty
    """
    raw = [] if optional_raw is None else optional_raw
    # Get list of matches/insertions/deletions
    bops = match_two_sequences_nw(correct, best,remove_padding=True) 
    rops = match_two_sequences_nw(correct, raw)

    raw_match_for_index: list[int | None] = [None] * len(correct)
    if rops:
        for op, k, j in rops:
            if op == "match":
                raw_match_for_index[k] = j

    flask.current_app.logger.info(f"{bops=}")
    problems = []
    for op, i, j, in bops:
        if op == "match":
            assert i is not None and j is not None
            cs, bs  = correct[i], best[j]
            r= raw_match_for_index[i]
            rs= raw[r] if r is not None else None
            prob = classify_pair(cs, bs, rs, calibration, tau_norm, tau_low_frames)
            if prob is None:
                continue
            prob.correct_idx = i
            prob.best_idx = j
            prob.raw_idx = r
            # boundary/bad-overlap guard: if spans don't overlap, downgrade confidence
            overlap = min(bs["end"], cs["end"]) - max(bs["start"], cs["start"])
            if overlap <= 0:
                prob.confidence *= 0.5
                prob.reason += " (boundary uncertain)"
            problems.append(prob)
        elif op == "del":
            # Phoneme in best but not in correct -> extra sound, insertion by learner.
            assert j is not None
            problems.append(insertion_problem(j, best[j], None))
        elif op == "ins":
            # Phoneme in correct but not in best -> deletion by learner.
            assert i is not None
            r = raw_match_for_index[i]
            problems.append(deletion_problem(i, correct[i], r))
    return problems


def remove_padding_artefacts(
    ops: list[tuple],
    correct: list[dict],
    best: list[dict],
) -> list[tuple]:
    cleaned_ops = []
    for op, i, j in ops:
        if op == "match":
            assert i is not None and j is not None
            correct_is_pad = not correct[i]["text"]
            best_is_pad = not best[j]["text"]
            if correct_is_pad and best_is_pad:
                continue
            elif correct_is_pad:
                cleaned_ops.append(("del", None, j))
            elif best_is_pad:
                cleaned_ops.append(("ins", i, None))
            else:
                cleaned_ops.append((op, i, j))
        elif op == "del":
            assert j is not None
            if best[j]["text"]:
                cleaned_ops.append((op, i, j))
        elif op == "ins":
            assert i is not None
            if correct[i]["text"]:
                cleaned_ops.append((op, i, j))
    return cleaned_ops


def create_gop_tips(
    corr: list[dict],
    best: list[dict],
    raw: list[dict] | None,
    calibration: Dialect_calibration | None,
) -> list[tuple[str,float,int,int,int]]:
    """
      Make list of tips explaining pronunciation issues. Raw is optional - None or []. Corr and Best
      currently need to be present. Tips are tuples to be sent to JavaScript, containing index no of
      relevant phoneme(s), or -1 for index not present.
    TODO: what if corr not present? We need to assume text is OK, but still can highlight weak areas. Write this.
    TODO: add more info, suggest word-only vs sentence retry. See notes.
    """
    tips = []
    probs = analyze_sentence(corr, best, raw, calibration)
    for p in probs:
        if not calibration:
            p.reason += " uncalibrated"
        best_idx = (
            -1 if p.best_idx is None else p.best_idx
        ) 
        corr_idx = -1 if p.correct_idx is None else p.correct_idx
        raw_idx = -1 if p.raw_idx is None else p.raw_idx
        tips.append((p.reason, p.confidence, best_idx, corr_idx, raw_idx))

    return tips
