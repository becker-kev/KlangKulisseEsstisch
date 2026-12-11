# Konfiguration — Konfiguration und Schnittstellenvertrag (detailiert)

## 1. Ziel im Ablauf

Konfiguration ist die **einzige verbindliche Quelle** fuer alle Zahlen und Dateiformate. Jedes spaetere Modul liest nur `config.yaml` / `materials.yaml` und kennt keine Interna anderer Module. Dadurch sind die Arbeitspakete austauschbar (z. B. Halbsinus ↔ Kontaktrechnung, Rayleigh ↔ BEM).

## 2. Was genau passiert im Code

`src/klangkulisse/config.py`:

```python
load_config()    -> yaml.safe_load("config/config.yaml")
load_materials() -> yaml.safe_load("config/materials.yaml")
output_path(name) -> Pfad unter cfg["output_dir"] (Default: outputs/mvp), mkdir
```

Es wird **nichts gerechnet** — aber es werden alleGroessen festgelegt, die in die Rechnung eingehen:

| Gruppe | Groesse | Aktueller Wert |
|---|---|---|
| Geometrie | Teller-Radius / Dicke | 0,130 m / 0,002 m |
| Geometrie | Anschlagradius / Winkel | 0,0 m (Mitte) / 0° |
| Geometrie | Messer: Klinge L×B×D | 0,10 × 0,018 × 0,0015 m |
| Geometrie | Messer: Griff L×B×H | 0,09 × 0,024 × 0,008 m |
| Geometrie | Spalt zur Platte | 0,5 mm (`geometry.messer.gap_m`) |
| Material | Teller ρ / E / ν | 2400 kg/m³ / 70 GPa / 0,22 (Porzellan) |
| Material | Messer ρ / E / ν | 7850 kg/m³ / 200 GPa / 0,30 |
| Akustik | Mikrofon | (0,35; −0,25; 0,40) m |
| Akustik | c₀ / ρ₀ | 343 m/s / 1,204 kg/m³ |
| Akustik | f_max / taper / max_points | 8000 Hz / 0,85 / 400 |
| Akustik | BEM: Stuetzstellen / Stabilisierung | 72 / 0,005 |
| Simulation | fs / Dauer | 48000 Hz / 0,30 s |
| Moden | Quelle / Anzahl / ζ₀ | scikit_fem / 24 / 0,004 (ζ steigt mit f) |
| Kontakt | Modus / J / τ / v / Dauer | analytic_pulse / 1 mN·s / 0,15 ms (Mitte) / 0,05 m/s / 0,5 ms |
| Export | Gain / Datei | 0,9 / mvp_plate.wav |

## 3. Woher kommen die Werte?

- Die **Struktur** folgt dem Schnittstellenvertrag in `docs/assumptions.md` und den Modul-Docstrings.
- Die **Materialdaten** sind typische Annahmen (Porzellan, Stahl) — keine Messwerte des konkreten Tellers.
- Die **Abtastrate** ist Standard-Audio (48 kHz); die Bandgrenze 8 kHz ist eine bewusste Rechenzeitbegrenzung aus der Anleitung („Prototyp bis 8 kHz").
- Das **Annahmenregister** (`docs/assumptions.md`) markiert jede nicht messbare Groesse explizit.

## 4. Einschränkungen

- Schema-Validierung (`config.validate_config`) deckt Pflichtfelder, Bereiche und Nyquist-Bedingung ab; Einheiten bleiben Konvention.
- `taper_fraction` und `f_max_hz` werden in beiden Akustik-Backends angewendet (siehe Luftschall).
- Keine Versionsverwaltung der Konfiguration pro Lauf — `run_summary.json` enthaelt nur einen Teil.

## 5. Optimierungspotenzial

1. Erweiterung der Validierung auf ein `pydantic`-Modell mit Einheiten (`pint`).
2. Config-Snapshots: komplette aufgeloeste Konfiguration in `run_summary.json` schreiben -> Reproduzierbarkeit.
3. Parameter-Sweep-Datei fuer Variantenstudien (Modus, Dauer, Mikrofonposition).
4. ~Zentrales `taper`-Handling~ — umgesetzt in `bem.apply_band_limit` und `_rayleigh_pressure`.

## 6. Unterschied zur Realitaet / Annahmen

| Groesse | Modell | Realitaet |
|---|---|---|
| Material | homogenes Porzellan | Dickenverlauf, Glasur, E-Modul temperaturabhaengig |
| Lagerung | idealisiert (spaeter in Modalanalyse) | Teller liegt auf einem Ring, Reibung |
| Kontakt | angenommener Puls | abhaengig von Geschwindigkeit, Winkel, Oberflaeche |
| Pegel | fixer Gain | Mikrofonkette muss kalibriert werden |

## 7. Wie sieht das genau aus?

`config/config.yaml` (Auszug):

```yaml
geometry:
  plate: { radius_m: 0.130, thickness_m: 0.0020, contact_radius_m: 0.0 }
  messer: { blade_length_m: 0.10, bowl_c_m: 0.0065, gap_m: 0.0005 }
  placement:
    loeffel_translation_m: [0.0, 0.0, 0.008]   # Fallback; Szene berechnet aus Kontaktpunkt
    loeffel_rotation_deg: [0.0, 0.0, 0.0]
contact:
  mode: analytic_pulse
  impulse_Ns: 0.001
  pulse_duration_s: 0.00015
```

Jeder Lauf beginnt mit der Pump-Zeile:

```
[Konfiguration] Konfiguration und Materialkatalog geladen
```
