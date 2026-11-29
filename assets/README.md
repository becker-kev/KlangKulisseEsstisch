# CAD-Eingangsdateien und Visualisierung

## Dateien

| Datei | Inhalt | Bemerkung |
|---|---|---|
| `iges/teller.igs` | Teller als CAD-Flächen | Ø 260 mm, 2 mm Platte + Fussring |
| `iges/loeffel.igs` | Löffel als CAD-Flächen | Laffe (Ellipsoid 50×30×8 mm) + Stiel 100×12×5 mm |
| `cad/teller.step` | gleicher Teller als **Volumen** | fuer Gmsh/CalculiX empfohlen |
| `cad/loeffel.step` | gleicher Löffel als **Volumen** | |
| `visualization/teller.html` | interaktive 3D-Ansicht (Plotly) | im Browser drehen/zoomen |
| `visualization/loeffel.html` | interaktive 3D-Ansicht | |
| `visualization/szenario.html` | beide Körper in Anschlagpose | Spalt 0,5 mm |
| `visualization/*.png` | statische Ansichten | |

Erzeugt mit:

```bash
uv run python scripts/create_iges.py          # CAD + STEP
uv run python scripts/visualize_iges.py       # HTML + PNG
```

## Wichtig: IGES vs. STEP in Gmsh

Gmsh schreibt beim `.igs`-Export die **B-Rep-Flächen**, nicht das Volumen. Beim
Wiedereinlesen mit `gmsh.model.occ.importShapes()` ergeben sich daher 7 bzw. 8
Flächen, aber **0 Volumen** — auch nach `healShapes()`. Selbst ein mit OCP
geschriebener solider IGES wird vom Gmsh-IGES-Reader nicht als Volumen erkannt.

Die `.step`-Dateien werden dagegen korrekt als **ein Volumen je Körper** eingelesen
(Teller 1,32575e-4 m³, Löffel 5,843e-6 m³).

**Konsequenz fuer den Workflow:** Solange die Volumenvernetzung und CalculiX-Moden
gebraucht werden, die STEP-Dateien verwenden. Die IGES-Dateien bleiben erhalten,
 weil sie die geforderten Eingangsformate sind und fuer reine Oberflaechen-/BEM-Arbeit
 genuegen.

## Getrenntheit

Beide Dateien sind **volstaendig getrennte Koerper** mit je eigenem Ursprung:

- Teller: Ursprung in der Plattenmitte, Oberseite z = +1 mm.
- Löffel: Ursprung in der Laffenmitte, Stiel zeigt in +x.

Die Relativanordnung erfolgt nicht in den CAD-Dateien, sondern über
`config/config.yaml` → `geometry.placement`: Starrkörpertransformation des
Löffels relativ zum Teller (`loeffel_translation_m: [0.074, 0, 0.008]`,
`loeffel_rotation_deg: [0, 0, 0]`). Damit ergibt sich eine Laffenspitze bei
x = 0,100 m und ein Spalt von 0,5 mm zur Telleroberseite. Dieselbe
Transformation wird in BEM, Rayleigh und Visualisierung verwendet; es gibt
keine separate `placement.json`-Datei.

Der eigentliche Rechnungs-Input sind die beiden Gmsh-Meshs in `assets/mesh/`
(`teller.msh`, `loeffel.msh`), erzeugt mit `scripts/create_mesh.py`.
