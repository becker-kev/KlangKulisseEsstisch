# Kontaktrechnung — Dynamische Kontaktrechnung (detailiert, nicht aktiv)

## 1. Ziel

Die Kontaktkraft **aus der Kollision berechnen** (Modus B der Anleitung): beide elastischen Koerper mit gemessener Relativgeschwindigkeit starten, Kontaktzeit und Kraftspektrum aus der Rechnung gewinnen, Rueckprall beruecksichtigen.

## 2. Was im Modell passiert (Konzept)

`src/klangkulisse/contact_dynamic.py` baut ein gemeinsames Gmsh-Modell (Teller + Messer, Spalt 0,5 mm aus `geometry.messer.gap_m`), lineare Tetraeder (C3D4, 0,04 m), und schreibt ein CalculiX-Input-Deck:

```
*INITIAL CONDITIONS, TYPE=VELOCITY
MESSERK, 3, -v             # Knotenmenge, DOF, Wert (3 Felder!)
*CONTACT PAIR, INTERACTION=SINT, TYPE=NODE TO SURFACE
SLAV, MAST
*SURFACE INTERACTION, NAME=SINT
*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR
1.0e7                      # Penaltysteifigkeit
*STEP,INC=200000,NLGEOM
*DYNAMIC, EXPLICIT, DIRECT
1e-7, 0.0005               # Inkrement, Kontaktdauer
*CONTACT FILE, FREQUENCY=20
CSTR                       # Kontaktverschiebung/-druck
```

Der Solver berechnet die Bewegung mit expliziter Zeitintegration. Aus dem Kontaktdruck wird die Gesamtkraft als Integral ueber die Slave-Knotenflaechen gebildet:

```
F(t) = sum_i  CPRESS_i(t) · A_i
```

A_i sind die Tributaerflaechen der Slave-Knoten (ein Drittel jeder Dreiecksflaeche an der Messerspitze). Danach wird `F(t)` auf das 48-kHz-FFT-Raster interpoliert und ersetzt den Halbsinuspuls (Interface I-05, identisches Schema).

## 3. Woher die Methodik kommt

- CalculiX `*DYNAMIC, EXPLICIT`, `*CONTACT PAIR`, `*SURFACE BEHAVIOR`, `*CONTACT FILE`: CalculiX Handbuch [3].
- Penalty-Kontakt: Kraft proportional zur Eindringtiefe, Steifigkeit 1e7 N/m (Annahme).
- Explizite Stabilitaetsbedingung: ccx bestimmt ein kritisches Inkrement aus der Wellengeschwindigkeit `c = sqrt(E/rho)` und der Elementgroesse; hier ~9,8e-8 s.

## 4. Aktueller Status (wichtig)

Der Codepfad ist jetzt lauffaehig: `geometry.messer` enthaelt alle Abmessungen,
`pipeline.build_geometry()` uebergibt die Messer-Geometrie, und der
`*INITIAL CONDITIONS`-Satz hat die korrekte CalculiX-Syntax. Falls die `.frd`
kein `CPRESS` enthaelt, bricht `build_dynamic_contact()` mit einer klaren
Fehlermeldung ab statt still 0 N zu liefern. Kontaktrechnung bleibt daher
**experimentell und nicht Default** — `contact.mode: analytic_pulse` ist aktiv.

Bereits behoben waehrend der Entwicklung:
- Die Kontaktdauer wurde initially mit der Audio-Dauer (0,30 s statt 0,5 ms) gefuettert → 10.000+ Inkremente, 1,7 GB `.frd`.
- `*STEP` ohne `INC=` → Default 100 Inkremente → „max. # of increments reached".
- `CFN` ist nur bei Face-to-Face-Kontakt verfuegbar → Ausgabe auf `CSTR` umgestellt.
- Flachenlabels muessen `S1`..`S4` heissen, nicht `1`..`4`.
- `KeyError: 'knife'` durch `geometry.messer` + `build_geometry()` behoben.
- `*INITIAL CONDITIONS, TYPE=VELOCITY` hatte vier statt drei Felder.
- Nicht mehr verwendet: unbenutzte `slave`-Flaechenberechnung.

## 5. Einschränkungen

- Nicht validiert; Ergebnis unbrauchbar (0 N).
- Penaltysteifigkeit 1e7 ist eine Annahme; zu steif → unstable, zu weich → zu lange Kontaktdauer.
- Grobes Netz (0,04 m) → Kontaktfleck nur wenige Elemente.
- Kein Reibungsmodell, kein Rueckprall-Postprocessing.
- Sehr lange Laufzeit (~50 s bis 5 min je nach Ausgaben).
- Kein Vergleich mit Messung.

## 6. Optimierungspotenzial / naechste Schritte

1. Kontaktflaechen-Zuordnung pruefen: Master-Flächenlagen (C3D4-Face-Nummerierung) und Slave-Knotenpositionen gegen die Geometrie plotten.
2. Anfangsgeschwindigkeit ueber `*NODE FILE, V` verifizieren — bewegt sich das Messer wirklich?
3. Spalt auf 0 setzen undADJUST-Parameter verwenden (Knoten auf die Masterflaeche verschieben).
4. Face-to-Face-Penalty-Kontakt (`TYPE=SURFACE TO SURFACE`) testen; dann steht `CFN` (Gesamtkraft) direkt zur Verfuegung.
5. Alternativ: Hertz'scher Kontakt als analytische Querkontrolle (nicht FEM).
6. Wenn valideriert: `contact.mode: calculix` als Default fuer Modus B setzen.

## 7. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| Penalty-Kontakt, glatte Flächen | raue Oberflaechen, Reibung, Mikrogleiten |
| v = 0,05 m/s angenommen | echte Anschlaggeschwindigkeit gemessen |
| keine Hand-Daempfung | Messer wird gehalten, Haende daempfen stark |
| kein Rueckprall | mehrfache kurze Kontakte hoerbar |

## 8. Wie sieht das genau aus?

Artefakte bei aktivem Modus: `ccx_contact/anschlag.inp`, `anschlag.frd`, `anschlag.dat`, `ccx.log`, `dynamic_force.npz`, `force_dynamic.csv`, `contact_report.json`.

Die Kontaktausgabe enthaelt sechs Komponenten:

```python
component_names = ('COPEN', 'CSLIP1', 'CSLIP2', 'CPRESS', 'CSHEAR1', 'CSHEAR2')
```

Der Parser liest bewusst Index 3 (`CPRESS`), nicht Index 0 — dieser Fehler fuehrte zunaechst zu falschen 0-N-Werten, war aber nicht die Ursache des aktuellen Problems.
