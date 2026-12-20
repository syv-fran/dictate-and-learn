import io
import logging
import typing
import wave
from dataclasses import dataclass

import numpy as np
import torch
import torch.nn.functional as F
import torchaudio
import transformers
from torchaudio.models.decoder import ctc_decoder
from whisperx.audio import SAMPLE_RATE

GOP = True

@dataclass(frozen=True)
class PhoneAligner:
    model: transformers.Wav2Vec2ForCTC
    tokenizer: transformers.Wav2Vec2PhonemeCTCTokenizer
    blank_id: int
    sample_rate: int
    frame_duration: float
    device: str

def load_phone_aligner(model_dir: str, local_only: bool, device: str) -> PhoneAligner:
    model_name = "facebook/wav2vec2-xlsr-53-espeak-cv-ft"
    p_model = transformers.Wav2Vec2ForCTC.from_pretrained(
        model_name, cache_dir=model_dir, local_files_only=local_only
    )
    feature_extractor = transformers.Wav2Vec2FeatureExtractor.from_pretrained(
        model_name,
        cache_dir=model_dir,
        local_files_only=local_only,
    )
    p_tokenizer = transformers.Wav2Vec2PhonemeCTCTokenizer.from_pretrained(
        model_name,
        cache_dir=model_dir,
        local_files_only=local_only,
    )
    print(f" {p_tokenizer} ")
    blank_id = getattr(p_model.config, "pad_token_id", 0) if p_tokenizer.pad_token_id==None else p_tokenizer.pad_token_id

    sample_rate = feature_extractor.sampling_rate
    stride_samples = p_model.config.inputs_to_logits_ratio
    return PhoneAligner(
        p_model,
        p_tokenizer,
        blank_id,
        sample_rate,
        stride_samples / sample_rate,
        device,
    )

# Calculate Goodness of Pronunciation: log ratio of a target to its best competitor
# GOP: goodness of pronunciation : metric from CAPT/ASR literature (Witt & Young 2000, wav2vec2-GOP Kim et al.).

def calc_gop(prob_frame:torch.Tensor,label:int,pa:PhoneAligner) ->float:
    log_p_target = prob_frame[label].item()  
    # best competitor: exclude target and blank
    comp = prob_frame.clone()
    comp[label] = -float("inf")
    comp[pa.blank_id] = -float("inf")
    log_p_comp = comp.max().item()
    return log_p_target - log_p_comp    

# Merge loop -
# About logits vs log_probs
# The logits returned by pa.model(...).logits are unnormalized scores, not log-probabilities.
# forced_align expects log_probs, so torch.log_softmax(logits, dim=-1) must be applied first.
# assert scores[i] == log_probs[i, label]: they should match.

# log_probs — shape (T, C) for a single utterance (or (B, T, C) batched).
#  T = number of frames (~20 ms each),
#  C = phoneme vocabulary size (including blank).
# log_softmax(emissions, dim=-1) gives log_probs.
# log_probs[t] is a length-C vector of log-probabilities over all phonemes at frame t,
# i.e. log P(q | t) for every q, and it sums to exp(1) in probability space: sum(exp(log_probs[t])) ≈ 1.
# alignment — shape (T,), integer label per frame from forced_align.
# alignment[i] is the label on the best path at frame i, or blank_id, says which label to treat as target at that frame.
# scores — shape (T,), the log-probability of that chosen label along the path, i.e. scores[i] == log_probs[i, alignment[i]].
# It's a per-frame scalar. 
# emissions / logits — shape (B, T, C), raw unnormalized scores from pa.model(...).logits.


