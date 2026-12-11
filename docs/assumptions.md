# Annahmenregister (Konfiguration)

Alle hier gelisteten Groessen sind **Annahmen**, keine Messwerte. Sie sind bewusst
variierbar und im MVP ueber `config/config.yaml` bzw. `config/materials.yaml`
steuerbar.

| Groesse | Annahme | Begruendung / Einfluss |
|---|---|---|
| Material Teller | Porzellan, ρ=2400 kg/m³, E=70 GPa, ν=0,22 | Typischer Wert; verschiebt alle Eigenfrequenzen |
| Material Messer | Stahl, ρ=7850 kg/m³, E=200 GPa, ν=0,30 | Wird fuer die Moden des Loeffels verwendet |
| Wandstaerke | 2,0 mm gleichmaessig | Reale Teller haben Dickenverlauf; Fussring ist im Mesh enthalten |
| Lagerung | Elastische Lagerung auf dem Fussring (Federn an r = 0,065…0,075 m) | Grundfrequenz 323 Hz liegt zwischen gelagerter (~317 Hz) und eingespannter (~488 Hz) Platte |
| Lagersteifigkeit | 2,0e7 N/m vertikal, 10 % davon horizontal | Grobe Annahme; weich genug für Kippen, hart genug gegen Starrkörperbewegung |
| Modale Daempfung | ζ(f) = 0,004 · (1 + 0,5 · f/f₁) | Höhere Moden klingen kürzer; nicht aus Geometrie bestimmbar |
| Modenquelle | scikit-fem 12 (P2-Tetraeder), `eigsh`, massennormiert (φᵀMφ = 1 kg) | Rein Python; Frequenzen innerhalb 1 % der früheren CalculiX-Werte |
| Kontaktkraft | Halbsinus, J = 1 mN·s, τ = 0,15 ms (Mitte) | Erster Hoervergleich; kurzer Puls verschiebt Energie nach oben |
| Pulsdauer vs. Ort | τ(r) = τ₀ · (1 − 0,6 · (r/R)²), minimum 0,35 τ₀ | Nahe der Einspannung ist der Kontakt steifer → kürzerer, hellerer Puls |
| Messer | 24 eigene scikit-fem-Moden (81 Hz … 29.301 Hz), Kraft am tiefsten Punkt der Laffe | Kontaktrechnung (dynamischer Kontakt) bleibt experimentell |
| Placement | Loeffel-Translation wird aus dem Kontaktpunkt berechnet (Default Mitte: [0; 0; 0,008] m), 0,5 mm Spalt | Einheitliche Transformation in BEM, Rayleigh und Visualisierung; Rotation aus `geometry.placement` |
| Schallfeld | bempp-cl BEM, freies Feld, keine Tisch-/Raumreflexion | Kein Tisch, kein Raum; 0,5 % komplexe Dampfung stabilisiert Innenresonanzen |
| Abstrahlflache | geschlossene Oberflaeche (Oben/Unten/Rand/Laffe), nach aussen orientiert | Orientierung aus Tetraeder-Flachen, nicht aus Zentroid-Heuristik |
| BEM-Frequenzabtastung | 72 Stuetzstellen, komplex interpoliert, Bandlimit 8 kHz + weiches Ausblenden ab 6,8 kHz | Verhindert Konstant-Extrapolation oberhalb des geloesten Bandes |
| Mikrofon | feste Position [0,35, −0,25, 0,40] m | Muss mit Realaufnahme abgeglichen werden |
| Pegelskala | fixer Gain 0,9 fuer alle Varianten | Keine Einzelnormalisierung; `pressure.npz` enthaelt den modellhaften Druck (diskretes FFT-Spektrum, nicht kalibriert) |
| Spectrumseinheit | `pressure.npz['spectrum']` ist das diskrete NumPy-`rfft` (Pa), **nicht** Pa/Hz | Ruecktransformation mit `irfft` ist konsistent; keine zusaetzliche `fs`-Multiplikation |

**Nicht aus IGES ableitbar:** Kontaktkraft, Daempfung, Lagerung, absoluter Pegel.
Diese Werte muessen spaeter durch Messung am Referenzpaar kalibriert werden (Validierung).
