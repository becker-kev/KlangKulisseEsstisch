# Frontend-Optionen fuer die Szenario-Visualisierung

Ziel: ein interaktives Dashboard, das das Szenario „Teller + Löffel, Anschlag, Abstrahlung zum Mikrofon" zeigt und Varianten vergleichbar macht. **Backend bleibt die bestehende Pipeline** — das Frontend liest deren Artefakte und kann auf Wunsch einen neuen Lauf ausloesen.

Der MVP ist inzwischen als Streamlit-App in `app.py` umgesetzt. Die folgenden
Optionen und das Minimalgerüst dokumentieren den ursprünglichen Entwurf; sie
sind keine Anleitung zum Anlegen einer zweiten App.

## 1. Was das Frontend zeigen soll

| Ansicht | Datenquelle | Nutzen |
|---|---|---|
| 3D-Geometrie + Netze | `teller_volume.msh`, `acoustic_surface_full.npz`, `messer_surface_full.npz` | Kontaktlage, Spalt, Netzdichte pruefen |
| Eigenformen Animation | `modal_teller.npz`, `modal_messer.npz` (`points`, `disp`) | Mode zuhoeren/zuordnen |
| Kraftpuls | `force.csv`, `force_report.json` | Anregung verstehen |
| Spektrum + Zeitreihe | `pressure.npz`, `bem_response.npz` | Klangfarbe, Resonanzen, Nachklang |
| Druckfeld-Schnitt | BEM-Potentialoperatoren auf 2D-Raster (neu berechnen) | Abstrahlung raeumlich sehen |
| Mikrofon | Position + WAV | Hoerprobe direkt im Browser |
| Variantenvergleich | mehrere Output-Verzeichnisse | Formeffekt beurteilen |
| Annahmen | `docs/assumptions.md`, `config/config.yaml` | Transparenz |

## 2. Optionen im Vergleich

| Option | Aufbau | Vorteile | Nachteile | Empfehlung |
|---|---|---|---|---|
| **Streamlit** | Reines Python, `uv run streamlit run app.py` | am schnellsten gebaut; Slider/Upload/Plots eingebaut; direkt in uv integrierbar | weniger Kontrolle ueber Layout, SQL/Auth | **Umgesetzt** |
| **Gradio** | Python, `gr.Blocks` | sehr schnelle UI, Audio-Widget top, Sharing-Link | weniger Datenwidget-Tiefe | gut fuer Demo/Hoerproben |
| **Dash + Plotly** | Python + React unter der Haube | sehr gute Plotly-Interaktivitaet, Dashboards | mehr Boilerplate | gut fuer Analyse-Dashboard |
| **Panel / HoloViz** | Python, param-basierte Widgets | wissenschaftlich sauber, gute 3D-Integration (vtk/pyvista) | kleineres Oekosystem | gut fuer scientific computing |
| **Jupyter + Voilà** | Notebook als App | existierende Analyse direkt teilbar | nicht fuer Produktion | schneller Prototyp |
| **FastAPI + React/Three.js** | getrenntes Backend/Frontend | professionell, performante 3D-Viz, Mehrbenutzer | groesster Aufwand | spaeter, wenn Deployment/Team |

## 3. Empfohlene Architektur (MVP)

```mermaid
graph LR
  A[config/*.yaml] --> B[uv run klangkulisse run]
  B --> C[outputs/mvp/*.npz, *.json, *.wav]
  C --> D[Streamlit App]
  D --> E[3D: Plotly Mesh3d / PyVista]
  D --> F[Plots: Plotly]
  D --> G[Audio: st.audio]
  D --> H[What-if: Slider -> config -> Background-Rerun]
```

**Wichtig:** scikit-fem-Modalanalyse (~7 s) und BEM (~50 s) sind zu langsam fuer „Slider → sofortiges Ergebnis". Daher:

1. Artefakte cachen (`st.cache_data`).
2. Parameter-Aenderungen nur als **Vorschau** interpretieren (z. B. Pulsparameter direkt im Frontend nachrechnen).
3. Den kompletten Neulauf ueber einen Button starten und Status anzeigen. Die
   aktuelle App startet die Pipeline als **separaten Subprozess** (`jobs.py`)
   und pollt dessen Log per `st.fragment(run_every="2s")`; dadurch bleibt die
   Oberflaeche waehrend der mehreren Minuten bedienbar und der Status sichtbar.

