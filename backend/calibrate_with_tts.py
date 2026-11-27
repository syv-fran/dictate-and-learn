#this calculates for each language, a mean and reference vector of phoneme recognition probabilities.
# You want, per language, a small vector of GOP values that represents "what clean TTS scores look like" 
# for every phoneme in that language,
#  so you can normalize learner GOP against it.
# we have different 'rare event' thresholds for recording means and percentiles. this is deliberate 
# because mean is used in when deciding to issue a pronunciation error, and
#  percentile is only used in the graphics.
        
import argparse
import logging
import os
from collections import defaultdict
from itertools import chain
from pathlib import Path

import numpy as np
import speechfunc
import tts
import whisperx
import words
from piper import PiperVoice

percentiles=[2,5,10,30] # len(percentiles) should be words.BLOCKNOS-1. adjust values for taste.

logger = logging.getLogger(__name__)
model_dir = os.getenv(
    "MODEL_DIR",
    os.path.join(os.getenv("HOME", os.getcwd()), "datasets"),
)
voice_dir=Path("/tmp/piper-voices/")

def load_voice(voice_name:str):
    if not ( voice_dir / (voice_name+'.onnx' )).exists():
            print(f"Downloading {voice_dir}/{voice_name}")
            #voice_name = quote(voice_name, safe="")
            tts.download_voice(voice_name,voice_dir)
    return PiperVoice.load(voice_dir / (voice_name+".onnx"))

def parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Calculates per-phoneme probabilities for Lang Corpus Voice1 ... VoiceN "
    )
    parser.add_argument("dialect",type=str)
    parser.add_argument("corpus",type=str)
    parser.add_argument("voice",type=str)
    args = parser.parse_args(argv)
    return args

def main (argv=None):
    # TODO: we currently need pre-tokenised because setting the flag to get the model to do it causes
    # parse errors. investigate what format it wants.

    # be careful for language code consistency among arguments eg pt vs pt-br, pt-pt, en-us etc.

    if argv and len(argv)>1:
         args = parse_cli_args(argv)
         input=[( args.dialect,args.corpus, args.voice)]
    else:
         input=[("pt-PT", "pt-phon.txt", "pt_PT-tug%C3%A3o-medium"),
                ("en-GB", "en-phon.txt","en_GB-vctk-medium" ),
         ]
    phone_aligner=speechfunc.load_phone_aligner(
                "/tmp/", False, "cpu"
            )
    all_probs: dict[str, words.Dialect_calibration] = {}


    for i in input:
        (dialect,corpus,voice_name)=i
        occurrences=defaultdict(list[float])
        logger.info(f"{voice_name=} ")
        voice:PiperVoice=load_voice(voice_name)

        with open(corpus, 'r') as file:
            for sentence in file:
                print(sentence)
                audio_native_buf=tts.synthesize(sentence,voice)
                with open("audio.wav", "wb") as f: # write to file for inspection before doing any format conversion needed
                        f.write(audio_native_buf.getbuffer())
                audio=whisperx.load_audio("audio.wav")
                _tensor_audio,  tensor_logprobs = (
                    speechfunc.process_phone_audio(
                        audio, phone_aligner, 0, len(audio)/16000,
                    ) 
                ) 
                result = speechfunc.phone_align(0, sentence, phone_aligner, tensor_logprobs)        
                for a in result:
                        phon=a['text']
                        if phon=="": # padding
                            continue
                        occurrences[phon].append(a['score'])
        probs: dict[str, words.Phon_calibration] = {}

        for phon,values_list in occurrences.items():
            bounds=[]
            values=np.asarray(values_list)
            mean=float(values.mean())       
            print(f" {phon} {mean} {len(values_list)}")
            if len(values_list)>=10:
                    bounds= [float(np.percentile(values, p)) for p in percentiles]
            probs[phon] = words.Phon_calibration(
                mean=mean,
                percent=bounds,
            )

        all_values=np.asarray(list(chain.from_iterable(occurrences.values()))) 
        bounds_per_dialect= [float(np.percentile(all_values, p)) for p in percentiles]      
        mean_per_dialect= float(all_values.mean())
        all_probs[dialect] = words.Dialect_calibration(
            default=words.Phon_calibration(
                        mean=mean_per_dialect,
                        percent=bounds_per_dialect),
            p=probs,
           
        )
    calibration_path = Path(__file__).resolve().parent / "calibration.json"
    words.save_calibrations(calibration_path, all_probs)

# should consider ideal corpus, 200-500 words? Maybe even average over multiple Piper voices? 
#could investigate with this, but we don't have a good idea of phoneme coverage per language. Look up huggingface first?
#corpusgen select --language <lang> --input corpus.txt --output selected.txt --algorithm greedy




if __name__ == "__main__":
    main()


