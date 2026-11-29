# Code-Review-Bericht — iges-zu-klang

Datum: 2026-11-29 · Scope: gesamtes Projekt (`src`, `app.py`, `tests`, `scripts`, `config`, `docs`)

## 1. Code Quality

| Befund | Schwere | Status |
|---|---|---|
| `contact_dynamic.py`: ungenutztes `re`/`_NUMBER` und ungenutzter `cfg`-Parameter in `_build_mesh` | niedrig | behoben |
| `pipeline.py`: `math`/`np`-Importe teils ungenutzt, Log zählte nur Teller-Volumenelemente | niedrig | behoben |
| `bem.py`: `lambda`-Zuweisung (E731) | niedrig | behoben (`def solve`) |
| `modal.py`: drei parallele Cache-Dicts ohne zentrale Leerung; `clear_caches` leerte nur zwei | mittel | behoben (KDTree + Loader-Caches, `lru_cache` mit `mtime_ns`) |
| Namensinkonsistenz: Code/Config-Schlüssel `messer`, UI/Doku „Löffel" (`loeffel_*` in Placement) | niedrig | dokumentiert, keine brechende Umbenennung (siehe README) |
| Ruff `E/F/I` nicht im CI, aber in `pyproject.toml` konfiguriert | niedrig | einmalig ausgeführt: 0 Fehler |

Struktur: `app.py` ist jetzt nur noch Einstiegspunkt; UI-Logik in `frontend.py`,
Hintergrundlauf in `jobs.py`, Orchestrierung in `pipeline.py`, Domänenlogik in
`scene.py`/`modal.py`/`radiation.py`/`bem.py`. Das ist eine klare Trennung ohne
neue zyklische Importe.

## 2. Functionality / Korrektheit

| Befund | Schwere | Status |
|---|---|---|
| `_closest_on_triangles`: falsche baryzentrische Kanten-/Ecken-Verzweigungen → falscher Kontaktpunkt (Brute-Force-Vergleich: Abweichung bis 1,414) | **hoch** | behoben: Projektion auf 3 Kanten + Dreiecksebene, Inside-Region geprüft; Regressionstests (200 Zufallspunkte + 5 Randfälle) |
| Löffel-Moden wurden im lokalen Frame an bereits platzierte WeltFrame-Oberflächen interpoliert → falsche BEM-Randdaten und falscher Schalldruck | **hoch** | behoben: `mode_vector_world()` rechnet Welt→lokal und rotiert Verschiebung lokal→Welt; BEM und Rayleigh nutzen es; `force_weight` dreht die globale z-Kraft mit der Placement-Rotation |
| `build_geometry` (CLI) berechnete den Löffel-Kontakt aus einem idealisierten Weltpunkt abweichend vom App-Kontaktfinder → CLI/App-Rechnungen vergleichbar nicht | **hoch** | behoben: beide nutzen `Scene.resolve()` / `physics_geom()`; `run --geom` übernimmt die Szene-Geometrie |
| `contact_surface="Automatisch"` konnte nie `"Rand"` wählen (Vergleich `r > 1.0·R`) | mittel | behoben: Umschaltung ab 92 % des Radius |
| `config.validate_config` lehnte `contact_radius_m = 0` (Teller Mitte) ab, obwohl die App das Default anzeigt | mittel | behoben: `_non_negative`, Plus-Validierung für Support/BEM/Kontakt/Placement |
| Fehlende acoustische Gruppe in `.msh` führte zu `KeyError` statt verständlichem Fehler | mittel | behoben: explizite Prüfung mit Liste vorhandener Gruppen |
| `radiation.pressure_at_microphone`: Moden ohne Akustikfläche erzeugten Koeffizienten, aber keine BEM-Körper → Dimensionskonflikt / still falsche Zuordnung | mittel | behoben: nur Körper mit Fläche, Guard `n_modes == coeffs.shape[0]` in `bem_radiation` |
| `fem_modal`: P2-Kantenmitten des Fußrings waren nicht gefedert; `n_modes >= n_free` gab einen undurchsichtigen ARPACK-Fehler | mittel | behoben: Ecken + Kantenmitten federnd, klare Vorabprüfung |
| `contact_dynamic`: Flächengewicht nach lokalen Array-Indizes statt Gmsh-Knoten-IDs → falsche Kraftsumme | mittel | behoben |
| `gmsh_compat`: fehlende lokale `libGLU` führte zu stillem Weiterlaufen und späterem Importfehler | niedrig | behoben: verständliche `OSError`-Kette |
| Audio: Gain 2,7 clipping (17 Samples) | niedrig | behoben: Gain 0,9, Warnung im Log, `clipped_samples` in Metadaten |
| `scripts/visualize_mesh.py`: Kontaktpunkt hart codiert (0,100 m), obwohl Config jetzt 0,0 m | niedrig | behoben: liest `geometry.plate` |

