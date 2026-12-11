# KlangKulisseEsstisch

Akustiksimulation „Teller und Löffel": vom Mesh zur WAV.

> **Eingabe:** Ausschliesslich die Gmsh-Meshs unter `data/meshes/`. Die früheren
> IGES/STEP-Generatoren und Visualisierungen wurden entfernt.

Detaillierte Ablauf-Dokumentation: [`docs/workflow/README.md`](docs/workflow/README.md)

> **Naming:** Im Code und in der Config heisst der zweite Körper aus
> Kompatibilitätsgründen weiterhin `messer` (z. B. `geometry.messer`,
> `modal_messer.npz`); in Oberfläche und Prosa wird er „Löffel" genannt
> (`loeffel_*` im Placement). Die Schlüssel bleiben stabil, damit bestehende
> Artefakte und Konfigurationen weiterlesbar sind.

## Setup (uv)

```bash
uv sync
uv run klangkulisse run     # Rechnung -> outputs/mvp/mvp_plate.wav
uv run pytest -q             # schnelle Unit-/Smoke-Tests
uv run pytest -m slow -q     # zusätzlich der langsame End-to-End-Lauf
```

## Projektstruktur

```
KlangKulisseEsstisch/
├── app.py                    # Streamlit-Einstieg (bleibt bewusst im Root)
├── src/klangkulisse/
│   ├── config.py, pipeline.py
│   ├── geometry/             # Szene, Mesh-Input, Gmsh-Setup
│   ├── fem/                  # Modalanalyse (scikit-fem)
│   ├── acoustics/            # BEM, Schalldruck, WAV-Export
│   ├── contact/              # Halbsinuspuls, dynamischer Kontakt
│   └── app/                  # Frontend, CLI, Hintergrund-Jobs
├── config/                   # YAML-Konfiguration
├── data/meshes/              # versionierte Gmsh-Eingaben
├── docs/                     # Ablauf-Dokumentation, Annahmen
├── scripts/                  # Mesh-Erzeugung, Visualisierung
├── tests/
└── outputs/                  # generierte Ergebnisse (gitignoriert)
```

## Die Eingangsdaten

Zwei Gmsh-Meshs, je ein Körper, beide mit benannten Physical Groups:

| Datei | Inhalt |
|---|---|
| `data/meshes/teller.msh` | 4.536 C3D10-Volumenelemente, 3.112 Oberflächendreiecke |
| `data/meshes/loeffel.msh` | Laffe (hohl) + verjüngter Stiel, 1.286 Oberflächendreiecke |

Groups: `SOLID_TELLER`, `FIX_TELLER`, `ACOUSTIC_TELLER`, `SOLID_LOEFFEL`, `FIX_LOEFFEL`, `ACOUSTIC_LOEFFEL`.

Erzeugt werden sie mit:

```bash
uv run python scripts/create_mesh.py
```

**Wichtig:** Es sind exakt diese `.msh`-Dateien, die gerechnet und visualisiert werden — keine Zwischenkonvertierung, kein separates Remeshing.

### Realistischer Teller (21 cm)

Aus deinem Scan und dem Seitenfoto wurde ein zweites Teller-Mesh erzeugt:
`data/meshes/teller_real.msh` mit **Radius 0,105 m**, flacher Mulde,
hochgezogenem Lippenrand und Fussring (0,056–0,067 m). Es hat 9.065
Volumenelemente und 6.000 akustische Dreiecke. Die zugehörige Konfiguration
ist `config/config_real.yaml` (Output nach `outputs/real_plate/`):

```bash
uv run python scripts/create_mesh.py --real-teller
uv run klangkulisse run --config config/config_real.yaml
```

