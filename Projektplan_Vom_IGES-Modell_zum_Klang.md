# Projektplan: Vom IGES-Modell zum Klang

**Übergeordneter Plan zur Akustiksimulation** „Teller und Messer · Open-Source-Workflow"

## Projektziel

Erzeugung einer WAV-Datei, die den leichten Anschlag eines Tafelmessers auf einen intakten Teller an einem festgelegten Mikrofon wiedergibt. Der Plan gilt sowohl für vorhandene IGES-Dateien als auch für selbst konstruierte Formen und erlaubt den Vergleich unterschiedlicher Geometrien auf einer gemeinsamen Pegelskala.

**Zwei Betriebsmodi, die zu denselben Schnittstellen führen:**
- **Modus A – Pulsvergleich:** alle Formen erhalten denselben endlichen Kraftstoß (erster Hörvergleich).
- **Modus B – Geschwindigkeitsvergleich:** alle Formen erhalten dieselbe Auftreffgeschwindigkeit; die Kontaktrechnung bestimmt je Form Kraft und Wirkdauer neu.

---

## 0. Schnittstellenvertrag (für alle Aufgaben verbindlich)

Dieser Abschnitt ist die zentrale Voraussetzung für die Unabhängigkeit der Aufgabenpakete. Alle Pakete arbeiten ausschließlich gegen diese Vereinbarung und nicht gegen internes Wissen anderer Pakete.

### 0.1 Einheiten, Koordinaten, Festgrößen

| Festlegung | Wert / Regel |
|---|---|
| Einheitensystem | Intern durchgängig SI (m, kg, s, Pa) |
| Beispielprüfung | Teller Ø 260 mm → im Modell 0,260 m; Masse aus Volumen × Dichte gegen Waage prüfen |
| Koordinatensystem | Ein gemeinsames, dokumentiertes Weltkoordinatensystem für Teller, Messer und Mikrofon |
| Mikrofon | Position und Ausrichtung fest vorgegeben, in allen Varianten identisch |
| Anschlag | Ort, Richtung und Relativgeschwindigkeit fest vorgegeben und protokolliert |
| Lagerung | Tellerauflage und Griffhaltung als gemessene oder angenäherte elastische Lager dokumentiert |
| Materialien | Dichte, Elastizitätsmodul, Querkontraktionszahl je Körper in einem zentralen Materialkatalog |
| Wandstärken | Bei reinem Schalen-CAD separat vorgeben und für die akustische Oberfläche rekonstruieren |

**Annahmenregister:** Jede nicht messbare Größe wird als *Annahme* gekennzeichnet, mit Begründung versehen und variierbar gehalten. Insbesondere Kontakt und Dämpfung sind aus der IGES-Geometrie allein nicht eindeutig bestimmbar.

### 0.2 Dateiformate und Namenskonvention

| ID | Interface | Format / Dateien | Erzeuger | Konsument |
|---|---|---|---|---|
| I-00 | Konfiguration & Materialkatalog | `config.yaml` / `materials.yaml` | AP-00 | alle |
| I-01 | Geometrie | `teller.igs`, `messer.igs`, `geometry_report.md`, optional `*.FCStd` | AP-01 / AP-02 | AP-03, AP-04 |
| I-02 | FEM-Strukturnetz | `teller.inp`, `messer.inp` inkl. Elementtyp, Knotenreihenfolge, Gruppen (Material, Lagerung, Kontakt) | AP-03 | AP-05, AP-06, AP-08 |
| I-03 | Akustisches Oberflächennetz | geschlossenes, orientiertes Dreiecksnetz + Interpolationsgewichte / FE-Knotenzuordnung | AP-04 | AP-10 |
| I-04 | Modaldaten | `.dat` (Frequenzen), `.frd` (Eigenvektoren), `modal.csv` (Normierung, modale Masse, Dämpfung) | AP-05, AP-06 | AP-09 |
| I-05 | Kontaktkraft-Zeitreihe | `force.csv` (t, Kraft, Position auf Kontaktfläche), same schema für beide Modi | AP-07 / AP-08 | AP-09 |
| I-06 | Oberflächengeschwindigkeit | komplexe Normalgeschwindigkeit je Frequenz und akustischem Punkt (`velocity.npz`) | AP-09 | AP-10 |
| I-07 | Akustik-Ergebnis | komplexes Druckspektrum + Druckzeitreihe in Pa (`pressure.npz`) | AP-10 | AP-11 |
| I-08 | Audio | `*.wav` + `export_metadata.json` (Gain, Skala, Sample-Rate) | AP-11 | AP-12 |
| I-09 | Referenzmessungen | Rohaufnahmen + Protokoll (Auflage, Griff, Ort, Richtung, Geschwindigkeit) | AP-12 | AP-12 |

