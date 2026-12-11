# Detaillierte Ablauf-Dokumentation

Jede Datei beschreibt **was genau berechnet wird**, **woher Formeln und Methoden kommen**, **welche Zahlen aktuell entstehen**, **was eingeschränkt ist**, **was optimiert werden kann** und **wo das Modell von der Realität abweicht**.

| Schritt | Datei | Status |
|---|---|---|
| Konfiguration | [configuration.md](configuration.md) | umgesetzt |
| Geometrie | [geometry.md](geometry.md) | **überholt** — jetzt Mesh-Input (`data/meshes/*.msh`) |
| Vernetzung | [meshing.md](meshing.md) | umgesetzt (Gmsh, beide Körper) |
| Modalanalyse | [modal_analysis.md](modal_analysis.md) | umgesetzt (scikit-fem, beide Körper) |
| Kontaktpuls | [contact_pulse.md](contact_pulse.md) | umgesetzt, Default |
| Kontaktrechnung | [contact_simulation.md](contact_simulation.md) | angebaut, **nicht validiert** (0 N) |
| Luftschall | [airborne_sound.md](airborne_sound.md) | umgesetzt (Bempp-cl BEM) |
| Audio-Export | [audio_export.md](audio_export.md) | umgesetzt |

**Validierung/Messkampagne** ist noch nicht umgesetzt — es fehlt eine Realaufnahme am Referenzpaar. Ohne sie bleiben Dämpfung, Kontaktkraft und absoluter Pegel Annahmen (siehe [`../assumptions.md`](../assumptions.md)).

## Visualisierung

Optionen für ein Frontend (Streamlit, Gradio, Dash, Panel, FastAPI/React) und einen konkreten Streamlit-Prototyp: [`../Frontend_Optionen.md`](../Frontend_Optionen.md).