Damit rechnet die Modalanalyse mit der **echten Tellergrösse** statt des
idealisierten 13-cm-Modells. Als Material ist **Porzellan** hinterlegt
(ρ = 2400 kg/m³, E = 70 GPa, ν = 0,22 — typische Annahmen, keine Messwerte).
Die ersten Moden liegen bei **358,6 / 440,5 / 440,6 / 731,9 Hz** (statt 324,
408, 408, 491 Hz im flachen 13-cm-Modell). Für den 21-cm-Teller werden jetzt
**42 Moden** berechnet (bis 7,84 kHz; die 43. liegt bei 8,6 kHz und damit über
dem 8-kHz-Bandlimit), der Löffel bleibt bei 24 Moden (bis 29 kHz). Der BEM-Lauf
ergibt am Mikrofon **1,953 Pa Spitze / 0,154 Pa RMS**; der WAV-Gain wurde für
dieses Szenario auf 0,5 gesenkt (0 geclippte Samples).
Diese Pegel sind weiterhin **modellhaft und unkalibriert** — der Vergleich mit
der Realaufnahme (Validierung) steht noch aus. Die Punktwolken aus Scaniverse
(`*.ply`) dienen nur als Form-/Massstabsreferenz; sie enthalten keine Dreiecke
und keine zuverlässige Höheninformation.

## Interaktive Szenen-App (Streamlit)

```bash
uv run streamlit run app.py
```

Oben in der Sidebar wählst du unter **„Teller-Modell"** zwischen dem
idealisierten 13-cm-Netz und dem realistischen 21-cm-Teller aus Scan/Foto.
Beim Wechsel werden die Netze neu geladen und alte Ergebnisse verworfen;
der Rechen-Button startet die Pipeline anschliessend mit genau dieser
Konfiguration (`--config config/config_real.yaml`).

Die App zeigt Teller und Löffel aus ihren **jeweiligen lokalen Koordinatensystemen**
in einer 3D-Szene. Der Teller wird automatisch auf die globale `z=0`-Ebene
gestellt; der Löffel findet seinen Kontaktpunkt auf der **echten** Teller-
oberfläche (auch bei erhöhtem Rand). Parametern in der Sidebar:

- Anschlagradius und -winkel (Default: Mitte des Tellers),
- Löffel-Rotation X/Y/Z,
- Spalt,
- Auswahl, welcher Tellerrand auf `z=0` steht.

Kamera: Ziehen = drehen, Scrollen = zoomen, Rechtsziehen = pan; die Ansicht startet
schräg von oben. Beim Umstellen von Parametern bleibt die gedrehte Kamera erhalten
(`uirevision` + stabiler Chart-Key). Teller und Löffel werden deckend und weich
schattiert gezeichnet, damit keine inneren Flächen durchscheinen (dunkle Flecken)
und der Fussring nicht von oben sichtbar ist. Mit **„Nur Drahtgitter"** werden
stattdessen nur die Dreieckskanten des Netzes angezeigt — ohne gefüllte Flächen.

Die **modale Anregung `wₘ`** wird direkt im Hauptbereich als zwei Balkendiagramme
(Teller/Löffel) angezeigt — nicht mehr versteckt in einem Expander. Für die
Vorschau wird die Verschiebung des nächstgelegenen FEM-Knotens verwendet
(KDTree); die Akustik selbst nutzt weiterhin die genaue lineare 3D-Interpolation.

Mit **„Rechnen (Moden + BEM)"** wird die volle Kette gestartet — und zwar genau
mit dem Kontaktpunkt und dem Placement, die der Szenen-Kontaktfinder bestimmt
hat (nicht mehr mit den hart codierten Werten aus der Config). Die Pipeline läuft
dafür in einem **separaten Subprozess** (`src/klangkulisse/app/jobs.py`); die
Streamlit-Oberfläche pollt dessen Log und zeigt während der mehreren Minuten
dauerhaft „RECHNUNG LÄUFT" samt aktuellem Rechenschritt und Laufzeit. Die Oberfläche
bleibt bedienbar, ein zweiter Lauf ist gesperrt und kann abgebrochen werden.
Danach zeigt die App Druckspitze, Impuls, Modenzahl, die WAV-Datei und
`run_summary.json`. Ändert man Parameter nach dem Rechnen, erscheint ein Hinweis
zum erneuten Rechnen.

Fehlen die Modendateien (z. B. nach einem frischen Clone, weil `outputs/`
gitignoriert ist), erklärt die App das ausdrücklich und verweist auf den
Rechen-Button, statt still leere Tabellen zu zeigen.