**Regel:** Jedes Paket darf sein Interface nur über die hier genannten Dateien verlassen. Änderungen am Vertrag erfolgen zentral in AP-00 und werden versioniert.

---

## 1. Aufgabenpakete

Jedes Paket ist ein eigenständiger Aufgabenbereich mit genau definierter Eingabe, definierter Ausgabe und eigenen Abnahmekriterien. Pakete können getrennt vergeben, einzeln getestet und unabhängig ersetzt werden (z. B. AP-07 durch AP-08, AP-01 durch AP-02).

---

### AP-00 — Projektkonfiguration und Schnittstellenvertrag

**Ziel:** Einzige verbindliche Quelle für Einheiten, Koordinaten, Festgrößen, Materialdaten, Annahmen und Dateiformate bereitstellen.

- **Eingabe:** Anforderungen des Projekts; Messprotokolle; Zeichnungen.
- **Ergebnis:** `config.yaml`, `materials.yaml`, `assumptions.md`, Versionsstand des Schnittstellenvertrags (I-00).
- **Werkzeuge:** Text-/Konfigurationsdateien, Versionsverwaltung.
- **Inhalt:** Festgrößen und Annahmenregister pflegen; Namenskonventionen und Pfade festlegen; Änderungen am Vertrag versionieren und kommunizieren.
- **Abnahme:** Alle festen Größen (Mikrofon, Anschlag, Lagerung, Materialien, Einheiten) sind dokumentiert; jede Annahme ist gekennzeichnet und begründet.
- **Unabhängigkeit:** Hängt von keinem anderen Paket ab; alle anderen hängen nur von I-00 ab.
- **Risiko:** Unklare Festgrößen ⇒ in allen Folgepaketen streuende Ergebnisse. Daher zuerst abschließen.

---

### AP-01 — Geometrie übernehmen (vorhandene IGES-Dateien)

**Ziel:** Gegebene `teller.igs` / `messer.igs` in das Modell überführen und auf die reale Anordnung prüfen.

- **Eingabe:** Bestehende IGES-Dateien; I-00.
- **Ergebnis:** I-01 (validierte IGES-Dateien + `geometry_report.md`).
- **Werkzeuge:** Gmsh mit OpenCASCADE (`gmsh.model.occ.importShapes`, `synchronize()`).
- **Inhalt:** Flächen, Volumenkörper und Begrenzungsmaße inspizieren; bei reinen Flächen offene Ränder finden, kleine Spalte gezielt vernähen und den geschlossenen Körper erneut prüfen; Ausrichtung in Anschlagstellung im gemeinsamen Koordinatensystem herstellen.
- **Abnahme:** Durchmesser, Dicke, Volumen, Achsen und Position der Kontaktflächen passen zur realen Anordnung; Körper ist geschlossen; Maße gegen Zeichnung geprüft.
- **Unabhängigkeit:** Alternative zu AP-02; beide erzeugen dasselbe I-01 und sind gegenseitig austauschbar.
- **Risiko:** Zu große Reparaturtoleranz verschluckt dünne Bereiche (z. B. Fußring, Klinge).

---

### AP-02 — Geometrie selbst konstruieren (FreeCAD, parametriscch)

**Ziel:** Parametrische CAD-Modelle für Teller und Messer erstellen und als IGES exportieren.

- **Eingabe:** Gemessene Maße; I-00.
- **Ergebnis:** I-01 (IGES-Dateien + editierbare `*.FCStd` + `geometry_report.md`).
- **Werkzeuge:** FreeCAD (Skizze, Revolution, Loft, Part Export).
- **Inhalt:**
  - **Teller:** geschlossener radialer Querschnitt (Achse → Boden → Fußring → Flanke → Rand → Achse); Innen-/Außenkontur bestimmen Dickenverlauf; Profil um 360° drehen; Radius, Wandstärke, Randhöhe als veränderbare Maße speichern.
  - **Messer:** mehrere gemessene Querschnitte entlang der Klinge per Loft verbinden; Klingenrücken und gerundete Kontaktzone erhalten; Griff separat aufbauen, falls Material/Verbindung abweicht.
  - Beide Objekte in Anschlagstellung ausrichten; IGES je Objekt exportieren und neu öffnen.
