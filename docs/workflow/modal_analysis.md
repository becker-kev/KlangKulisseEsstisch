# Modalanalyse / Modalanalyse — Modalanalyse beider Koerper (detailiert)

## 1. Ziel

Eigenfrequenzen und Eigenformen **beider** Koerper unter gewaehlter Lagerung. Ausgabe ist Interface I-04: Frequenz, Daempfung, effektive Masse, Modenform.

## 2. Was genau berechnet wird

**scikit-fem** loest das verallgemeinerte Eigenwertproblem

```
K · phi = omega² · M · phi
```

mit den Finite-Elemente-Matrizen K (Steifigkeit) und M (Masse) aus demselben
Gmsh-Volumennetz. Verwendet werden P2-Tetraeder (`ElementTetP2`, 10 Knoten,
entspricht C3D10) und `scipy.sparse.linalg.eigsh` mit Shift-Invert bei 0. Die
Eigenvektoren werden auf

```
phiᵀ · M · phi = 1 kg     (massennormiert)
```

normiert. Aus dem Eigenwert lambda folgt

```
f = sqrt(lambda) / (2 pi)
```

Es werden die `n_modes = 24` kleinsten positiven Eigenwerte pro Koerper
berechnet. Der Modenlauf dauert je nach Netz wenige Sekunden bis rund eine
Minute und benoetigt keinen externen Solver.

### Lagerung

| Koerper | Randbedingung | Physikalische Bedeutung |
|---|---|---|
| Teller | Federn an den `FIX_TELLER`-Knoten des Fussrings (r = 0,065…0,075 m) | elastische Auflage, Kippen moeglich |
| Messer | Physical Group `FIX_LOEFFEL`: alle DOFs der Randknoten | Loeffel am Stielende gehalten |

### Material

```
Teller: E = 7,0e10 Pa, nu = 0,22, rho = 2400 kg/m³ (Porzellan)
Messer: E = 2,0e11 Pa, nu = 0,30, rho = 7850 kg/m³
```

Einheiten sind konsistent SI (Meter, Pascal, kg/m³).

### Modenform an beliebigen Punkten

Aus `modal_teller.npz` / `modal_messer.npz` werden alle Knotenverschiebungen
`u = (ux, uy, uz)` gelesen (die gleichnamigen JSON-Dateien enthalten nur noch
eine kompakte Zusammenfassung ohne Knotenarrays). Fuer die Akustik werden sie
mit einem `LinearNDInterpolator` auf die Flaechenelement-Schwerpunkte
interpoliert und dort auf die Normale projiziert:

```
v_n(x) = u(x) · n(x)
```

Fuer die Kraftprojektion wird nur die z-Komponente am Anschlagpunkt benoetigt:

```
w_m = phi_z,m(x_kontakt) · force_sign
force_sign = +1 (Teller), -1 (Messer)   # entgegengesetzte Kontaktkraefte
```

## 3. Woher die Formeln kommen

- Eigenwertproblem und Massennormierung: Standard der Strukturdynamik; Implementierung in `skfem.models.elasticity` und `scipy.sparse.linalg.eigsh`.
- Das Gmsh-Netz wird via `meshio` / `skfem.io.meshio.from_meshio` direkt gelesen.
- Crossover-Plausibilisierung: fuer eine **gelagerte** Kreisplatte gilt
  `f_1 ≈ (10,216 / (2 pi r²)) · sqrt(D/(rho h))` mit
  `D = E h³ / (12(1 − nu²))`.
  Einsetzen: `D ≈ 49,8 N·m`, `sqrt(D/(rho h)) ≈ 3,29 m²/s`, `f_1 ≈ 317 Hz`.
  Gerechnet: **323 Hz** → sehr nah an der einfachen Plattentheorie; die
  elastische Fussringlagerung liegt erwartungsgemaess zwischen gelagerter
  (~317 Hz) und starr eingespannter (~488 Hz) Platte.

## 4. Ergebnisse

