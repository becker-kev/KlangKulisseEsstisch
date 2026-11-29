# Changelog

## 0.8.1 — Windows-EXE Build korrigiert

- Fix: `app.py` wird jetzt ins Bundle aufgenommen — vorher startete die EXE
  mit „Datei nicht gefunden".
- Fix: Der Rechnungs-Subprozess ruft in der EXE jetzt die CLI desselben
  Programms auf (Modus `cli`) statt `sys.executable -m ...`; das hatte die
  Streamlit-App endlos neu gestartet.
- Fix: Config, Netze und Ergebnisse liegen dauerhaft unter
  `%LOCALAPPDATA%\KlangKulisseEsstisch` statt im temporären Bundle-Ordner.
- Der Browser öffnet jetzt automatisch (`--server.headless=false`).
- Fix: Im Bundle wurde `global.developmentMode` fälschlich als `true`
  erkannt; der Browser öffnete Port 3000 (Vite) statt des echten
  Streamlit-Servers → „Verbindung verweigert". Jetzt explizit `false` und
  ein freier Port für Server und Browser.

## 0.8.0 — Windows-EXE Build

- Neu: `scripts/launcher.py` startet die Streamlit-App aus einem PyInstaller-Bundle.
- Neu: `.github/workflows/build-windows.yml` baut auf `windows-latest` eine
  Einzeldatei-EXE (`KlangKulisseEsstisch.exe`) als Actions-Artefakt.
- README: Anleitung für GitHub-Actions-Build und lokalen Windows-Build.
- Hinweis: Der optionale CalculiX-AP-08-Pfad ist in der EXE nicht enthalten.

## 0.7.0 — Realistisches Teller-Mesh aus Scan/Foto

- Neu: `assets/mesh/teller_real.msh` (21 cm Durchmesser, flache Mulde,
  Lippenrand, Fussring 0,056–0,067 m) und `config/config_real.yaml`.
  Erzeugbar mit `python scripts/create_mesh.py --real-teller`.
- `fem_modal`: baut das skfem-P2-Netz jetzt direkt aus den meshio-Arrays,
  statt `from_meshio` zu verwenden — dabei wurden bei rotationssymmetrischen
  Netzen Nahtknoten verschoben. Die Knotenzuordnung ist wieder exakt.
- `mesh_input`/`scene`: der Physical-Group-Prefix kommt vom Körper, nicht
  vom Dateinamen (`teller_real.msh` nutzt weiterhin `ACOUSTIC_TELLER`).
- Akustische Oberseiten werden nicht mehr nur bei exakt `z = +h/2`
  erkannt, sondern über `z > 0` — nötig für Mulde und hochgezogenen Rand.
- Teller-Material jetzt **Porzellan** (`materials.yaml`: ρ=2400 kg/m³,
  E=70 GPa, ν=0,22) statt generischer Keramik; CalculiX-Deck und Doku
  entsprechend angepasst.
- Neue Moden des realen Tellers mit Porzellan: 358,6 / 440,5 / 440,6 /
  731,9 Hz … (flaches 13-cm-Modell: 323,8 / 407,5 / 407,7 / 491,1 Hz).
- Kompletter BEM-Lauf mit echtem Teller und 42 Moden: 1,953 Pa Spitze /
  0,154 Pa RMS; Gain in `config_real.yaml` auf 0,5 gesenkt (0 geclippte Samples).
- Streamlit: neues Dropdown **„Teller-Modell"** in der Sidebar. Die App lädt
  Netze/Artefakte der gewählten Konfiguration und startet den Subprozess mit
  `--config`; beim Wechsel werden alte Ergebnisse verworfen.
- `modal.n_modes_teller` / `n_modes_messer` erlauben pro Körper verschiedene
  Modenzahlen. `config_real.yaml` nutzt **42 Tellermoden** (bis 7,84 kHz, also
  das ganze 8-kHz-Band) und 24 Löffelmoden (bis 29 kHz). Damit sind die
  4-kHz-Moden (4046/4048 Hz) und die Moden bei 3073/3076 Hz vollständig
  enthalten.