- **Abnahme:** Exportierte IGES-Dateien neu geöffnet und ihre Maße gegen die Zeichnung geprüft; FCStd-Dateien gesichert; Maße parameterisiert.
- **Unabhängigkeit:** Alternative zu AP-01; identisches I-01.
- **Risiko:** Reines Schalen-CAD ⇒ reale Dicke muss in AP-00 separat vorgegeben werden.

---

### AP-03 — Struktur-FEM-Netz erstellen

**Ziel:** Für beide Körper ein vernetztes Strukturvolumen mit korrekten Gruppen für CalculiX bereitstellen.

- **Eingabe:** I-01, I-00.
- **Ergebnis:** I-02 (`teller.inp`, `messer.inp` mit Material-, Lagerungs- und Kontaktgruppen).
- **Werkzeuge:** Gmsh.
- **Inhalt:** Körper prüfen und Strukturvolumen, Kontaktflächen und Luftgrenzflächen kennzeichnen; quadratische Volumenelemente als Einstieg; lokale Verfeinerung an dünnen Stellen, Fußring, Übergang Klinge–Griff und Kontaktfleck; Gruppen anlegen; Export auf Elementtyp, Knotenreihenfolge und Gruppen prüfen.
- **Abnahme:** Netz geschlossen und fehlerfrei; Gruppen vollständig; Elementtyp/Knotenreihenfolge beim Export verifiziert; Einheitenprüfung bestanden.
- **Unabhängigkeit:** Arbeitet nur auf I-01; benötigt keine Moden-, Kontakt- oder Akustikergebnisse.
- **Risiko:** Fehlerhafte Knotenreihenfolge oder Gruppen ⇒ Fehler in AP-05/06/08, die erst dort auffallen (daher Exportkontrolle hier).

---

### AP-04 — Akustische Grenzfläche erstellen

**Ziel:** Eine geschlossene, orientierte Dreiecksfläche der Außenseiten beider Körper plus Abbildung auf die FE-Knoten bereitstellen.

- **Eingabe:** I-01, I-00.
- **Ergebnis:** I-03 (Oberflächennetz + Interpolationsgewichte je akustischem Punkt).
- **Werkzeuge:** Gmsh.
- **Inhalt:** Oberseite, Unterseite und Rand aus den Außenseiten ableiten; auf Löcher, doppelte Flächen und Normalenrichtung prüfen; FE-Knoten oder Interpolationsgewichte je akustischem Punkt speichern; berührende Flächen für die spätere Luftgrenze markieren.
- **Abnahme:** Fläche geschlossen, orientiert, keine Löcher oder Duplikate; Normalen zeigen vom Körper zur Luft; Zuordnungstabelle vollständig.
- **Unabhängigkeit:** Läuft parallel zu AP-03 auf derselben Geometrie, aber ohne Rückgriff auf I-02.
- **Risiko:** Falsche Normalenrichtung oder Spaltweite verfälscht AP-10 (Vorzeichen der Neumann-Randbedingung).

---

### AP-05 — Modalanalyse Teller

**Ziel:** Eigenfrequenzen und Schwingungsformen des Tellers unter der gewählten Lagerung bestimmen.

- **Eingabe:** I-02 (Teller), I-00 (Material, Lagerung, Dämpfung).
- **Ergebnis:** I-04 (Telleranteil: `.dat`, `.frd`, `modal.csv`).
- **Werkzeuge:** CalculiX (`ccx -i teller_moden`).
- **Inhalt:** Dichte, E-Modul, Querkontraktionszahl im `.inp` angeben; Tellerauflage als elastische Lager abbilden; `*FREQUENCY`-Schritt über das Zielband hinaus; Knotenverschiebungen via `*NODE FILE, U` anfordern; Frequenzen und Eigenvektoren übernehmen; Normierung/modale Masse dokumentieren.
- **Abnahme:** Moden über Zielband vorhanden; Normierung und modale Masse dokumentiert; Dämpfungswerte aus Einzelanschlägen unter derselben Lagerung bestimmt.
- **Unabhängigkeit:** Getrennt von AP-06; identische Methodik, anderer Körper; benötigt keine Kontaktdaten.
- **Risiko:** Sechs Starrkörpermoden bei freier Lagerung müssen von elastischen Moden getrennt werden.