| Koerper | Frequenzen (Hz), erste 8 von 24 |
|---|---|
| Teller | 323,79; 407,52; 407,66; 491,09; 494,83; 500,08; 533,68; 540,85 (… 2163 Hz) |
| Messer | 81,25; 193,91; 778,83; 879,80; 1783,92; 2374,59; 4597,56; 5319,29 (… 29301 Hz) |

Der Löffel (weiterhin am Stiel eingespannt) weicht von den früheren
CalculiX-Werten um < 1 % ab; beim Teller wird nur die Plausibilität
(Grundfrequenz zwischen 300 und 500 Hz) geprüft — siehe
`tests/test_modal_scikitfem.py`.

## 5. Einschränkungen

- **Daempfung ist keine Rechnung:** ζ(f) = 0,004 · (1 + 0,5 · f/f₁) — höhere Moden kürzer (Annahme).
- Teller elastisch auf dem Fussring gelagert (Federsteifigkeit 2,0e7 N/m) — realistischer als die frühere starre Einspannung, aber die Steifigkeit ist eine Annahme.
- Der Loeffel ist eine hohle Laffe mit verjuengtem Stiel und fixem Griff — keine Hand, keine echte Kontaktmechanik.
- C3D10-Elemente aus den ./msh-Dateien (0,010 m Teller / 0,004 m Loeffel): keine Konvergenzstudie.
- Keine Luftlast (fluid-structure coupling); die Moden sind **im Vakuum** berechnet.
- Moden sind massennormiert (φᵀMφ = 1 kg, numerisch aus dem Volumennetz geprueft) — physikalische Skalierung kommt aus der Kraftprojektion.

## 6. Optimierungspotenzial

1. Messung der Einspannverhaeltnisse; elastische Lager statt starrer DOF-Fixierung.
2. Zwei Netzstufen und Frequenzvergleich (< 2 % Zielwert aus der Anleitung).
3. Modale Daempfung aus Einzelanschlaegen unter derselben Lagerung bestimmen (Validierung).
4. Echtes Messer aus IGES/FreeCAD (Loft aus Querschnitten, Klingenruecken, gerundete Kontaktzone).
5. Luftlast als zusaetzliche Massenmatrix im BEM (zweigeteilte Kopplung).

## 7. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| elastische Fussringlagerung | Teller liegt lose auf Ring, Reibung, Kippbewegung (Steifigkeit nicht gemessen) |
| ζ = 0,004 konstant | daempfungsabhaengig von Mode, Temperatur, Material |
| steel/porzellan ideal | Glasur, Mikrorisse, inhomogene Dichte |
| 24 Moden bis ~5,4 kHz (Teller) / ~29,3 kHz (Messer) | unendlich viele Moden; hoehere Moden sind im Klang wichtig |

## 8. Wie sieht das genau aus?

`fem_modal_report.json` enthaelt die Frequenzlisten. `modal_teller.npz` und
`modal_messer.npz` speichern die Knotenkoordinaten (`points`) nur einmal und
alle Moden als Arrays (`disp`, `frequency_hz`, `damping_ratio`,
`modal_mass_kg`, `ids`). Das ist rund zehnmal kleiner als das fruehere JSON
und laedt in Bruchteilen einer Sekunde. Die gleichnamigen `.json`-Dateien
enthalten weiterhin pro Mode die Metadaten (ohne `fem_points`/`fem_disp`):

```json
{
  "id": "skfem-teller-1",
  "kind": "fem3d",
  "body": "teller",
  "force_sign": 1.0,
  "frequency_hz": 323.79,
  "damping_ratio": 0.004,
  "modal_mass_kg": 1.0
}
```

Aeltere Laeufe mit reinem JSON-Format werden weiterhin gelesen
(`load_modal_modes` bevorzugt NPZ, faellt sonst auf JSON zurueck).

Pump:

```
[Modalanalyse] teller: 323 Hz, 408 Hz, 408 Hz, ...
[Modalanalyse] messer: 81 Hz, 194 Hz, 779 Hz, ...
```
