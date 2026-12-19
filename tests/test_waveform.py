"""NLE 真实波形峰值的离线单测。"""
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

from core.media import waveform_peaks


class WaveformTests(unittest.TestCase):
    def make_wav(self, path):
        rate = 16000
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            frames = bytearray()
            for i in range(rate * 4):
                amp = 12000 if i < rate * 2 else 0
                frames += struct.pack("<h", int(amp * math.sin(i * 0.05)))
            w.writeframes(bytes(frames))

    def test_peaks_normalized_and_bucketed(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "a.wav"
            self.make_wav(path)
            peaks = waveform_peaks(path, buckets=8)
            self.assertEqual(len(peaks), 8)
            self.assertAlmostEqual(max(peaks), 1.0, places=3)
            self.assertGreater(peaks[0], 0.5)
            self.assertEqual(peaks[-1], 0.0)

    def test_empty_audio(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "empty.wav"
            with wave.open(str(path), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b"")
            self.assertEqual(waveform_peaks(path, buckets=16), [0.0] * 16)


if __name__ == "__main__":
    unittest.main()