---

### AP-06 — Modalanalyse Messer

**Ziel:** Eigenfrequenzen und Schwingungsformen des Messers unter der gewählten Griffhaltung bestimmen.

- **Eingabe:** I-02 (Messer), I-00 (Material, Lagerung, Dämpfung).
- **Ergebnis:** I-04 (Messeranteil: `.dat`, `.frd`, `modal.csv`).
- **Werkzeuge:** CalculiX (`ccx -i messer_moden`).
- **Inhalt:** Analog zu AP-05, mit Griff als elastischer Lager; ggf. Material/Verbindung des separat gebauten Griffs berücksichtigen.
- **Abnahme:** Wie AP-05, für den Messerkörper.
- **Unabhängigkeit:** Getrennt von AP-05; identisches Format, anderer Körper.
- **Risiko:** Übergang Klinge–Griff ist netztechnisch kritisch (siehe AP-03).

---

### AP-07 — Kontaktkraft: analytischer Halbsinuspuls (Modus A)

**Ziel:** Einen reproduzierbaren, festen Kraftpuls für den ersten Hörvergleich aller Formen definieren.

- **Eingabe:** I-00 (Impuls J, Pulsdauer τ, Kontaktfleck aus Geometrie).
- **Ergebnis:** I-05 (`force.csv` im vereinbarten Schema).
- **Werkzeuge:** Python / Tabellenkalkulation.
- **Inhalt:** Halbsinuspuls mit Dauer τ und Impuls J: im Kontaktintervall `F(t) = πJ/(2τ) · sin(πt/τ)`, außerhalb `F = 0`; Kraft über den Kontaktfleck verteilen; bei festem J den Einfluss kürzerer Pulse auf höhere Frequenzbereiche dokumentieren.
- **Abnahme:** Zeitintegral entspricht J; Pulsdauer und Verteilung dokumentiert; Schema entspricht I-05.
- **Unabhängigkeit:** Alternative zu AP-08; beide erzeugen dasselbe I-05, sodass AP-09 den Erzeuger nicht kennt.
- **Risiko:** Puls ist eine Annahme — nicht aus Geometrie ableitbar; daher im Annahmenregister führen.

---

### AP-08 — Kontaktkraft: dynamische Kontaktrechnung (Modus B)

**Ziel:** Für neue Anschläge bei gegebener Auftreffgeschwindigkeit die tatsächliche Kontaktkraft je Form berechnen.

- **Eingabe:** I-02 (beide Körper), I-00 (Relativgeschwindigkeit, Orientierung, Anschlagort).
- **Ergebnis:** I-05 (`force.csv`, gleiches Schema wie AP-07).
- **Werkzeuge:** CalculiX (dynamischer Kontaktlauf).
- **Inhalt:** Beide elastischen Körper mit gemessener Relativgeschwindigkeit und Orientierung starten; Flächenpressung bzw. Knotenkräfte mit Zeit und Position exportieren; Zeitschritt und lokales Netz verfeinern, bis Impuls, Kontaktzeit und Spektrum stabil sind; Rückprall als weiteren Kontakt übernehmen.
- **Abnahme:** Impuls, Kontaktzeit und Spektrum stabil (Konvergenz gezeigt); Kräfte im I-05-Schema; Rückprall berücksichtigt.
- **Unabhängigkeit:** Alternative zu AP-07; benötigt keine Modaldaten (Pfad über transiente Lösung möglich).
- **Risiko:** Höchster Rechenaufwand; starke Abhängigkeit von Netzgüte und Zeitschritt.

---

### AP-09 — Schwingungsantwort und Oberflächengeschwindigkeit

**Ziel:** Aus Kraft und Moden (oder direkt aus der transienten Lösung) die Normalgeschwindigkeit an der Außenfläche je akustischem Punkt rekonstruieren.