## 4. Umsetzungsschritt (Streamlit)

```bash
uv run streamlit run app.py
```

Ursprüngliches Minimalgerüst (heute durch `app.py` ersetzt):

```python
import json, wave
from pathlib import Path
import numpy as np
import plotly.graph_objects as go
import streamlit as st

OUT = Path("outputs/mvp")

st.title("Teller & Messer — Akustik-Szenario")
mode = st.selectbox("Ansicht", ["Geometrie", "Moden", "Druck", "Hoerprobe"])

if mode == "Geometrie":
    d = np.load(OUT / "acoustic_surface_full.npz")
    st.plotly_chart(go.Figure(go.Mesh3d(
        x=d["vertices"][:, 0], y=d["vertices"][:, 1], z=d["vertices"][:, 2],
        i=d["elements"][:, 0], j=d["elements"][:, 1], k=d["elements"][:, 2],
        opacity=0.7,
    )))

elif mode == "Moden":
    d = np.load(OUT / "modal_teller.npz")
    idx = st.slider("Mode", 0, len(d["ids"]) - 1)
    f = d["frequency_hz"][idx]
    st.write(f"Mode {idx + 1}: {f:.0f} Hz, zeta={d['damping_ratio'][idx]}")
    # Animation: d["points"] + d["disp"][idx] * sin(phase)

elif mode == "Druck":
    p = np.load(OUT / "pressure.npz")
    st.plotly_chart(go.Figure(data=go.Scatter(
        x=p["time_s"][:2000], y=p["pressure_pa"][:2000] * 1e3,
    )), use_container_width=True)  # mPa

elif mode == "Hoerprobe":
    st.audio(str(OUT / "mvp_plate.wav"))
    meta = json.loads((OUT / "export_metadata.json").read_text())
    st.json(meta)
```

## 5. Was man direkt im Frontend nachrechnen kann (ohne Solver)

| Parameter | Formel / Effekt | Quelle |
|---|---|---|
| Pulsdauer tau | Nullstelle bei `f = 1/(2 tau)`; kuerzer → mehr Hoehen | Kontaktpuls |
| Gain | `dBFS = 20 log10(gain · p_peak / 32768)` | Audio-Export |
| Mikrofonabstand | `p ~ 1/R`, Laufzeit `R/c0` | Rayleigh/BEM |
| Moden-Frequenz | `f ~ h` (Plattendicke), `~1/r²` (Radius) | Plattentheorie |
| Daempfung zeta | Nachklangzeit `t_60 ≈ 3/(zeta · f)` (ta 20 dB: `~2/(zeta·f)`) | Modenlehre |

Solche „Quick What-if" koennen mit NumPy in Millisekunden passieren — ideal fuer Slider.

## 6. Einschränkungen des Frontends

- Zeigt nur **Modellergebnisse**, keine Messung — Validierung (Validierung) fehlt.
- 3D-Qualitaet haengt am Netz (DP0-Dreiecke); keine echte CAD-Darstellung.
- Kein Echtzeit-Solver; eine Neuberechnung (24 Moden + BEM) dauert mehrere Minuten.
- BEM-Druckfeld braucht zusaetzliche Potentialauswertung auf einem Raster (Rechenzeit).
- Streamlit ist Single-User-orientiert; fuer Team/Deployment Later FastAPI+React.

## 7. Empfehlung

1. **Umgesetzt:** Streamlit + Plotly (`app.py`) mit Szenenansicht, modalen
   Gewichten, Rechenstatus und Ergebnissen.
2. **Danach:** PyVista fuer richtige 3D-Mod Animation und Schnittflaechen.
3. **Spaeter:** FastAPI + Three.js, wenn mehrere Nutzer, echte Neuberechnung und Rollen/Rechte gebraucht werden.

Sag Bescheid, wenn ich den Streamlit-Prototyp direkt anlegen soll — dann passe ich `pyproject.toml` und `README.md` entsprechend an.