## 0.6.0 — Review: Korrektheit, Tempo und stabiler Rechenstatus

- **Kontaktpunkt:** `_closest_on_triangles` projiziert jetzt auf Kanten und
  Dreiecksebene statt auf fehlerhafte baryzentrische Regionen; Regressionstests
  gegen Brute-Force.
- **Loeffel-Placement:** FEM-Moden werden im lokalen Koerperframe ausgewertet
  und die Verschiebung ins Weltframe rotiert (`mode_vector_world`). BEM und
  Rayleigh projizieren damit die tatsaechlich platzierte Loeffel-Oberflaeche;
  die Kraftprojektion dreht die globale z-Kraft korrekt mit.
- **Kompakte Modendaten:** `modal_*.npz` (Knoten einmal, Moden als Arrays) plus
  kleine JSON-Zusammenfassung statt 19/44 MB JSON. Alte JSON-Laeufe bleiben
  lesbar; die App startet dadurch in unter einer Sekunde statt ~52 s.
- **App-Status:** Die Pipeline laeuft in einem Subprozess (`jobs.py`), die
  Streamlit-App pollt das Log per `st.fragment(run_every="2s")` und zeigt
  „RECHNUNG LÄUFT" inkl. AP-Schritt, Laufzeit und Abbruch. Kein synchrones
  Einfrieren mehr; Doppelstarts sind gesperrt.
- **Modalgewichte:** UI-Vorschau nutzt den naechsten FEM-Knoten (KDTree) statt
  teurer Delaunay-Interpolatoren pro Mode; die Akustik bleibt exakt.
- **Konfiguration:** `contact_radius_m = 0` (Mitte) ist erlaubt;
  `contact_surface="Automatisch"` wechselt ab 92 % des Radius auf die Randseite;
  zusaetzliche Validierung fuer BEM-, Kontakt- und Support-Parameter.
- **CLI:** `run --geom <json>` uebernimmt die von der Szene aufgeloeste
  Geometrie; `build_geometry` nutzt denselben Kontaktfinder wie die App.
- **Audio:** Gain auf 0,9 gesenkt (keine geclippten Samples); Clip-Warnung im
  Log.
- **3D-Ansicht:** Teller und Löffel werden deckend mit weicher Schattierung
  gerendert. Dadurch verschwinden die dunklen Flecken (durchscheinende
  Unterseite) und der von oben sichtbare Fussring; die z=0-Ebene ist dezent
  statt mit Gitternetzlinien, die Kamera startet in einer schrägen 3/4-Ansicht.
  Die gedrehte Kamera bleibt beim Umstellen von Parametern erhalten
  (`uirevision`, stabiler Chart-Key). Neu: Toggle **„Nur Drahtgitter"** zeigt
  ausschliesslich die Dreieckskanten des Netzes ohne gefuellte Flaechen.
- **Doku/Tests:** README, AP-05/06, AP-09/10 und Frontend-Doku auf 24 Moden,
  NPZ-Artefakte und aktuelle Ergebnisse aktualisiert; neue Tests fuer
  Kontaktkanten, Placement, NPZ-Roundtrip, Nullradius und App-Status.

## 0.5.0 — Elastische Fussringlagerung

- Teller ist nicht mehr starr am Aussenrand eingespannt, sondern liegt auf
  einem **elastischen Fussring** (Federn an r = 0,065…0,075 m, 2,0e7 N/m).
- Grundfrequenz damit **323 Hz** (zwischen gelagerter ~317 Hz und der früher
  eingespannten Platte bei 488 Hz); Randanschläge regen jetzt echte Moden an.
- `SceneParams.max_radius_fraction` auf 1,0: kein künstlicher Rand-Stop mehr.
- Gain auf 2,7 angepasst (0 geclippte Samples, −8 dBFS); Doku/Tests aktualisiert.

