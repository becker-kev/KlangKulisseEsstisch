# Luftschall / Luftschall — Schwingungsantwort und Luftschall (detailiert)

## 1. Ziel

Aus den Moden und der Kraft die **Normalgeschwindigkeit** an der Oberflaeche und daraus den **Schalldruck am Mikrofon** berechnen. Zwei Backends: `rayleigh` (Naeherung) und `bempp` (Default, echte Helmholtz-Aussenraumaeloesung).

## 2. Modale Anregung (Luftschall)

Fuer jede Mode m und FFT-Frequenz omega gilt der gedämpfte Einfreiheitsgradschwinger:

```
M_m · q'' + 2 zeta_m M_m omega_m q' + M_m omega_m² q = w_m F(t)
```

mit massennormierten Moden (`M_m = 1 kg`), `w_m = phi_z,m(x_kontakt) · force_sign`. Im Frequenzbereich (Konvention `exp(+i omega t)`):

```
q_m(omega) = w_m · F~(omega) / [ M_m (omega_m² - omega² + 2 i zeta omega_m omega) ]
c_m(omega) = i omega q_m(omega)          # Geschwindigkeitsamplitude
```

Es gibt 48 Moden (24 Teller + 24 Loeffel) × 7201 Bins = 345.648 komplexe
Koeffizienten.

## 3. Rayleigh-Naeherung (`acoustics.backend: rayleigh`)

Fuer eine schallharte Ebene (Teller in einer unendlichen Baffle) gilt das erste Rayleigh-Integral:

```
p(x) = (i omega rho0 / 2 pi) · ∫_S v_n(y) · e^{-i k R}/R · dS
k = omega / c0,   R = |x - y|
```

Diskret ueber 400 Oberseitenpunkte mit Flaechengewichten A_j (Gesamtflaeche
erhalten). Ueber 6,8 kHz (taper_fraction 0,85 · 8 kHz) wird linear auf 0
ausgeblendet. Fuer FEM-Moden wird die z-Komponente der echten 3D-Interpolation
verwendet; die 2D-Projektion mit doppelten (x,y)-Paaren wird nicht benutzt.

## 4. BEM (`acoustics.backend: bempp`, Default)

### Randintegralgleichung

Die Helmholtz-Gleichung `Delta p + k²p = 0` mit Green-Funktion

```
G_k(x,y) = e^{i k |x-y|} / (4 pi |x-y|)
```

liefert die Randoperatoren (Bempp Book [4]):

| Operator | Kernel |
|---|---|
| Single Layer V | `G_k` |
| Double Layer K | `∂G_k/∂nu_y` |
| Adjoint Double Layer K' | `∂G_k/∂nu_x` |
| Hypersingular W | `−∂²G_k/(∂nu_x ∂nu_y)` |

Verwendet wird die **direkte Formulierung** (an einer Kugel gegen eine analytische Referenz geprueft):

```
(½ I − K') nu = g            auf Gamma
p(x_Mikrofon) = − (S nu)(x_Mikrofon)
```

mit Neumann-Daten `g = v_n`. Der Ansatz ist eine Gleichung zweiter Art; die Validierung an einer Kugel mit bekannter Loesung

```
p(r) = (a²/r) · e^{i k (r-a)} / (i k a − 1)     fuer ∂p/∂n = 1, a = 0,13 m
```

ergab ~2 % Fehler bei 500 Hz.

### Diskretisierung

- 4.398 Dreieckselemente (3.112 Teller + 1.286 Messer) in einem gemeinsamen Grid; der Loeffel ist dabei platziert (0,5 mm Spalt).
- Raum: `DP0` (konstant pro Element).
- Pro Mode: `g_m` = Normalgeschwindigkeit `u·n` an den Elementen (3D-Interpolation der FEM-Knotenverschiebungen aus scikit-fem). Die Normalen stammen aus der Tetraeder-basierten Orientierung.
- 72 Frequenzstützstellen zwischen 111 Hz und 8 kHz.
- Pro Frequenz: **eine** (sparse) LU-Zerlegung der 4.398×4.398 komplexen Matrix, danach 48 Ruecksubstitutionen → 72 LU + 3.456 Solves.
- Stabilisierung: `k_c = k (1 + 0,005 i)`, um Innenresonanzen zu daempfen.
- Bandbegrenzung: bins > 8 kHz werden auf 0 gesetzt, bins < 167 Hz nicht extrapoliert, 6,8–8 kHz weich ausgeblendet (`bem.apply_band_limit`).

### Zeichenkonvention

