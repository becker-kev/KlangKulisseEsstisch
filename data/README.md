# Eingabedaten

Dieser Ordner enthält ausschliesslich die Geometrie-Eingaben der Rechnung.

| Datei | Inhalt |
|---|---|
| `meshes/teller.msh` | idealisierter Teller (⌀ 260 mm), Volumen- und Oberflächennetz |
| `meshes/teller_real.msh` | realistischer Teller (⌀ 210 mm, Mulde, Lippenrand, Fussring) |
| `meshes/loeffel.msh` | Laffe (hohl) + verjüngter Stiel |

Die Netze werden mit `uv run python scripts/create_mesh.py` erzeugt (bzw. mit
`--real-teller` für `teller_real.msh`) und sind die einzigen Geometrie-Inputs.
Es gibt keine Zwischenkonvertierung über IGES oder STEP.

Physical Groups in beiden Dateien: `SOLID_*`, `FIX_*`, `ACOUSTIC_*`.

Generierte Visualisierungen liegen unter `outputs/visualization/` und werden
nicht versioniert. Sie können mit `uv run python scripts/visualize_mesh.py`
jederzeit neu erzeugt werden.
