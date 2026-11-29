"""AP-11: PCM-WAV-Export auf gemeinsamer Pegelskala."""

from __future__ import annotations

import json
import wave
from typing import Any

import numpy as np

from .config import output_path


def write_wav(cfg: dict[str, Any], pressure_pa: np.ndarray, sample_rate: int) -> dict[str, Any]:
    gain = float(cfg["export"]["gain"])
    filename = cfg["export"]["wav_filename"]
    samples = np.clip(pressure_pa * gain, -1.0, 1.0)
    clipped = int(np.sum(np.abs(samples) >= 1.0))
    if clipped:
        print(
            f"[AP-11] WARNUNG: {clipped} Samples geclippt; "
            "export.gain in config/config.yaml senken."
        )
    pcm = np.rint(samples * 32767.0).astype("<i2")

    path = output_path(cfg, filename)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())

    meta = {
        "file": path.name,
        "sample_rate_hz": sample_rate,
        "gain": gain,
        "normalization": "none - gemeinsame Pegelskala fuer alle Varianten",
        "peak_pa": float(np.max(np.abs(pressure_pa))),
        "rms_pa": float(np.sqrt(np.mean(pressure_pa**2))),
        "clipped_samples": clipped,
    }
    output_path(cfg, "export_metadata.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return meta