Damit das in Streamlit funktioniert, lesen `scene.py` und `mesh_input.py` die
`.msh`-Dateien über **meshio** statt über Gmsh (`signal.signal()` scheitert in
Worker-Threads).

### Szenarien und Genauigkeit

Der Tab **„Szenarien"** verwaltet benannte Rechnungen:

- **Neues Szenario anlegen** übernimmt auf Wunsch die aktuelle Ausrichtung
  (Kontaktpunkt, Löffelrotation, Spalt) oder lässt eigene Werte eingeben.
- **Genauigkeit pro Szenario:** Akustik-Backend (BEM/Rayleigh), Anzahl der
  BEM-Frequenzstützstellen, Modenzahlen für Teller und Löffel, Bandgrenze
  `f_max` und Export-Gain. Diese Werte werden mit dem Szenario gespeichert.
- Nach **„Szenario anlegen & rechnen"** wird das Szenario unter
  `outputs/scenarios/<id>/` abgelegt: `scenario.json` (alle Parameter),
  `config.yaml` (wirksame Konfiguration), `geometry.json` (aufgelöste Szene)
  sowie Moden, BEM-Response, Druck, WAV und `run_summary.json` im selben
  Ordner. Ein zweites Szenario überschreibt daher keine Ergebnisse.
- Im Tab können gespeicherte Szenarien später ausgewählt, mit allen Parametern
  und Ergebnissen angesehen, erneut berechnet oder gelöscht werden.

Wird ein Szenario mit unveränderten Parametern erneut gerechnet, werden die
gespeicherten Moden (`modal_*.npz`) und die BEM-Response (`bem_response.npz`)
über einen Fingerprint wiedererkannt und wiederverwendet. Die teuren Schritte
(Eigenwertanalyse und die 72 BEM-Frequenzlösungen) entfallen dann. Mit
`uv run klangkulisse run --no-reuse-cache` kann man den Cache bewusst umgehen.

## Als einzelne Windows-EXE bauen

Das Git-Repository enthält einen GitHub-Actions-Workflow
`.github/workflows/build-windows.yml`, der auf `windows-latest` eine
**Einzeldatei-EXE** erzeugt:

1. Änderungen nach GitHub pushen.
2. In GitHub unter **Actions → „Build Windows EXE" → Run workflow** klicken.
3. Nach dem Lauf das Artefakt `KlangKulisseEsstisch-windows` herunterladen,
   die ZIP entpacken und `KlangKulisseEsstisch.exe` doppelklicken.

Die EXE startet Streamlit direkt und öffnet den Browser. `config/` und
`data/meshes/` sind eingebettet und werden beim ersten Start in den
Datenordner `%LOCALAPPDATA%\KlangKulisseEsstisch` kopiert. Dort liegen auch
`outputs/` und `run.log` — sie bleiben nach dem Beenden erhalten. **Hinweise:**

- Die EXE ist gross (mehrere hundert MB) und braucht beim Start einige Sekunden
  zum Entpacken (PyInstaller `--onefile`).
- Bestehende Dateien im Datenordner werden nicht überschrieben (z. B. eigene
  Config-Änderungen). Zum Zurücksetzen den Ordner löschen.
- Der optionale CalculiX-Pfad (`contact.mode: calculix`, Kontaktrechnung) ist **nicht**
  enthalten; der Default-Halbsinuspuls funktioniert.
- Windows-EXEs können nicht unter Linux gebaut werden — dafür ist der
  Windows-Runner in GitHub Actions zuständig.
- Die EXE ist nicht signiert. Falls SmartScreen warnt: „Weitere Informationen"
  → „Trotzdem ausführen".

Lokal auf einem Windows-Rechner ginge derselbe Build mit:

```powershell
uv python install 3.12
uv sync --python 3.12
uv pip install pyinstaller pyinstaller-hooks-contrib
uv run pyinstaller --clean --noconfirm --onefile --console --name KlangKulisseEsstisch --add-data "app.py;." --add-data "config;config" --add-data "data;data" --paths src --collect-all streamlit --collect-all klangkulisse --collect-all meshio --hidden-import gmsh --hidden-import bempp_cl --hidden-import numba --hidden-import skfem scripts/launcher.py
```

