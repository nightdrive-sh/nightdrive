"""parakeet.py: NVIDIA's Parakeet (the full parakeet-tdt-0.6b-v3, the one Voxtype downloads) kept loaded in memory with
onnx-asr, on the CPU. It hears every dictation first: its English is the best of #3814's models, and its text tells the
language (route.py). Needs the plugin's venv (install.sh): onnx-asr, onnxruntime, numpy."""

import os
import wave
import io

import numpy as np
import onnx_asr
import onnxruntime as ort

MODEL = "nemo-parakeet-tdt-0.6b-v3"
MODEL_DIR = os.path.expanduser("~/.local/share/voxtype/models/parakeet-tdt-0.6b-v3")
# onnxruntime's default takes every core, the M2's efficiency cores too, and a dictation then took 0.5–1.2 s; 8 threads
# (its performance cores) keep it at ~0.45 s, as fast as Voxtype's own Parakeet
THREADS = min(8, os.cpu_count() or 8)


class Parakeet:
    def __init__(self):
        so = ort.SessionOptions()
        so.intra_op_num_threads = THREADS
        self.model = onnx_asr.load_model(MODEL, MODEL_DIR, sess_options=so)

    def transcribe(self, wav):
        """The text for WAV bytes (16-bit PCM; Voxtype records 16 kHz mono)."""
        with wave.open(io.BytesIO(wav)) as w:
            rate, channels = w.getframerate(), w.getnchannels()
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        audio = pcm.astype(np.float32) / 32768
        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
        if audio.size == 0:
            return ""
        return self.model.recognize(audio, sample_rate=rate).strip()