def tokenpath_to_spans(
    aligned_tokens: torch.Tensor,
    logprobs: torch.Tensor,
    pa: PhoneAligner,
    start_time_offset: float    
) -> list:
    current_nonblank_tk:int|None = None
    start_frame:int|None = None
    first_blank:int|None = None
    active_count:int =  0
    prob_sum:float = 0.0
    phoneresult = []

    # we merge things ourselves because torch's merge tokens doesn't include
    # blanks in the span. this also allows us to choose different calculations for scoring.
    
    for i, token in enumerate(aligned_tokens):
        if token == pa.blank_id:
            if first_blank == None:  
                first_blank = i
        else:
            # finalize if we're not at start + we've changed token, or 
            # we have the same token after an intervening gap
            # absorbing blanks into left token : g g -> g, g blanks x -> g x, g blank g -> g g
            if (start_frame is not None and
                    (token != current_nonblank_tk or first_blank is not None)):
                assert active_count > 0, "empty speech???"
                assert current_nonblank_tk is not None
                phoneresult.append(
                    {
                        "text": pa.tokenizer.decode([current_nonblank_tk]),
                        "phoneme": current_nonblank_tk,
                        "start": round(start_time_offset + pa.frame_duration * start_frame, 4),
                        "end": round(start_time_offset + pa.frame_duration * i, 4),
                        # "score": round(torch.mean(scores[start_frame:i]).item(),3) #what whisper does
                        "score":  round(prob_sum / active_count, 3),

                    }
                )
                start_frame = i
                active_count = 0
                prob_sum = 0.0
                
            if start_frame is None:
                start_frame = i
            first_blank = None
            current_nonblank_tk = int(token.item())
            prob_sum += calc_gop(logprobs[i],current_nonblank_tk, pa) if GOP else logprobs[i][current_nonblank_tk].item()
            active_count += 1
    if current_nonblank_tk is not None:
        #   if (first_blank is not None):
        #      i=first_blank #set this for no trailing blanks in final result
        assert active_count > 0, "empty speech at end???"
        assert start_frame is not None
        phoneresult.append(
            {
                "text": pa.tokenizer.decode([current_nonblank_tk]),
                "phoneme": current_nonblank_tk,
                "start": round(start_time_offset + pa.frame_duration * start_frame, 4),
                "end": round(start_time_offset + pa.frame_duration * (i + 1), 4),
                #  "score": round(torch.mean(scores[start_frame:i+1]).item(),3)
                "score": round(prob_sum / active_count, 3),
            }
        )
    return phoneresult

# crop_highlight_end is only useful after beam search extension... can use found_phones if we have it.
#  adjust last entry in highlight when part of a whole sentence, to make it the same.

def crop_highlight_end(l, end, found_phones):

    for c in l:
        if c["start"] < end and c["end"] > end:
            mid = (c["end"] - c["start"]) / 2
            if c["char"] == found_phones[-1] or c["start"] + mid < end:
                c["end"] = end
            else:
                c["start"] = end
    return l

def raw_recog_beam(
    start_offset: float, pa: PhoneAligner, logprobs: torch.Tensor,
) -> tuple[list[dict], str]:

    with torch.inference_mode():
        vocab_dict = pa.tokenizer.get_vocab()  # vocab is a dict eg '<pad>':0, '<unk>':3
        toks = [  # make list ordered by token number- <pad>,<s>,</s>,<unk>
            token for token, idx in sorted(vocab_dict.items(), key=lambda item: item[1])
        ]
        decoder_params = {
            "tokens": toks,
            "lm": None,
            "lexicon": None,
            "nbest": 1,
            "beam_size": 50,
            "blank_token": "<pad>",
            "sil_token": "<pad>",
            "unk_word": "<unk>",
        }
        # constructing decoder each time is inefficent but fine for experiments.
        beam_decoder: torchaudio.models.decoder.CTCDecoder = ctc_decoder(**decoder_params)  # type:ignore
        #BEWARE: if we want language model, we should have stored logits (emissions) as well:logprobs will break.
        hypothesis = beam_decoder(logprobs)
        tokens = hypothesis[0][0].tokens
        text = pa.tokenizer.decode(tokens)
        return phone_align(start_offset, text, pa, logprobs), text
    
    # if we took this seriously by sentence, need to crop results and do beam_chars = crop_highlight_end(beam_chars, end, found_phones)
    # speedups available eg storing sentence emissions separately, tokens..
    # actual : recognise highlight_text, align highlight only.
    # could have two different tensoraudios in the state: one for sentence one for highlight
    # highlight could even check sentence to see if same?


def raw_recog(
    start_offset: float, pa: PhoneAligner, logprobs: torch.Tensor) -> tuple[list[dict], str]:
    # used to pass in raw emissions, but now we do GOP scoring we need the logprobs.

    _greedyprobs, greedypred_ids = torch.max(logprobs[0], dim=-1)
    greedy_chars = tokenpath_to_spans(
        greedypred_ids, logprobs[0], pa, start_offset)
    phones = ""
    for x in greedy_chars:
        phones += x["text"]
    return pad_start(greedy_chars,start_offset), phones