## 3. Security

- `config.output_path` beschränkt Dateinamen auf `Path(...).name` (kein Path-Traversal aus YAML).
- `load_yaml` nutzt `yaml.safe_load`; externe Solver werden über Argumentlisten ohne `shell=True` gestartet.
- Der App-Subprozess nutzt `sys.executable -m iges_zu_klang.cli run --geom …` (keine Shell-Interpolation).
- Keine Authentifizierung nötig (lokales Einzelbenutzer-Tool). Keine offenen Punkte.

## 4. Performance

| Befund | Messwert vorher | nachher |
|---|---|---|
| App-Start mit echten Artefakten | ~52 s (48 `LinearNDInterpolator`, 44/19 MB JSON) | **0,55 s** |
| Modalweights-Vorschau | ~1,66 s für 3 Interpolatoren | ~0,024 s KDTree-Nächster-Nachbar |
| Moden-Artefakte | 44 MB + 19 MB JSON | 5,0 MB + 2,1 MB NPZ + 5,7 kB JSON je |
| Rechenstatus | synchron blockierend, Meldung verschwand beim Blockieren | Subprozess + `st.fragment(run_every="2s")`, sichtbar während der gesamten Laufzeit |

Die eigentliche Physik (24 Moden + 72 BEM-Frequenzen, 4398 Elemente) bleibt bewusst
in Python/SciPy/Bempp; ein kompletter Lauf dauert weiterhin ~6–7 min. Das ist jetzt
transparent im UI und in der Doku.

## 5. Documentation

- `README.md`: Ergebnisse, Gain, Moden-Artefakte und App-Verhalten aktualisiert.
- `docs/ablauf/AP-05-06_Moden.md`: `n_modes=24`, Frequenzen, NPZ-Format, JSON-Fallback.
- `docs/ablauf/AP-09-10_Luftschall.md`: 48 Moden × 7201 Bins = 345.648 Koeffizienten,
  72 LU + 3.456 Solves, aktuelle Druckwerte.
- `docs/Frontend_Optionen.md`: Subprozess statt „synchron, Hintergrund später".
- `CHANGELOG.md`: neuer Eintrag 0.6.0.
- Verbleibend (bewusst dokumentiert): AP-08 experimentell, AP-12 Messkampagne fehlt,
  absolute Pegel sind modellhaft (siehe `config/assumptions.md`).

## 6. Testing

- Vorher: 20 passed, 2 deselected.
- Nachher: **29 passed, 2 deselected** (1,7 s). Neu: Kanten-/Ecken-Projektion
  (Brute-Force), Placement-Transformation, NPZ-Roundtrip, Nullradius-Konfiguration,
  CLI-`--geom`, automatische Randauswahl, App-Ladegewicht, App-„Läuft"-Status,
  App-Ergebnisse nach Abschluss.
- `ruff check src tests app.py scripts`: 0 Fehler.
- E2E-Lauf (`iges-zu-klang run`) bis AP-11 erfolgreich: 451,79 mPa Peak,
  46,06 mPa RMS, Gain 0,9, 0 geclippte Samples.
- App-Smoke-Test mit echten Artefakten: 0,67 s Start, 2 Modentabellen, keine
  Exception; Modengewichte werden angezeigt.

## 7. Code Style / Reviewer Notes

- Einheitliche German-with-ASCII-Kommentare im Bestand beibehalten; neue Strings
  mit Umlauten nur in UI/Doku.
- Keine neuen externen Abhängigkeiten; `jobs.py` nutzt stdlib.
- Die Bezeichnung `messer` bleibt als stabiler Config-/Dateischlüssel erhalten
  (`modal_messer.json`, `geometry.messer`), die Oberfläche sagt „Löffel". Eine
  Umbenennung würde alte Artefakte und Configs brechen; stattdessen ist die
  Zuordnung jetzt in README/CHANGELOG erklärt.
- AP-08 (`calculix`) bleibt experimentell und nicht Default; dieappen-Fehlerbehandlung
  für diesen Pfad ist verbessert, aber nicht validiert (kein Referenzlauf).

## 8. Approval Criteria

- [x] Alle kritischen und hohen Befunde behoben (Kontaktgeometrie, Placement, CLI/App-Parität).
- [x] Alle mittleren Befunde behoben oder dokumentiert.
- [x] Tests, Lint, E2E-Lauf und App-Smoke-Test grün.
- [x] Doku an aktuellen Stand angepasst.
