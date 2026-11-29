# Detaillierte Ablauf-Dokumentation

Jede Datei beschreibt **was genau berechnet wird**, **woher Formeln und Methoden kommen**, **welche Zahlen aktuell entstehen**, **was eingeschraenkt ist**, **was optimiert werden kann** und **wo das Modell von der Realitaet abweicht**.

| Schritt | Datei | Status |
|---|---|---|
| AP-00 | [AP-00_Konfiguration.md](AP-00_Konfiguration.md) | umgesetzt |
| AP-01/02 | [AP-01-02_Geometrie.md](AP-01-02_Geometrie.md) | **überholt** — jetzt Mesh-Input (`assets/mesh/*.msh`) |
| AP-03/04 | [AP-03-04_Vernetzung.md](AP-03-04_Vernetzung.md) | umgesetzt (Gmsh, beide Koerper) |
| AP-05/06 | [AP-05-06_Moden.md](AP-05-06_Moden.md) | umgesetzt (scikit-fem, beide Koerper) |
| AP-07 | [AP-07-Kontaktpuls.md](AP-07-Kontaktpuls.md) | umgesetzt, Default |
| AP-08 | [AP-08-Kontaktrechnung.md](AP-08-Kontaktrechnung.md) | angebaut, **nicht validiert** (0 N) |
| AP-09/10 | [AP-09-10_Luftschall.md](AP-09-10_Luftschall.md) | umgesetzt (Bempp-cl BEM) |
| AP-11 | [AP-11_Audio.md](AP-11_Audio.md) | umgesetzt |

**AP-12 (Validierung/Messkampagne)** ist noch nicht umgesetzt — es fehlt eine Realaufnahme am Referenzpaar. Ohne sie bleiben Daempfung, Kontaktkraft und absoluter Pegel Annahmen (siehe `config/assumptions.md`).

## Visualisierung

Optionen fuer ein Frontend (Streamlit, Gradio, Dash, Panel, FastAPI/React) und einen konkreten Streamlit-Prototyp: [`../Frontend_Optionen.md`](../Frontend_Optionen.md).
