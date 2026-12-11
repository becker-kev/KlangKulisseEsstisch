# Vernetzung / Vernetzung — Vernetzung (detailiert)

## 1. Ziel

Zwei Gmsh-Mesh-Dateien (`data/meshes/teller.msh`, `data/meshes/loeffel.msh`) sind
die einzigen Geometrie-Inputs. Aus ihnen werden sowohl das Volumennetz fuer
die scikit-fem-Modalanalyse als auch die geschlossenen akustischen Grenzflaechen
fuer Bempp erzeugt. Der Loeffel wird dabei in das Teller-Weltframe platziert.

## 2. Was genau berechnet wird

### Teller-Volumennetz (Vernetzung)

```
characteristic length = 0,010 m (teller) / 0,004 m (loeffel)
ElementOrder = 2        -> C3D10 (quadratische Tetraeder)
Ergebnis: 4536 Tetraeder (Teller), 1755 Tetraeder (Loeffel)
```

Die Anzahl wird aus den Gmsh-Elementen pro Typ gezaehlt — **nicht** aus der
Anzahl der Knoten-Tags (C3D10 hat 10 Knoten pro Element).

### Akustische Flächen (Vernetzung)

Aus dem Volumennetz wird die Randflaeche Extrahiert. Die Orientierung der
Dreiecke erfolgt **nicht** ueber eine Zentroid- oder Radial-Heuristik, sondern
ueber die angrenzenden Tetraeder:

```
Zu jedem Grenztrieck wird die passende Tetraederflaeche gesucht.
Der Gegenknoten des Tetraeders liegt im Inneren.
Zeigt die Dreiecksnormale zum Gegenknoten, werden Knoten 1 und 2 vertauscht.
```

Das funktioniert auch fuer konkave Geometrien (hohle Laffe) und den
Innenring des Tellerfusses, wo eine radiale Heuristik die Normalen falsch
dreht. Als Sicherheitsnetz wird das vorzeichenbehaftete Volumen geprueft;
eine nach aussen orientierte geschlossene Flaeche liefert ein positives
Volumen.

Pro Dreieck werden berechnet:

```
Schwerpunkt  c = (p1 + p2 + p3)/3
Flaeche      A = ½ · |(p2 - p1) × (p3 - p1)|
Normale      n = (p2 - p1) × (p3 - p1) / (2A)
```

Aktuelle Zahlen:

| Netz | Elemente | Bemerkung |
|---|---|---|
| Teller-Grenzflaeche | 3.112 Dreiecke | Oberseite 0,0530 m², Unterseite 0,0486 m², Rand/Fuss 0,0113 m² |
| Loeffel-Grenzflaeche | 1.286 Dreiecke | Laffe + Stiel, vor dem Export platziert |
| BEM-Gesamtgrid | 4.398 Dreiecke | beide Koerper in einem Grid |
| Rayleigh-Punkte | 400 | von 1.270 Oberseiten-Dreiecken auf `max_points` begrenzt |
| Vorzeichenvolumen Teller | 1,3248e−4 m³ | stimmt mit dem Volumennetz ueberein |
| Vorzeichenvolumen Loeffel | 7,4409e−6 m³ | stimmt mit dem Volumennetz ueberein |

Die akustischen Dreiecke sind quadratische Gmsh-Elemente (Typ 9); fuer die
Akustik werden nur die **drei Eckknoten** verwendet. Die Tetraeder-Connectivity
verwendet ebenfalls die Eckknoten (erste vier Knoten von C3D10), sodass die
Flaechenzuordnung eindeutig ist.

Beim Rayleigh-Backend werden nur Maximal `max_points` Schwerpunkte verwendet.
Die zugehoerigen Flaechen werden dabei so skaliert, dass die **Gesamtflaeche
erhalten bleibt** — sonst wuerde das Integral den nicht ausgewaehlten Teil
der Telleroberseite unterschlagen.

## 3. Woher die Methodik kommt

- Gmsh OpenCASCADE API (`getNodes`, `getElements`, Physical Groups), siehe Gmsh-Dokumentation [2].
- Dreiecksflaeche und Normale ueber Kreuzprodukt: Standardvektorrechnung.
- Geschlossene, orientierte Randflaeche ist **Voraussetzung** fuer die Helmholtz-Randintegralgleichung (Bempp Book / Potentialoperatoren [4]).
- Die Anleitung fordert explizit: „Oberseite, Unterseite und Rand gehoeren dazu ... auf Löcher, doppelte Flächen und Normalenrichtung prüfen."

## 4. Einschränkungen

- Kein Konvergenzstudium: die Netze stammen aus `scripts/create_mesh.py` (eine Stufe).
- BEM-Elemente sind DP0 (konstant pro Element): niedrigste Ordnung.
- Die gekrümmten Loeffelflaechen werden durch Eckknoten linearisiert.
- Der Spalt beträgt 0,5 mm; die beiden Koerper sind im BEM getrennt, aber nicht als Kontakt modelliert.
- Es gibt keinen Polar-Fallback mehr: die Mesh-Dateien sind zwingend erforderlich.

## 5. Optimierungspotenzial

1. Zwei Netzstufen rechnen und Frequenzaenderung < 2 % pruefen.
2. DP1-Elemente (lineare Dreiecke mit 6 Knoten) im BEM fuer bessere Geometrie.
3. Lokale Verfeinerung am Kontaktfleck und am Fussring.
4. Interpolationsgewichte zwischen FE-Knoten und akustischen Punkten sauber speichern.
5. Spaltweitenstudie: 0,5 mm vs. 50 µm vs. getrennte Pose.

## 6. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| geglaettetes Volumenmodell | Fussring, Randwulst, Dickenverlauf |
| Loeffel als Volumen (Laffe + Stiel) | gekruemmte Laffe, gerundete Spitze |
| 0,5 mm Spalt | echter Kontakt; beim Anschlag beruehren sich die Flächen |
| lineare Dreiecke | gekrümmte Oberflaeche |

## 7. Wie sieht das genau aus?

`mesh_report.json` (Auszug):

```json
{
  "backend": "mesh_files",
  "n_acoustic_points": 400,
  "bodies": {
    "teller": {
      "n_volume_elements": 4536,
      "n_boundary_triangles": 3112,
      "surface_area_m2": 0.11299479250688343,
      "signed_volume_m3": 0.0001324757564996467,
      "orientation_matched_faces": 3112
    },
    "loeffel": {
      "n_volume_elements": 1755,
      "n_boundary_triangles": 1286,
      "surface_area_m2": 0.006314107938934934,
      "signed_volume_m3": 0.000007440921816303234,
      "orientation_matched_faces": 1286
    }
  }
}
```

Pump: `[Vernetzung] Mesh: 4536 Volumenelemente, 3112 Teller-Dreiecke, 1286 Loeffel-Dreiecke`