Bempp nutzt `exp(−i omega t)` (ausgehende Welle `e^{+ikr}`), NumPy-FFT nutzt `exp(+i omega t)` (ausgehend `e^{-ikr}`). Daher:

```
p_spec_FFT = Σ_m (−i omega rho0) · c_m(omega) · conj(R_m(omega))
```

Die komplexe Antwort `R_m(f)` wird auf die FFT-Bins interpoliert (Real- und Imaginaerteil getrennt). Danach:

```
p(t) = irfft(p_spec, n = 14400)
```

`p_spec` ist das **diskrete** NumPy-`rfft` (Pa), kein kontinuierliches Pa/Hz.
Die Division der Kraft durch `fs` in `modal_coefficients` ist eine gewaehlte
Skalierung des diskreten Spektrums; die Ruecktransformation ist damit konsistent.
`acoustic_report.json` vermerkt diese Konvention explizit.

## 5. Woher die Formeln kommen

- Rayleigh-Integral: akustische Standardliteratur, in der Anleitung zitiert als [5] (James et al., akustische Uebertragung).
- Helmholtz-Randoperatoren und Potentialoperatoren: Bempp Book / bempp-cl Handbook [4].
- Direkte Formulierung und Burton-Miller-artige Stabilisierung: Chandler-Wilde et al. (von Bempp als Referenz zitiert).
- FFT-Konvention: NumPy-Dokumentation [7].
- Vorzeichen der Neumann-Bedingung `∂p/∂n = i omega rho v_n` fuer `exp(−i omega t)`: direkt aus der Anleitung.

## 6. Ergebnisse (Default BEM)

| Groesse | Wert |
|---|---|
| BEM-Elemente | 4.398 |
| Frequenzstuetzstellen | 72 |
| Druck Spitze | 451,79 mPa (0,4518 Pa) |
| Druck RMS | 46,06 mPa (0,04606 Pa) |
| Mikrofon | (0,35; −0,25; 0,40) m |

## 7. Einschränkungen

- **Einwegkopplung:** Die Luft last wirkt nicht auf die Struktur zurueck (keine-fluid structure interaction).
- **Freies Feld:** kein Tisch, keine Reflexion, kein Raum — der Klang ist trocken.
- **DP0-Elemente:** konstanter Druck pro Dreieck; niedrige Ordnung.
- **72 Frequenzpunkte:** die Antwort wird interpoliert; sehr schmale Resonanzen koennen geglaettet werden.
- **Bandbegrenzung:** `f_max`/`taper_fraction` werden jetzt in beiden Pfaden angewendet; die Antwort oberhalb 8 kHz ist exakt null.
- Beide Koerper in einem Grid, der 0,5-mm-Spalt ist nicht als Kontakt modelliert.
- Nur ein Mikrofonpunkt; keine Richtcharakteristik.
- Keine Kalibrierung: Druck in Pa ist modellhaft.

## 8. Optimierungspotenzial

1. ~Taper auch im BEM-Pfad nachziehen~ — umgesetzt (`apply_band_limit`).
2. Frequenzpunkte adaptiv nahe den Moden verdichten (statt 72 linearer Stuetzstellen).
3. DP1-Elemente oder hoehere Quadratur fuer genauere Abstrahlung.
4. Tisch/Reflexionen als zusaetzliche Randbedingung (Impedanz-RB) oder zweiter Koerper.
5. Luftlast-Rueckkopplung (zweiweg).
6. Mehrere Mikrofonpunkte / HOA-Aufnahme simulieren.

## 9. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| freies Feld | Teller liegt auf Tisch → Reflexionen, Klangfarbe |
| 8 kHz hart begrenzt | echtes Klangspektrum bis >20 kHz |
| Einwegkopplung | Luftmasse verschiebt Resonanzen leicht |
| 1 Mikrofon | Ohr hoert mit zwei Ohren + kopfbezogene Filter |

## 10. Wie sieht das genau aus?

`bem_report.json`:

```json
{
  "solver": "bempp-cl, direkte Formulierung (0.5 I - K') nu = g",
  "n_boundary_elements": 4398,
  "n_bodies": 2,
  "n_frequencies": 72,
  "f_max_hz": 8000.0,
  "taper_fraction": 0.85,
  "stabilization_imag_part": 0.005,
  "convention": "exp(-iwt) im BEM, Konjugation fuer exp(+iwt)-FFT"
}
```

Pump:

```
[Luftschall] Akustik-Backend: bempp
[Luftschall] Druck am Mikrofon: Spitze 451.7918 mPa, RMS 46.0634 mPa
```
