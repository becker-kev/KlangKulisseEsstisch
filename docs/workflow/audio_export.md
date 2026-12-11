# Audio-Export — Audio-Export (detailiert)

## 1. Ziel

Den berechneten Schalldruck `p(t)` in eine abspielbare WAV-Datei ueberfuehren — mit **gemeinsamer Pegelskala fuer alle Varianten**, damit Klangvergleiche nicht durch Einzelnormalisierung verfaelscht werden.

## 2. Was genau berechnet wird

```
samples_float = p(t) · gain                 gain = 0,9
samples_clip  = clip(samples_float, -1, +1)
pcm[i]        = round(samples_clip[i] · 32767)   als int16 (little-endian)
```

WAV-Parameter: mono, 16 Bit, 48 kHz, 14.400 Frames = 0,30 s → Dateigroesse 28.800 Byte + Header.

Aktuelle Werte:

```
p_spitze  = 0,45179 Pa
p_rms     = 0,04606 Pa
peak nach Gain = 0,4066 → -7,8 dBFS
geclippte Samples = 0
```

Zum Vergleich: 0 dBFS int16 = 32768; `-7,8 dBFS = 20 log10(0,407)`.

## 3. Woher die Formeln kommen

- PCM16-Wandlung und WAV-Header: Python-Standardmodul `wave` [7].
- dBFS: `20 log10(A/A_max)` — Standarddefinition digitaler Pegel.
- Gain ist bewusst **frei gewaehlt** (keine physikalische Kalibrierung): die Anleitung warnt ausdruecklich davor, dass eine angenehm laute WAV den falschen Schalldruck repraesentieren kann.

## 4. Einschränkungen

- Keine Mikrofonkalibrierung → absoluter Schalldruck nicht real.
- Mono; kein binaurales Hoeren, keine Kopfbezugsfilter.
- Kein Dither beim Quantisieren (bei 16 Bit und -7,8 dBFS unkritisch).
- Fester Gain kann bei lauteren Varianten clippen — dann muss der Gain global (nicht pro Datei) angepasst werden.
- Kein normalisierter LUFS-Lautheitsmesswert.

## 5. Optimierungspotenzial

1. Gain automatisch aus dem Maximum **aller Varianten** eines Vergleichs bestimmen.
2. Dither (TPDF) beim 16-Bit-Export.
3. Zusaetzliche 24-Bit-/Float-Version fuer Analysezwecke.
4. Binaurale Version mit gemessener HRIR (HRTF).
5. Loudness-Messung (LUFS) statt Peak-only.

## 6. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| Gain 0,9 (willkuerlich) | Mikrofonempfindlichkeit + Vorverstaerker kalibrieren |
| Mono | binaural, Raumanteile, Kopf/Rumpf |
| 8 kHz Bandgrenze | hoerbares Spectrum bis ~20 kHz |
| idealisierter PCM | Wandlerrauschen, Quantisierung, Clock-Jitter |

## 7. Wie sieht das genau aus?

`export_metadata.json`:

```json
{
  "file": "mvp_plate.wav",
  "sample_rate_hz": 48000,
  "gain": 0.9,
  "normalization": "none - gemeinsame Pegelskala fuer alle Varianten",
  "peak_pa": 0.4517918052717734,
  "rms_pa": 0.046063399775464954,
  "clipped_samples": 0
}
```

Pump: `[Audio-Export] WAV geschrieben: mvp_plate.wav (Gain 0.9)`

Abspielen: `pw-play outputs/mvp/mvp_plate.wav`