## Visualisierung (direkt aus den Meshs)

```bash
uv run python scripts/visualize_mesh.py
```

Erzeugt in `outputs/visualization/`:

- `teller.html`, `loeffel.html`, `szenario.html` — interaktiv (Plotly, im Browser drehen/zoomen)
- `loeffel_draufsicht.html`, `szenario_draufsicht.html` — Draufsicht
- passende `.png`-Dateien mit geglätteter Schattierung

## Ablauf des Laufs

1. **Konfiguration** Konfiguration laden (`config/config.yaml`, `config/materials.yaml`)
2. **Geometrie/03/04** `mesh_input.build_acoustic_surfaces()` liest beide `.msh` und erzeugt die akustischen Flächennetze
3. **Modalanalyse** scikit-fem rechnet **24 massennormierte Moden** pro Körper auf genau denselben Netzen (C3D10/P2, `eigsh`); Teller **elastisch auf dem Fußring gelagert**, höher frequent gedämpft. Die Moden werden kompakt als `modal_*.npz` plus kleine JSON-Zusammenfassung gespeichert.
4. **Kontaktpuls** Halbsinuskraftpuls (J = 1 mN·s, τ = 0,15 ms in der Mitte, kürzer nahe Rand)
5. **Luftschall** bempp-cl BEM auf beiden Körpern in einem Außenraum (72 Stützstellen)
6. **Audio-Export** WAV-Export mit gemeinsamem Gain (0,9)

Aktuelle Ergebnisse (letzter Referenzlauf):

- Teller (erste 8): 323,8; 407,5; 407,7; 491,1; 494,8; 500,1; 533,7; 540,9 Hz (… bis 2.163 Hz)
- Löffel (erste 8): 81,3; 193,9; 778,8; 879,8; 1783,9; 2374,6; 4597,6; 5319,3 Hz (… bis 29.301 Hz)
- 4.536 + 1.755 Volumenelemente, 3.112 + 1.286 = 4.398 BEM-Elemente
- Placement: Laffe 0,5 mm über der Telleroberseite (`geometry.placement`)
- Druck am Mikrofon: Spitze 0,4518 Pa, RMS 0,04606 Pa
- `mvp_plate.wav`: 48 kHz, 16 Bit, 0,30 s, Gain 0,9, Peak ≈ −7,8 dBFS, 0 geclippte Samples

Hinweis: `pressure.npz['spectrum']` ist das **diskrete** NumPy-`rfft` (Pa), nicht
Pa/Hz; die Ruecktransformation mit `irfft` ist damit konsistent. Das BEM-Spektrum
ist auf 8 kHz bandbegrenzt und ab 6,8 kHz weich ausgeblendet. Der absolute Pegel
ist modellhaft und nicht kalibriert (siehe `docs/assumptions.md`).

## Solver-Abhängigkeiten

Die **Modalanalyse (Modalanalyse) läuft komplett in Python** mit `scikit-fem` und
`scipy.sparse.linalg.eigsh`; `ccx` wird dafür nicht mehr benötigt. Die
Frequenzen stimmen mit den vorherigen CalculiX-Werten auf < 1 % überein
(`pytest -m slow`).

`ccx` in `.calculix/bin/ccx` wird nur noch für den optionalen, experimentellen
Kontaktrechnung-Kontaktpfad benötigt (`contact.mode: calculix`). `pygccx` bleibt dafür
als Abhängigkeit installiert.

## Offene Punkte

- Kontaktrechnung (dynamische Kontaktrechnung): Input-Deck und Konfiguration korrigiert, aber weiterhin experimentell → Default bleibt Halbsinus.
- Validierung (Messkampagne/Kalibrierung) fehlt; Dämpfung, Kontakt und Pegel bleiben Annahmen.
- Placement des Löffels relativ zum Teller steht in `config/config.yaml` (`geometry.placement`, 0,5 mm Spalt).

## Hinweis zu Gmsh unter Fedora

Das Python-Paket `gmsh` braucht `libGLU.so.1`. Eine lokale Kopie liegt in `.local-libs/`; `src/klangkulisse/gmsh_setup.py` lädt sie vor dem Import.
