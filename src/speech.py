"""Bounded, local Qwen3-ASR audio decoding. No audio files, cloud, or booking writes."""
from __future__ import annotations
import io, re, wave
from pathlib import Path
from functools import lru_cache
from time import perf_counter
from .selective import suggest
MODEL_DIR=Path(__file__).resolve().parents[1]/".local-models"/"qwen3-asr"
MODEL_FILES=("conv_frontend.onnx","encoder.int8.onnx","decoder.int8.onnx","tokenizer/vocab.json","tokenizer/merges.txt","tokenizer/tokenizer_config.json")
MAX_SECONDS=20
MAX_BYTES=MAX_SECONDS*16000*2+4096

def available():
    import importlib.util
    return importlib.util.find_spec("sherpa_onnx") is not None and all((MODEL_DIR/f).is_file() for f in MODEL_FILES)

def parse_wav(data):
    if not data or len(data)>MAX_BYTES:
        raise ValueError("Audio exceeds limit.")
    try:
        with wave.open(io.BytesIO(data),"rb") as w:
            if w.getnchannels()!=1 or w.getsampwidth()!=2 or w.getframerate()!=16000 or w.getcomptype()!="NONE":
                raise ValueError("Use 16 kHz mono, 16-bit PCM WAV.")
            frames=w.getnframes()
            if not 1600<=frames<=MAX_SECONDS*16000:
                raise ValueError("Record between 0.1 and 20 seconds.")
            raw=w.readframes(frames)
            if len(raw)!=frames*2:
                raise ValueError("Truncated WAV.")
    except (wave.Error,EOFError,OverflowError) as e:
        raise ValueError("Invalid WAV.") from e
    return raw,frames/16000

def normalize_spoken_time(text):
    """Normalize explicitly marked supported times; preserve all other text verbatim."""
    pairs=[
        (r"\b(?:9|nine)\s*(?:a\.?\s*m\.?|in the morning)\b|सुबह\s*(?:9|९|नौ)\s*बजे","09:00"),
        (r"\b(?:11|eleven)\s*(?:a\.?\s*m\.?|in the morning)\b|सुबह\s*(?:11|११|ग्यारह)\s*बजे","11:00"),
        (r"\b(?:2|two)\s*(?:p\.?\s*m\.?|in the afternoon)\b|दोपहर\s*(?:2|२|दो)\s*बजे","14:00"),
        (r"\b(?:4|four)\s*(?:p\.?\s*m\.?|in the afternoon)\b|(?:शाम|दोपहर)\s*(?:4|४|चार)\s*बजे","16:00"),
    ]
    substitutions=[]
    normalized=text
    for pattern,slot in pairs:
        def replace(match):
            substitutions.append({"spoken":match.group(0),"slot":slot})
            return slot
        normalized=re.sub(pattern,replace,normalized,flags=re.I)
    return normalized,substitutions

@lru_cache(maxsize=1)
def recognizer():
    if not available():
        raise RuntimeError("Local speech model not installed.")
    import sherpa_onnx
    return sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
        conv_frontend=str(MODEL_DIR/"conv_frontend.onnx"),encoder=str(MODEL_DIR/"encoder.int8.onnx"),
        decoder=str(MODEL_DIR/"decoder.int8.onnx"),tokenizer=str(MODEL_DIR/"tokenizer"),
        num_threads=2,sample_rate=16000,feature_dim=128,provider="cpu",max_total_len=512,max_new_tokens=128,temperature=1e-6,seed=42)

def transcribe(data,*,decode=None,predictor=None):
    raw,seconds=parse_wav(data)
    import numpy as np
    samples=np.frombuffer(raw,dtype="<i2").astype(np.float32)/32768
    # Silence detection reduces hallucinated speech; it does not certify ASR correctness.
    if float(np.sqrt(np.mean(samples*samples)))<0.003:
        return {"text":"","duration_seconds":seconds,"asr_ms":0,"intent_ms":0,"model":"Qwen3-ASR 0.6B",
                 "analysis":{"choice":None,"model_choice":None,"abstained":True,"requires_review":True,"reason":"No audible speech detected."}}
    start=perf_counter()
    if decode is None:
        rec=recognizer();stream=rec.create_stream();stream.accept_waveform(16000,samples);rec.decode_stream(stream)
        text=stream.result.text
    else:text=decode(samples)
    text=str(text).strip()
    if len(text)>2000:raise ValueError("Transcript exceeds maximum length.")
    asr_ms=round((perf_counter()-start)*1000,1)
    start=perf_counter()
    analysis=suggest(text,**({"predictor":predictor} if predictor else {})) if text else {"choice":None,"model_choice":None,"abstained":True,"requires_review":True,"reason":"No transcript returned."}
    normalized,substitutions=normalize_spoken_time(text)
    return {"text":text,"normalized_text":normalized,"time_normalizations":substitutions,"duration_seconds":seconds,"asr_ms":asr_ms,"intent_ms":round((perf_counter()-start)*1000,1),
            "model":"Qwen3-ASR 0.6B","analysis":analysis}
