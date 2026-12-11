# Kontaktpuls — Analytischer Halbsinus-Kraftpuls (detailiert)

## 1. Ziel

Ein reproduzierbarer, endlicher Kraftstoss `F(t)`, der auf **alle Varianten** angewendet wird (Modus A der Anleitung: gleicher Kraftpuls fuer den ersten Hoervergleich).

## 2. Was genau berechnet wird

```
F(t) = A · sin(pi · t / tau)   fuer 0 <= t <= tau, sonst 0
A    = pi · J / (2 · tau)
```

Herleitung der Amplitude aus der Impulsbedingung:

```
J = ∫ F(t) dt = A · ∫₀^tau sin(pi t/tau) dt = A · 2 tau / pi
=> A = pi J / (2 tau)
```

Aktuelle Zahlen:

```
J = 1 mN·s = 1,0e-3 N·s
tau = 0,15 ms = 1,5e-4 s
A = pi · 1e-3 / (2 · 1,5e-4) = 10,472 N
numerisch (48 kHz-Raster): Spitze 10,31 N, Integral 0,9917 mN·s
```

Die Abweichung des Integrals (0,8 %) kommt daher, dass der Puls nur ~7 Samples lang ist.

### Spektrum

Die Fourier-Transformierte des Halbsinus ist

```
F~(omega) ~ (1 + e^{-i omega tau}) / ((pi/tau)² - omega²)
```

Die ersten Nullstellen liegen bei `f = 1/(2 tau)`, `3/(2 tau)`, ... also bei
**3,33 kHz** und 10 kHz fuer tau = 0,15 ms. Bei tau = 0,8 ms lag die erste Nullstelle bei 625 Hz — daher wurde tau verkleinert: ein kuerzerer Puls traegt mehr Energie in hohe Frequenzen (Anleitung, Punkt „Kontaktkraft").

### FFT-Skalierung

```
F_fft = numpy.fft.rfft(force) / fs
```

Die Division durch `fs = 48000` ist zwingend: `rfft` summiert ueber Samples, die physikalische Fourier-Transformierte hat die Einheit N·s. Ohne Division waeren alle folgenden Amplituden um Faktor 48000 zu gross (dieser Fehler wurde waehrend der Entwicklung gefunden und behoben).

## 3. Woher die Formeln kommen

- Halbsinuspuls und Impulsaussage: direkt aus der technischen Anleitung (Abschnitt „Zwei Wege zur Kontaktkraft") und Literatur [6, 8] (Chadwick et al.; Siemens, Stossdauer und Anregungsbandbreite).
- Fourier-Transformierte: Standard-Fourieranalysis; NumPy-FFT-Konvention (`exp(+i omega t)` in der Ruecktransformation), siehe NumPy-Dokumentation [7].

## 4. Einschränkungen

- Die Kraftform ist **angenommen**, nicht aus Geometrie oder Material berechnet.
- Keine vertikale Kraftverteilung ueber den Kontaktfleck (nur punktfoermige Projektion in Luftschall).
- Kein Rueckprall, keine Folgekontakte.
- Keine Abhaengigkeit von Auftreffgeschwindigkeit oder Anschlagwinkel.
- Diskretisierungsfehler ~0,8 % im Impuls.

## 5. Optimierungspotenzial

1.tau-Sweep (0,1 / 0,15 / 0,3 ms) und Spektrum vergleichen.
2. Kraft raeumlich ueber eine Kontaktflaeche verteilen (statt punktfoermig).
3. Rueckprall als zweiten Puls ergaenzen (Anleitung: „Rueckprall als weiteren Kontakt uebernehmen").
4. Modus B: gleiche Auftreffgeschwindigkeit + echte Kontaktrechnung (Kontaktrechnung).

## 6. Unterschied zur Realitaet

| Modell | Realitaet |
|---|---|
| glatter Halbsinus | steiler Anstieg, kurzer Kontakt, Nachschwingen, Mikro-Spruenge |
| J = 1 mN·s gewaehlt | J ergibt sich aus Masse × Geschwindigkeit und Kontaktsteifigkeit |
| tau = 0,15 ms angenommen | Kontaktzeit haengt von Klingengeometrie und Geschwindigkeit ab |

## 7. Wie sieht das genau aus?

`force_report.json`:

```json
{
  "mode": "analytic_half_sine",
  "impulse_Ns_target": 0.001,
  "impulse_Ns_numeric": 0.0009917187857963615,
  "pulse_duration_s": 0.00015,
  "offset_s": 0.001
}
```

`force.csv` enthaelt zwei Spalten `t_s,force_N` mit 14.400 Zeilen (der Puls ist nur in den ersten ~0,15 ms nonzero).

Pump: `[Kontaktpuls] Halbsinuspuls: Impuls 0.9917 mN·s`