- **Eingabe:** I-04 (Modaldaten), I-05 (Kontaktkraft), I-03 (akustische Punkte/Interpolationsgewichte).
- **Ergebnis:** I-06 (`velocity.npz`: komplexe Normalgeschwindigkeit je Frequenz und Punkt).
- **Werkzeuge:** Python / NumPy (modale Projektion), alternativ direkte Übernahme aus CalculiX.
- **Inhalt:** Räumliche Kraftverteilung für jeden Körper auf seine Eigenformen projizieren; gedämpfte modale Bewegungsgleichungen lösen; Normalgeschwindigkeit an der Außenfläche rekonstruieren; **oder** Geschwindigkeiten direkt aus der transienten FE-Lösung übernehmen; Verlauf nur einmal an die Akustik übergeben.
- **Abnahme:** Geschwindigkeit für alle akustischen Punkte und Frequenzen vorhanden; Normalenprojektion konsistent mit I-03; Dämpfung berücksichtigt.
- **Unabhängigkeit:** Konsument zweier alternativer Kraftquellen (AP-07/AP-08) — kennt weder deren interne Implementierung noch ihre Abhängigkeiten; erzeugt genau ein I-06.
- **Risiko:** Falsche Modennormierung oder fehlende Dämpfung ⇒ falsche Amplituden in AP-10.

---

### AP-10 — Luftschalllösung am Mikrofon

**Ziel:** Aus der Oberflächengeschwindigkeit das komplexe Druckspektrum und die Druckzeitreihe am festgelegten Hörort berechnen.

- **Eingabe:** I-06 (Geschwindigkeit), I-03 (Oberflächennetz), I-00 (Mikrofonposition, ρ, FFT-Konvention).
- **Ergebnis:** I-07 (`pressure.npz`: komplexes Druckspektrum + Druckzeitreihe in Pa).
- **Werkzeuge:** Bempp-cl (Helmholtz-Potentialoperatoren).
- **Inhalt:** Je Frequenz komplexe FE-Geschwindigkeit auf das akustische Netz interpolieren und auf die Außennormale projizieren; ausstrahlendes Helmholtz-Außenraumproblem für beide Körper mit Neumann-Randdaten lösen; Druck am Mikrofon mit Potentialoperatoren auswerten. Konvention: für `exp(−iωt)` und Normale vom Körper zur Luft gilt `∂p/∂n = iωρ vₙ`. FFT-Konvention an den Solver anpassen; berührende Flächen von der Luftgrenze ausschließen; als Näherung Pose nach Trennung festhalten und Spaltweite prüfen. Aus dem Spektrum eine Druckzeitreihe bilden (Prototyp bis 8 kHz, weiches Ausblenden, Zeitfenster T erfasst Nachklang, Schrittweite 1/T löst schmale Resonanzen auf, konjugiertsymmetrische inverse Transformation, Laufzeit und Pa-Skalierung prüfen).
- **Abnahme:** Druck in Pa am Mikrofon; Spektrum und Zeitreihe konsistent; Laufzeit und Skalierung geprüft; Bandbegrenzung dokumentiert.
- **Unabhängigkeit:** Arbeitet nur mit I-03 und I-06; nicht mit Geometrie- oder FEM-Interna.
- **Risiko:** Einwegkopplung und freies Schallfeld ⇒ trockener Klang, keine Tisch-/Raumanteile; vernachlässigte Luftlast verändert Resonanzen/Dämpfung.

---

### AP-11 — Audio-Export (Python, WAV)

**Ziel:** Den Schalldruck auf einer gemeinsamen Pegelskala in PCM wandeln und als WAV exportieren.

- **Eingabe:** I-07 (Druckzeitreihe), I-00 (Pegelskala/Gain, Sample-Rate).
- **Ergebnis:** I-08 (`*.wav`, `export_metadata.json`).
- **Werkzeuge:** Python mit `numpy` und `wave`.
- **Inhalt:** Gleichmäßig abgetasteten Schalldruck auf gemeinsamer Pegelskala in PCM umwandeln; Dateien nicht einzeln normalisieren; für Klangfarbenvergleich separate pegelangepasste Hörkopien erzeugen; für absoluten Schalldruck Mikrofonkette kalibrieren und `p(t)` in Pa auswerten; Exportmaßstab dokumentieren.
- **Abnahme:** WAV abspielbar; Gain und Skala in Metadaten festgehalten; identische Skala für alle Varianten; Sample-Rate und Laufzeit geprüft.
- **Unabhängigkeit:** Reiner Formatierungs-/Exportschritt; benötigt keine Solver-Interna.
- **Risiko:** Einzelnormalisierte Dateien verbergen Pegelunterschiede; angenehm laute WAV kann falschen Schalldruck repräsentieren.

