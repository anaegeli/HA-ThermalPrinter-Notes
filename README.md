# Thermal Printer Notes for Home Assistant

Eine Custom-Integration für Home Assistant mit einer eigenen Dashboard-Karte für private Markdown-Notizen auf einem ESPHome-/Cashino-Thermodrucker (EP-261C oder EP-382C). Jeder angemeldete Home-Assistant-Benutzer sieht ausschliesslich den eigenen Entwurf, die eigene Vorschau und den eigenen Verlauf. Mehrere Drucker werden als getrennte Integrationseinträge verwaltet.

## Funktionen

- Druckerauswahl direkt in der Karte; pro ESPHome-Gerät ein Druckerprofil und pro Benutzer der zuletzt verwendete Drucker
- Ethernet oder WLAN über `network_type` oben in der Gerätekonfiguration
- Frei wählbare WLAN-Secret-Namen, ESP32-Neustart-Knopf und Diagnose für ESPHome-Version und WLAN-Signal
- Persönlicher Entwurf mit automatischem Speichern 500 ms nach der letzten Änderung
- Persönlicher Verlauf pro Benutzer über alle Drucker hinweg mit den letzten 200 Einträgen
- **Speichern** legt eine Notiz ohne Druck im Verlauf ab; beim Drucken wird der Verlaufseintrag zuerst angelegt
- Markdown-Werkzeugleiste für Überschriften, Fett, Unterstreichen, Inline-Breite, Listen, Checklisten, Links, Trennlinien und QR-Codes
- Modellabhängige Vorschau: EP-261C mit 384 Punkten und 32/42 Zeichen; EP-382C mit 576 Punkten und 48/64 Zeichen
- Drei globale Schriftgrössen: klein (Font B, 42 bzw. 64 Zeichen), normal und doppelte Grösse
- Doppelte Breite gezielt für markierte Wörter oder Zeilen mit `==breit==`; gemischter Umbruch nach echten Druckspalten
- Zuverlässige Breitenwechsel innerhalb einer Zeile über den im EP-261C-Handbuch dokumentierten Grössenbefehl `GS !`
- Deutsch/Englisch lokalisierte Dashboard-Karte mit zentral gepflegten Übersetzungstexten
- Kartenlayout im Dashboard-Editor als 1, 2 oder 3 Spalten wählbar; auf schmalen Bildschirmen automatisch gestapelt
- Ausrichtung und Schriftgrösse pro persönlichem Entwurf
- Exemplare, Vorschub, Vorwärts-/Rückwärtsdruck und Schneiden zentral pro Drucker
- Automatische Erkennung von Status, Bereit und Warteschlange am gewählten ESPHome-Gerät
- Bis zu 16.384 UTF-8-Bytes pro Druckauftrag
- Bestehende Daten aus Version 0.1.x bleiben beim Update erhalten

## Voraussetzungen

- Home Assistant 2026.7 oder neuer
- ESPHome 2026.7 oder neuer für neue Firmware-Builds
- Ein ESPHome-Gerät mit der Remote-Konfiguration aus `esphome/thermal-printer.yaml`
- Internetzugriff des ESPHome Device Builders beim Einlesen und Kompilieren, damit Packages und C++-Komponente aus GitHub geladen werden können

## Installation und Einrichtung