## 0.4.0 — Anschlagort hörbar machen

1. App zeigt jetzt die **modale Anregung `w_m`** als Balken pro Körper.
2. Anschagradius wird auf 97 % des Tellerradius begrenzt (Warnung bei
   Einspannzone); `contact_surface` erlaubt zusätzlich Kontakt an der Randseite.
3. **Ortsabhängiger Kraftpuls:** τ(r) = τ₀(1 − 0,6(r/R)²), mindestens 0,35 τ₀;
   numerisch auf exakt J = 1 mN·s normiert.
4. **24 Moden** pro Körper (statt 8), BEM auf 72 Stützstellen; höhere Moden
   tragen zur Klangfarbe bei.
5. **Modenabhängige Dämpfung:** ζ(f) = ζ₀(1 + 0,5 f/f₁).
6. Gain auf 0,95 angepasst (0 geclippte Samples); Doku und Tests aktualisiert.

## 0.3.0 — Interaktive Szenen-App

- Neu: `scene.py` mit lokalen Koerpern, Transformationskette und automatischer
  Kontaktauflösung auf der echten Teller-Oberfläche (auch bei erhöhtem Rand).
- Neu: `app.py` (Streamlit) mit 3D-Vorschau, Parameter-Sidebar und
  **Rechen-Button**. Die Rechnung nutzt exakt den vom Szenen-Kontaktfinder
  bestimmten Kontaktpunkt und das daraus abgeleitete Placement
  (`pipeline.run(geom=scene.physics_geom(cfg))`). Plotly-Kamera bleibt Standard.
- Teller wird auf `z=0` gestellt (Fussring/Mitte/Oberseite wählbar); die
  akustische Rechnung bleibt im Teller-lokalen Physik-Frame.
- Netzlesen in `scene.py` **und** `mesh_input.py` ueber meshio statt Gmsh:
  vermeidet `signal.signal()` in Streamlit-Worker-Threads
  (`ValueError: signal only works in main thread`).

## 0.2.0 — scikit-fem statt CalculiX

- AP-05/06 nutzt jetzt **scikit-fem 12** (P2-Tetraeder) und
  `scipy.sparse.linalg.eigsh`; `calculix.py` und der ccx-Zwang fuer Moden
  entfallen.
- Frequenzen weichen von den CalculiX-Referenzen um < 1 % ab
  (`tests/test_modal_scikitfem.py`).
- `ccx`/`pygccx` bleiben nur noch fuer den optionalen AP-08-Kontaktpfad.

## 0.1.0 — Review-Fixes

- **Geometrie:** Placement des Loeffels wird jetzt in BEM/Rayleigh angewendet
  (0,5 mm Spalt, `geometry.placement`).
- **Netze:** Orientierung der akustischen Dreiecke aus Tetraeder-Flaechen statt
  Zentroid-/Radial-Heuristik; korrekte Zahl der Volumenelemente (C3D10: 10 Knoten/Element).
- **Akustik:** BEM-Bandbegrenzung und weiches Ausblenden ab 6,8 kHz, keine
  Konstant-Extrapolation unter 167 Hz; sparse LU statt dichte LU.
- **Moden:** 3D-Interpolation im Rayleigh-Pfad, per-Koerper-Kontaktpunkte,
  Modul-Caches werden pro Lauf geleert.
- **Konfiguration:** Schema-Validierung, Pfad-Sanitization, `geometry.messer`,
  `pygccx` auf einen Commit gepinnt.
- **AP-08:** `KeyError` und falsche `*INITIAL CONDITIONS`-Syntax behoben; klare
  Fehlermeldung bei fehlendem `CPRESS`.
- **Tests:** schnelle Unit-Tests fuer Orientierung, Placement, Flächengewichtung,
  Bandlimit, AP-08-Deck und Konfiguration; End-to-End als `slow` markiert.
- **Doku:** Zahlen und Annahmen an die aktuellen Ergebnisse angepasst.