---

### AP-12 — Validierung, Messkampagne und Formvergleich

**Ziel:** Nachweis, dass die Rechenkette funktioniert und dass eine neue Form tatsächlich vorhersagbar ist; Störgrößen bewerten.

- **Eingabe:** I-08 (WAVs), I-04, I-09 (Referenzmessungen), I-00.
- **Ergebnis:** Validierungsbericht, freigegebene Variantenergebnisse, aktualisiertes Annahmen-/Störgrößenregister.
- **Werkzeuge:** Messsetup, Audioanalyse, Protokollierung.
- **Inhalt:**
  - **Messdesign:** Referenzpaar und eine unabhängige Variante; feste Mikrofonposition, deaktivierte automatische Verstärkung; je Kombination z. B. zehn Einzelanschläge; Auflage, Griff, Anschlagort, Richtung und Geschwindigkeit protokollieren; Referenzteller und -messer zusätzlich einzeln anregen.
  - **Modellabstimmung:** Parameter am Referenzpaar bestimmen und danach festschreiben; neue Form zuerst simulieren, dann messen (Geometrie bleibt außen vor).
  - **Prüfungen:** Eigenfrequenzen (drei stärkste zuordenbare Resonanzen), Nachklang (20-dB-Abfall je Mode), Anschlag (Zeitnull, Spektrale Energie 2–4 und 4–8 kHz in den ersten 10 ms, Folgekontakte, Mikrofonlaufzeit), Formvergleich (erst gleicher Kraftpuls, dann gleiche Geschwindigkeit mit neu berechneter Kraft).
  - **Störgrößen:** lineare Schwingungen/festhaltene Pose (fehlender Beschleunigungsschall), Einwegkopplung/freies Feld (trockener Klang, fehlende Tischanteile), digitale Pegelskala/unkalibrierte Aufnahme (verdeckte Pegelunterschiede) — jeweils mit Gegenmaßnahme dokumentieren.
- **Abnahme:** Alle Prüfungen gegen die projektierten Grenzwerte ausgewertet; Formeffekt nur anerkannt, wenn er die beobachtete Wiederholstreuung übersteigt; offene Punkte als Annahmen markiert.
- **Unabhängigkeit:** Konsument aller Ergebnisse; erzeugt keine Solver-Daten, sondern Urteile und freigaben.
- **Risiko:** Ohne reale Vergleichsaufnahme bleiben Kontaktkraft, Abklingzeiten und absoluter Pegel Annahmen.

---

## 2. Abhängigkeiten und Parallelisierung

```mermaid
graph LR
  AP00[AP-00 Konfiguration] --> AP01[AP-01 IGES übernehmen]
  AP00 --> AP02[AP-02 FreeCAD]
  AP00 --> AP03[AP-03 Strukturnetz]
  AP00 --> AP04[AP-04 Akustikfläche]
  AP01 --> AP03
  AP02 --> AP03
  AP01 --> AP04
  AP02 --> AP04
  AP03 --> AP05[AP-05 Moden Teller]
  AP03 --> AP06[AP-06 Moden Messer]
  AP03 --> AP08[AP-08 Kontakt dynamisch]
  AP00 --> AP07[AP-07 Kraftpuls]
  AP05 --> AP09[AP-09 Oberflächengeschwindigkeit]
  AP06 --> AP09
  AP07 --> AP09
  AP08 --> AP09
  AP04 --> AP09
  AP09 --> AP10[AP-10 Luftschall]
  AP04 --> AP10
  AP10 --> AP11[AP-11 WAV-Export]
  AP11 --> AP12[AP-12 Validierung]
  AP04 -.Messungen.-> AP12
```

**Parallele Startfähigkeit (nach AP-00):**