Ab Home Assistant 2026.11 erfolgt die Installation über **Einstellungen → Marketplace**. Der Marketplace übernimmt vorhandene HACS-Installationen samt benutzerdefinierten Repositorys. Bei einer neuen Installation das [Repository](https://github.com/anaegeli/HA-ThermalPrinter-Notes) über den Link als Integration hinzufügen und **Thermal Printer Notes** installieren. Die Marketplace-Anmeldung bei GitHub ist für neue benutzerdefinierte Repositorys erforderlich. [Marketplace-Dokumentation](https://www.home-assistant.io/integrations/marketplace/)

Bis Home Assistant 2026.10 lässt sich das Repository in HACS unter **Benutzerdefinierte Repositorys** als Typ **Integration** hinzufügen.

1. Home Assistant neu starten.
2. Unter **Einstellungen → Geräte & Dienste → Integration hinzufügen** nach **Thermal Printer Notes** suchen.
3. Das ESPHome-Druckergerät und das passende Druckermodell auswählen, dann die zentralen Vorgaben bestätigen.

Für jeden weiteren physischen Drucker wird Thermal Printer Notes ein weiteres Mal hinzugefügt. Die Integration erzeugt je Eintrag ein eigenes auswählbares Druckergerät für den Dashboard-Editor. Die ESPHome-Druckaktion wird anhand des ausgewählten Geräts vorgeschlagen; bei abweichender Benennung kann sie manuell angepasst werden.

## Dashboard-Karte

Bei Dashboards im Speichermodus registriert die Integration die Karte automatisch. Im visuellen Dashboard-Editor muss nur Folgendes gewählt werden:

1. **Startdrucker (optional)** – einer der mit Thermal Printer Notes eingerichteten Drucker
2. **Dashboard-Layout** – 1, 2 oder 3 Spalten

Die Karte übernimmt Druckername, Status-Entitäten, Verlaufslimit und Druckvorgaben automatisch. Die entsprechende YAML-Konfiguration ist bewusst kurz:

```yaml
type: custom:thermal-printer-notes-card
device_id: 0123456789abcdef0123456789abcdef
columns: 2
```

Über **Drucker** oben in der Karte lässt sich jederzeit ein anderes eingerichtetes Druckerprofil auswählen. Ein ESP mit einem Drucker entspricht einem Profil. Jeder ESP benötigt einen eigenen `device_name` und einen eigenen Thermal-Printer-Notes-Integrationseintrag in Home Assistant. Beide erscheinen dann im Dropdown.

Beim Wechsel speichert die Karte Änderungen am bisherigen Entwurf und lädt danach Entwurf, Status und Vorgaben des gewählten Druckers. Ist das bisherige Druckerprofil nicht verfügbar, kannst du ungespeicherten Text beim Wechsel in den Editor des neu gewählten Druckers übernehmen und dort speichern. Der persönliche Verlauf ist auf allen Druckern verfügbar. **Erneut drucken** sendet den Eintrag an den aktuell gewählten Drucker. Während laufender Aktionen ist die Auswahl gesperrt. Verspätete Antworten aus dem vorherigen Drucker- oder Benutzerkontext werden verworfen.

`device_id` bleibt der Rückfallwert für Benutzer ohne persönliche Auswahl. Sobald ein Benutzer im Dropdown einen anderen Drucker wählt, wird diese Auswahl serverseitig unter seiner Home-Assistant-Benutzer-ID gespeichert und beim nächsten Öffnen auf jedem Browser wiederhergestellt. Andere Benutzer derselben Karte behalten ihre eigene Auswahl. Ist der persönlich gespeicherte Drucker nicht mehr vorhanden, verwendet die Karte wieder den konfigurierten Startdrucker beziehungsweise den ersten verfügbaren Drucker. Ein ausdrücklich konfigurierter, aber nicht verfügbarer Startdrucker wird weiterhin nicht stillschweigend durch ein anderes Druckziel ersetzt.

Bei einem Dashboard im YAML-Modus muss zusätzlich diese Ressource eingetragen werden:

```yaml
lovelace:
  resources:
    - url: /thermal_printer_notes/thermal-printer-notes-card.js
      type: module
```

## Layouts

- **1 Spalte:** Eingabe, Vorschau und Verlauf untereinander
- **2 Spalten:** Eingabe links; Vorschau und Verlauf rechts
- **3 Spalten:** Eingabe, Vorschau und Verlauf nebeneinander

Status/Bereit/Warteschlange stehen kompakt über dem Arbeitsbereich. Die zentralen Druckvorgaben stehen über die ganze Breite darunter.

## Druckvorschau

Die Vorschau simuliert die vom mitgelieferten ESPHome-Treiber erzeugten Zeilen und nicht das HTML-Aussehen eines Browsers. Sie berücksichtigt den kleinen Benutzer-/Zeitkopf, die effektive Druckbreite von 384 beziehungsweise 576 Punkten, Font A/B, Überschriften, globale Schriftgrösse, Ausrichtung, Listen, Inline-Stile sowie gemischte normale und doppelt breite Zeichen beim Zeilenumbruch.

Die Form einzelner Buchstaben kann leicht vom Druck abweichen, da der Drucker seine interne Bitmap-Schrift verwendet und der Browser eine Monospace-Schrift zeichnet. Zeilenlänge, Position und Grössenverhältnis sind jedoch am Druckerraster ausgerichtet. QR-Codes erscheinen als grössenrichtiger Platzhalter.

## Markdown-Werkzeuge

Text im Eingabefeld markieren und einen Knopf drücken. Die Karte setzt die zum Treiber passende Syntax ein:

- `#`, `##`, `###` für Überschriften
- `**fett**`
- `*unterstrichen*` – der EP-261C-Treiber verwendet einen Stern als Unterstreichung, weil ESC/POS keine portable Kursivdarstellung bietet
- `==breit==` für einzelne Wörter, Bereiche oder vollständig markierte Zeilen; mehrere markierte Zeilen werden einzeln formatiert
- `- `, `1. ` und `- [ ] ` für Listen
- `[Text](https://example.org)` für Links
- `---` für eine Trennlinie
- `QR: https://example.org` für einen QR-Code

## Unterstützte Druckermodelle

| Modell | Papierbreite | Druckpunkte | Normal / klein | ESPHome-Template |
|---|---|---|---|---|
| Cashino EP-261C | 58 mm | 384 | 32 / 42 Zeichen | [thermal-printer.yaml](esphome/thermal-printer.yaml) |
| Cashino EP-382C | 80 mm | 576 | 48 / 64 Zeichen | [thermal-printer.yaml](esphome/thermal-printer.yaml), `printer_model: ep-382c` |

Die Auswahl **Druckermodell** in Home Assistant muss zum ESPHome-Package des Geräts passen. Sie lässt sich später über die Integrationsoptionen ändern. Bestehende Einträge ohne Modellangabe verwenden weiterhin EP-261C. Entwürfe und Verläufe bleiben erhalten.

Für den neuen 80-mm-Drucker gibt es eine [deutsche EP-382C-Anleitung](docs/ep-382c.md) mit Stromversorgung, Pinbelegung, Selbsttest und vollständiger Konfiguration. Beide Modelle verwenden dieselbe Basisdatei; `printer_model` wählt das passende Package. Beide Modelle unterstützen Ethernet und WLAN. Die Unterstützung basiert auf dem Handbuch und Softwareprüfungen; der physische EP-382C-Drucktest steht noch aus.

## ESPHome-Installation

Ab v0.8.0 gibt es eine gemeinsame [thermal-printer.yaml](esphome/thermal-printer.yaml). Alle Geräteeinstellungen stehen in einem gegliederten `substitutions`-Block ganz am Anfang. Der Dashboard-Import übernimmt die vollständige Datei. Für den Wechsel des Druckermodells müssen keine Imports bearbeitet werden.

| Bereich | Einstellungen |
|---|---|
| Gerät | Name, Anzeigename, `printer_model: ep-261c` oder `ep-382c` |
| Netzwerk | `network_type: ethernet` oder `wifi` |
| Adressen | `ip_mode: dhcp` oder `static`, IP, Gateway, Netzmaske und DNS |
| WLAN-Fallback | Hotspot aktivieren, SSID, Passwort; Captive Portal wird mitgeladen |
| Zugang | API-Verschlüsselung und OTA-Passwort als lokale Secrets |
| Oberfläche | Webserver aktivieren, Port, Version, lokale Ressourcen, interne Entitäten |
| Hardware | ESP32-Board, Variante, Framework, Ethernet-Hardware, UART-Pins, Baudrate und optionales DTR |
| Software | Ein gemeinsamer `thermal_printer_ref` für Packages und Treiber |

Die [Einrichtungsanleitung](docs/configuration.md) erklärt jeden Bereich, DHCP/feste IP und die Umstellung bestehender Dateien. Im WLAN-Abschnitt der Basisdatei lassen sich `wifi_ssid` und `wifi_password` wie API-/OTA-Zugangsdaten auf eigene `!secret`-Namen abbilden. Für Ethernet bleiben diese Zeilen auskommentiert; dann werden keine WLAN-Secrets benötigt. Ältere Dateien ohne diese Zuordnungen verwenden weiterhin die bisherigen Secret-Namen. Alle Geräteeinstellungen lassen sich oben in der Basisdatei ändern.

Das allgemeine Template verwendet Ethernet, DHCP und GPIO4/5. Tatsächliche Verdrahtung und vorhandene Einstellungen übernehmen: Bei einer Installation mit GPIO14/13 müssen diese Pins auch in der neuen Datei stehen. Der Board-Standard ist Olimex ESP32-POE-ISO WROOM; andere Boards benötigen passende Board- und Pin-Einstellungen. Die Baudrate wird mit `printer_baud_rate` eingestellt und muss im Drucker identisch konfiguriert sein.

DTR ist standardmässig deaktiviert. Mit `printer_dtr_enabled: "true"` wertet der Treiber `printer_dtr_pin` als Ready/Busy-Eingang aus und passt die Übertragungsmenge an die Baudrate an. `printer_dtr_inverted: "false"` bedeutet HIGH = bereit; `"true"` bedeutet LOW = bereit. Vor dem Anschluss müssen Signalart und Spannung zum 3,3-V-Eingang des ESP32 passen.

### Aufbau der Packages

- `olimex-esp32-poe-iso.yaml`: ESP32, API, OTA, Logger sowie Auswahl von Netzwerk, Adressen und Weboberfläche.
- `network-ethernet.yaml` / `network-wifi.yaml`: nur die gewählte Netzwerkschnittstelle; WLAN enthält bei Bedarf Hotspot und Captive Portal.
- `cashino-ep-261c.yaml` / `cashino-ep-382c.yaml`: Auswahl des Druckermodells.
- `cashino-common.yaml`: gemeinsamer UART, Druckaktionen, Tasten und Status-Entitäten.
- `defaults.yaml`: kompatible Ersatzwerte für ältere Minimal-Konfigurationen. Die Angaben in der lokalen Basisdatei haben Vorrang.

Es gibt nur eine Gerätevorlage: `thermal-printer.yaml`. Für den EP-382C darin `printer_model: ep-382c` setzen. Der frühere separate Template-Einstieg wurde entfernt. Bestehende Drucker-Package-URLs bleiben gültig; die lokale Header-Datei `thermal_printer.h` wird nicht mehr benötigt.

### Update und Prüfung

Releases verwenden seit Dezember 2026 das Format `YYYY.MM.xx`. Die zweistellige Nummer `xx` beginnt jeden Monat bei `01`. Für einen festen Firmware-Stand entspricht der Git-Tag der Versionsnummer mit vorangestelltem `v`, beispielsweise `v2026.12.01`.

Beim ersten Start ab Version 0.11.0 führt Home Assistant die bisherigen Verläufe der eingerichteten Drucker pro Benutzer zusammen und übernimmt die 200 neuesten Einträge.

`node tests/test_printers.js`, `node tests/test_models.js` und `python tests/test_upgrade.py` prüfen Vorschau, Druckerauswahl und Datenkompatibilität. `python tests/test_driver.py` testet den echten Treiber mit einer simulierten UART-Schnittstelle (g++ erforderlich). `python tests/test_esphome.py` validiert alle acht Modell-/Netzwerk-/Adresskombinationen, Hotspot/Webserver, ältere Konfigurationen und ungültige Einstellungen. Die CI prüft ESPHome 2026.7.3 und 2026.11.3 und kompiliert alle acht Varianten mit 2026.11.3. Für einen physischen Drucktest wird ein angeschlossener Drucker benötigt.

## Textgrenze

Seit Version 0.2.0 beträgt die zulässige Quelle **16.384 UTF-8-Bytes** statt 4.096. Das ist eine bewusst konservative Obergrenze für den ESP32-POE-ISO ohne PSRAM. Der Treiber rendert einen Auftrag nur einmal; mehrere Exemplare teilen denselben Druckpuffer. Zusätzlich begrenzen ein 96-KiB-Limit für den gerenderten Auftrag und ein 128-KiB-Limit für die Warteschlange den Heap-Verbrauch.

Die Integration wird in Home Assistant aktualisiert. Für die Druckrückmeldung ab `2026.12.01` muss die ESPHome-Firmware mit dem passenden Package kompiliert und auf den ESP32 übertragen werden. Der ESP32 meldet damit, ob er den Auftrag in die Warteschlange aufgenommen oder abgewiesen hat.

## Datenschutzmodell

Entwürfe und Verläufe werden in Home Assistants internem `.storage`-Bereich gespeichert und nicht als Entitäten veröffentlicht. Alle Kartenaufrufe laufen über die authentifizierte WebSocket-Verbindung. Das Backend verwendet ausschliesslich die Benutzer-ID der Sitzung; die Karte kann keine fremde Benutzer-ID übermitteln.

Entwürfe werden pro Benutzer und Drucker gespeichert. Für den persönlichen Verlauf gilt die Benutzer-ID über alle Drucker hinweg. Löschaktionen in der Karte gelten für diesen gemeinsamen Verlauf. Personen mit direktem Zugriff auf das Dateisystem des Home-Assistant-Hosts oder auf vollständige Backups können auch die Rohdaten vor der Migration administrativ einsehen.

## Druckparameter

Die Integration verwendet mit aktueller Firmware die Aktion `print_markdown_mode` mit diesen Feldern:

```yaml
markdown_content: "# Optionaler Titel\nMarkdown-Inhalt"
print_user: "Name des angemeldeten HA-Benutzers"
print_timestamp: "31.12.2026 23:59"
alignment: left
size: normal
copies: 1
feed_lines: 4
reverse_print: false
cut_mode: partial
```

`cut_mode` kann `full`, `partial` oder `off` sein und wird in den Integrationsoptionen als **Nach dem Druck schneiden** gewählt. Die bisherige Aktion `print_markdown` mit `cut: true/false` bleibt für bestehende Automationen erhalten und verwendet Full Cut beziehungsweise Off. `alignment` kann `left`, `center` oder `right` sein. Für neue Entwürfe kann `size` `small`, `normal` oder `double_size` sein. `small` verwendet den nativen Font B mit 9 × 17 Druckpunkten und 42 Zeichen (EP-261C) beziehungsweise 64 Zeichen (EP-382C) pro Zeile. Der frühere Wert `double_width` bleibt ausschliesslich für bestehende Entwürfe und Verlaufseinträge kompatibel; neue Inhalte verwenden stattdessen `==breit==` gezielt im Markdown.

## Lizenz und Danksagung

Dieses Projekt steht unter der MIT-Lizenz. Die Bedienideen für Mehrzeileneingabe und automatisches Speichern wurden von `faeibson/lovelace-multiline-text-input-card` inspiriert. Strukturideen für eine Home-Assistant-/HACS-Drucker-Integration wurden anhand von `cognitivegears/ha-escpos-thermal-printer` geprüft. Details stehen in [NOTICE](NOTICE).
