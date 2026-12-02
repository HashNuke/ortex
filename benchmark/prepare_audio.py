"""Resample the benchmark's mono 24 kHz signed 16-bit WAV to 16 kHz PCM."""
import struct
import sys
import wave
from pathlib import Path

with wave.open(sys.argv[1], "rb") as wav:
    if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, 24000):
        raise ValueError("Expected the original 24 kHz mono 16-bit WAV")
    samples = [v for (v,) in struct.iter_unpack("<h", wav.readframes(wav.getnframes()))]

# Each three input samples yield two linearly interpolated output samples.
out = bytearray()
for i in range(0, len(samples) - 2, 3):
    out.extend(struct.pack("<hh", samples[i], (samples[i + 1] + samples[i + 2]) // 2))
Path(sys.argv[2]).write_bytes(out)