| Welle | Pakete | Voraussetzung |
|---|---|---|
| Welle 1 | AP-01 **oder** AP-02 (alternativ), AP-04 | I-00 |
| Welle 2 | AP-03, AP-07 | I-01 (bzw. I-00 für AP-07) |
| Welle 3 | AP-05, AP-06, AP-08 | I-02 |
| Welle 4 | AP-09 | I-04, I-05, I-03 |
| Welle 5 | AP-10 | I-03, I-06 |
| Welle 6 | AP-11 | I-07 |
| Welle 7 | AP-12 | I-08, Messdaten |

**Austauschbarkeit (Design für Unabhängigkeit):**
- AP-01 ⇄ AP-02: beide liefern I-01.
- AP-07 ⇄ AP-08: beide liefern I-05; AP-09 bleibt unverändert.
- AP-05/AP-06: gleiche Methodik, getrennte Körper, gleiches I-04-Format.
- AP-12 konsumiert nur fertige Artefakte und greift nicht in Solver ein.

---

## 3. Meilensteine und erster sinnvoller Lieferstand

| Meilenstein | Inhalt | Kriterium |
|---|---|---|
| M0 — Vertrag steht | AP-00 abgeschlossen | Alle Festgrößen und Annahmen dokumentiert |
| M1 — Geometrie & Netze | AP-01/02, AP-03, AP-04 | Zwei kontrollierte Netze, Geometrie gegen Zeichnung geprüft |
| M2 — Mechanik | AP-05, AP-06, AP-07 | Eigenfrequenzen beider Objekte, dokumentierter Kraftpuls |
| M3 — Erster Hörstand | AP-09, AP-10, AP-11 | Druck am Mikrofon und daraus exportierte WAV |
| M4 — Vorhersage | AP-08, AP-12 | Validierte neue Form; Grenzwerte geprüft |

**Erster sinnvoller Lieferstand (M3):** zwei kontrollierte Netze, Eigenfrequenzen beider Objekte, dokumentierter Kraftpuls, Druck am Mikrofon und eine daraus exportierte WAV. Ohne reale Vergleichsaufnahme bleiben Kontaktkraft, Abklingzeiten und absoluter Pegel Annahmen.

---

## 4. Projektziele für die Validierung (AP-12)

| Prüfung | Arbeitsmaßstab |
|---|---|
| Eigenfrequenzen | Drei stärkste zuordenbare Resonanzen; Startziel ≤ 5 % Abweichung Messung/Rechnung, < 2 % Änderung zwischen zwei feinsten Strukturvernetzungen |
| Nachklang | 20-dB-Pegelabfall je zugeordneter Mode über Rauschen; Startziel ≤ 20 % Abweichung; bei Überlagerung/geringem Störabstand keine belastbare Abklingzeit angeben |
| Anschlag | Zeitnull am Anschlag; spektrale Energie der ersten 10 ms in 2–4 und 4–8 kHz; Folgekontakte; Mikrofonlaufzeit berücksichtigen |
| Formvergleich | Erst gleiche Kraftpulse, dann gleiche Geschwindigkeit mit neu berechneter Kraft; Formeffekt nur bei Überschreiten der Wiederholstreuung als nachgewiesen werten |

Die genannten Grenzwerte sind **Projektziele**, keine garantierten Messgrößen.

---

## 5. Quellen und technische Dokumentation

| Nr. | Quelle |
|---|---|
| [1] | FreeCAD · IGES-Export |
| [2] | Gmsh · OpenCASCADE und Vernetzung |
| [3] | CalculiX · Handbuch, Dynamik und Kontakt |
| [4] | Bempp · Helmholtz-Potentialoperatoren |
| [5] | James et al. · akustische Übertragung |
| [6] | Chadwick et al. · Stoß und Beschleunigungsschall |
| [7] | Python · unkomprimierte WAV-Dateien |
| [8] | Siemens · Stoßdauer und Anregungsbandbreite |

---

## 6. Empfohlene Startreihenfolge (minimaler erster Sprint)

**Leitsatz:** Die erste WAV ist der früheste Nachweis, dass die Rechenkette funktioniert. Erst danach verfeinern — nicht umgekehrt.

### Welle 0 — Vertrag minimal aufsetzen (AP-00, halber Tag)

