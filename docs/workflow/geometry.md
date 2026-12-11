# Geometrie / Geometrie — Geometrie (detailiert)

## 1. Ziel

Ein geschlossener Teller- und Messerkörper im gemeinsamen Weltkoordinatensystem. Beide Einstiege (vorhandenes IGES oder parametrische Konstruktion)enden beim selben Interface I-01.

## 2. Was genau berechnet wird

`geometry.synthetic_geometry(cfg)` (Geometrie, Default):

```
x_kontakt = r_kontakt · cos(alpha)
y_kontakt = r_kontakt · sin(alpha)
V_teller  = π · r² · h
m_teller  = ρ · V
```

Aktuell:

```
r = 0,130 m,  h = 0,002 m,  r_kontakt = 0,0 m (Mitte), alpha = 0°
V = π · 0,130² · 0,002 = 1,0619e-4 m³
m = 2400 kg/m³ · V = 0,2549 kg
```

Der Messer-Fluchtvektor enthaelt nur die Parameter (Klinge/Griff/Spalt); die tatsaechliche Geometrie wird erst in Vernetzung/Modalanalyse erzeugt.

`geometry.import_iges(path, cfg)` (Geometrie, vorbereitet):

```
gmsh.model.occ.importShapes(path)
gmsh.model.occ.synchronize()
volumes = gmsh.model.getEntities(3)
V = gmsh.model.occ.getMass(3, tag)   # "Mass" ist hier das Volumen
```

Geprueft werden: Anzahl Volumen, begrenzende Maße, Position der Kontaktflaeche.

## 3. Woher die Formeln kommen

- Kreisflaeche `πr²` und Zylindervolumen: elementare Geometrie.
- Masse `ρV`: Dichte mal Volumen (SI). Die Anleitung fordert explizit die Waagenkontrolle.
- IGES-Import ueber OpenCASCADE: Gmsh-API (`gmsh.model.occ.importShapes`), siehe Gmsh-Dokumentation [2].

## 4. Zahlenbeispiel / Interface

```
geom = {
  "kind": "synthetic_disk",
  "radius_m": 0.13,
  "thickness_m": 0.002,
  "contact_point_m": [0.1, 0.0, 0.0],
  "volume_m3": 1.0619e-4,
  "knife": { ... }
}
```

Pump: `[Geometrie] Geometrie: synthetic_disk, Masse 0.244 kg`

## 5. Einschränkungen

- Teller ist ein **idealer Zylinder** — kein Fussring, keine Flanke, kein Dickenverlauf.
- Messer ist ein **einfacher Quader** (spater zwei verschmolzene Quader) — kein Loft aus gemessenen Querschnitten, keine gerundete Kontaktzone.
- Kein IGES-Import im Default-Pfad; echte IGES-Dateien koennen defekte Flächen haben (Naehen, Toleranz).
- Keine Rueckmeldung aus einer CAD-Zeichnung; Massenpruefung ist Annahme gegen Annahme.

## 6. Optimierungspotenzial

1. Echtes IGES einlesen (Geometrie) und Maße gegen Zeichnung pruefen.
2. Parametrisches FreeCAD-Modell (`*.FCStd`) mit Radius, Wandstaerke, Randhoehe als Variablen.
3. Reparaturtoleranz beim IGES-Import klein halten (sonst werden duenne Bereiche verschluckt).
4. Tellerprofil als Rotationskoerper aus Radius/Dickenverlauf statt Zylinder.
5. Messer als Loft mehrerer gemessener Querschnitte mit Klingenruecken.

## 7. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| 2 mm gleichmaessig | 1,5–3 mm, Fussring dicker, Rand staerker |
| scharfe Kante | gerundete Klinge, Kontaktzone einige mm² |
| Teller liegt flach | Teller auf Ring/Unterlage mit Reibung |
| Koerper getrennt modelliert | Messer wird von Hand gehalten (Daempfung) |

## 8. Wie sieht das genau aus?

Im Gmsh-Modell (Vernetzung/Modalanalyse) wird der Teller als

```python
gmsh.model.occ.addCylinder(0, 0, -h/2, 0, 0, h, radius)
```

angelegt. Das heisst: Zentrum bei (0,0,0), Oberseite bei z = +0,001 m, Unterseite bei z = −0,001 m. Der Anschlagpunkt (0,1; 0; 0) liegt auf der Oberseite bei r = 0,1 m.