#using the logprobs of the phone model, return times and scores for
#each phone in the string given.
def phone_align(
    start_time_offset: float,
    phones: str,
    pa:PhoneAligner, 
    logprobs: torch.Tensor,
    do_phonemize:bool=False
) -> list[dict]:
    
    logger=logging.getLogger("DAL")
    token_list = pa.tokenizer(phones, do_phonemize=do_phonemize)

    # for i in token_list.input_ids :
    #         d=tokenizer.decoder.get(i,'???')
    #         print(f" {i=} {d}")

        #logger.info("Aligning. %d %d",logprobs.shape[1],len(token_list.input_ids))
    while logprobs.shape[1] < len(token_list.input_ids):
           logger.info("TOO MANY TOKENS: %s, removing some.",phones)
           logger.info(token_list)
           token_list.input_ids.pop()

    targets: torch.Tensor = torch.tensor(
        [token_list.input_ids],
        dtype=torch.int32,
        device=pa.device,
    )
    logger.info("Size of alignments: %d,%d",logprobs.shape[1],len(token_list.input_ids))
    aligned_tokens, _scores = torchaudio.functional.forced_align(logprobs, targets,None,None,pa.blank_id)
    #before GOP we used to use scores: torch.Tensor = scores.exp()  # convert back to probability

    t= tokenpath_to_spans(
        aligned_tokens[0], logprobs[0],pa, start_time_offset,
    )
    return pad_start(t,start_time_offset)

def pad_start(t:list,start_offset:float):
    if (t and t[0] and t[0]['start'] > start_offset):
        t.insert(
            0, # insert blank at start of list
            {
                "text": "",
                "start": start_offset,
                "end": t[0]["start"],
                "score": -9999,
            },
        )
    return t


#Use new audio segment to construct and return one sentence's worth of audio, and its length.
#if is_sentence is true, this is trivially the new segment provided.
#if not, extract full sentence from big_audio, and splice the new segment into the middle.
def construct_retry_audio(
    seg: np.ndarray,
    is_sentence: bool,
    sent_start: float,
    sent_end: float,
    seg_start: float,
    seg_end: float,
    big_audio_in: np.ndarray,
) -> tuple[np.ndarray, float]:
    if is_sentence:
        audio = seg
    else:
        logger=logging.getLogger("DAL")
        logger.info(f"Chopping up audio of size {big_audio_in.size} starting at {sent_start*SAMPLE_RATE }")
        audio = np.concatenate( (
            big_audio_in[int(sent_start * SAMPLE_RATE) : int(seg_start * SAMPLE_RATE)], 
            seg, 
            big_audio_in[int(seg_end * SAMPLE_RATE) : int(sent_end * SAMPLE_RATE)] 
            )) 
    return audio, len(seg) / SAMPLE_RATE


# calculate minimum size of audio sample needed for this model (used for padding)
def get_receptive_field_samples(model) -> int:

    receptive_field = 1
    accumulated_stride = 1

    for kernel_size, stride in zip(
        model.config.conv_kernel,
        model.config.conv_stride,
    ):
        receptive_field += (kernel_size - 1) * accumulated_stride
        accumulated_stride *= stride

    return receptive_field

# For a given audio array in numpy format, do not modify it
# but extract between start and end time and convert to tensors.
# run phone model over it. return audio tensors, and result tensors.

def process_phone_audio(audio_in: np.ndarray, pa: PhoneAligner, start: float, end: float) -> tuple[torch.Tensor, torch.Tensor]: 

    minimum_samples = get_receptive_field_samples(pa.model)
    audio = torch.from_numpy(audio_in)

    if len(audio.shape) == 1:
        audio = audio.unsqueeze(0)

    audio = audio[:, int(pa.sample_rate * start) : int(pa.sample_rate * end)]

    if audio.shape[-1] < minimum_samples:
        audio = torch.nn.functional.pad(audio, (0, minimum_samples - audio.shape[-1]))

    with torch.inference_mode():
        logit_emissions = pa.model(audio.to(pa.device)).logits
        logprobs: torch.Tensor = F.log_softmax(
            logit_emissions, dim=-1
        )  # dim=-1 is the vocabulary dimension. logits->logprobs normalize.
    return audio, logprobs

# yay for fun typing! boo for different abstraction making a seek conditional!

def save_as_wav[T:typing.BinaryIO](samples:np.ndarray, wav_buffer:T)  -> T:
    """
    Helper fn to save numpy array as .wav file for later investigation, 
    or write to anonymous buffer eg testsuite: arg=save_as_wav(array, io.BytesIO())
    """
    pcm_samples = (samples * 32767).astype("<i2")
    with wave.open( wav_buffer, "wb" ) as wav_file: 
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(pcm_samples.tobytes())
        if isinstance(wav_buffer,io.BytesIO):
            wav_buffer.seek(0)
    return wav_buffer