Nur das Notwendigste festlegen, damit danach niemand blockiert:
- Einheiten (SI) und gemeinsames Koordinatensystem
- Mikrofonposition, Anschlagort und -richtung
- Materialdaten (ρ, E, ν) für beide Körper
- Annahmenregister anlegen (Kontakt, Dämpfung, Lagerung sind von Anfang an *Annahmen*)
- Schemata der Interfaces I-05 (`force.csv`), I-06 (`velocity.npz`), I-07 (`pressure.npz`) festlegen

### Welle 1 — Geometrie bewusst einfach halten (AP-01 **oder** AP-02)

- Wenn IGES vorhanden: AP-01, sonst AP-02 mit **stark vereinfachtem Profil** (einfacher Teller, Messer als einfacher Körper). Fußring, Klingenrücken und Griffdetails erst später.
- Noch radikaler für den reinen Smoke-Test: eine einfache Scheibe/Platte als Platzhalter, nur um die Solverkette zu testen.
- **Einheitenprüfung sofort:** Ø 260 mm → 0,260 m im Modell; Masse aus Volumen × Dichte gegen die Waage.

### Welle 2 — Netze parallel bauen (AP-03 + AP-04)

- Gmsh: `importShapes` → `synchronize()`, geschlossenen Körper prüfen, quadratische Volumenelemente, Exportkontrolle (Elementtyp, Knotenreihenfolge, Gruppen).
- **AP-04 nicht hinten anstellen:** Normalenrichtung (vom Körper zur Luft), Löcher und doppelte Flächen sind die klassischen stillen Fehler, die erst in AP-10 auffallen.
- Beide laufen parallel auf derselben Geometrie, ohne gegenseitige Abhängigkeit.

### Welle 3 — Mechanik mit dem billigen Kontaktmodell (AP-05, AP-06, AP-07)

- `ccx -i teller_moden`, `ccx -i messer_moden` mit vorerst einfacher Lagerung; sechs Starrkörpermoden trennen.
- **AP-07 statt AP-08:** Halbsinuspuls mit `J = 1 mN·s` (Beispiel aus der Anleitung) und variabler Dauer τ. Deterministisch, billig, sofort verfügbar.
- Dämpfung vorerst annehmen und kennzeichnen — nicht auf Messdaten warten.

### Welle 4 — Erste WAV erzeugen (AP-09 → AP-10 → AP-11)

- Modale Projektion → Normalgeschwindigkeit an den akustischen Punkten.
- Bempp-cl bis 8 kHz, weich ausgeblendet, Druck am Mikrofon.
- WAV exportieren, **gleiche Pegelskala für alle Varianten**, nicht einzeln normalisieren.

### Welle 5 — Anhören und erst dann verfeinern

- Klingt der Nachklang plausibel? Wenn ja: Geometrie detaillieren, Dämpfung kalibrieren.
- Wenn der Klick zu schwach ist: frühe Bewegung und Starrkörperbeschleunigung prüfen (Beschleunigungsschall fehlt bei rein elastischen Moden).
- Tischanteile/Raumimpulsantwort sind ein **eigener späterer Schritt**, kein Blockierer für die erste WAV.

### Bewusst zurückgestellt

| Zurückgestellt | Warum |
|---|---|
| AP-08 (dynamischer Kontakt) | Höchster Aufwand; AP-07 liefert schon I-05 und ist austauschbar |
| AP-12 (Messkampagne, 10 Anschläge) | Erst wenn die Kette steht und das Referenzpaar existiert |
| Tisch-/Raumreflexionen, Kalibrierung | Verbessern Realismus, ändern aber nicht die Funktionsfähigkeit der Kette |
| Detaillierte Geometrie (Fußring, Klingenrücken) | Netz und Moden sind erst mit einfacher Form validierbar |

### Checkliste für den ersten Tag

- [ ] AP-00: Festgrößen + Annahmenregister + Interface-Schemata stehen
- [ ] Einheitenprüfung bestanden (0,260 m, Masse gegen Waage)
- [ ] Einfachste Geometrie erzeugt/importiert und geschlossen
- [ ] Gmsh-Exportkontrolle: Elementtyp, Knotenreihenfolge, Gruppen
- [ ] Akustikfläche: Normalen, Löcher, Duplikate geprüft
- [ ] `ccx -i teller_moden` und `ccx -i messer_moden` laufen durch
- [ ] Halbsinuspuls `J = 1 mN·s` als `force.csv` erzeugt
- [ ] Druck am Mikrofon berechnet und erste WAV abspielbar
