# Weissman-Tester

Misst den **Weissman-Score** verschiedener Kompressionsverfahren, wie in der HBO-Serie „Silicon Valley“. Ein Spassprojekt.

> **Dieses Projekt ist vibe-codet.** Der gesamte Code wurde von der KI Claudet (Anthropic) geschrieben. M0nkeynaut hat die Anforderungen formuliert, die Ergebnisse ausprobiert und über die nächsten Schritte entschieden.

## Was das Tool macht

Man zieht eine Datei in die Weboberfläche oder wählt eine der Testdaten. Das Tool packt die Datei mit allen verfügbaren Verfahren:

| Verfahren | Stufen | Hinweis |
| --- | --- | --- |
| gzip | 1, 6, 9 | gzip -6 ist die Referenz |
| bzip2 | 9 | |
| xz (LZMA) | 6, 9e | |
| zstd | 3, 19 | ab Python 3.14 eingebaut |
| brotli | 5, 11 | nur wenn das Paket `brotli` installiert ist |

Für jedes Verfahren misst das Tool die Grösse und die Zeit für Packen und Entpacken. Es prüft auch, ob beim Entpacken wieder genau das Original herauskommt. Daraus berechnet es den Weissman-Score und zeigt die Rangliste als Balkendiagramm.

Die Oberfläche erinnert an das Finale des Start-up-Wettbewerbs aus der Serie: Der Score des Siegers erscheint gross auf einer Leinwand, darunter steht die Rangliste. Ab 5.2 fliegt Konfetti.

Zum Vergleich sind zwei Werte aus der Serie eingezeichnet: **2.89** (Hooli Nucleus, in der Serie die „theoretische Grenze“) und **5.2** (Pied Piper mit „Middle-out“).

### Die Formel

```
W = α · (r / r̄) · (log T̄ / log T)
```

- **r**: Kompressionsrate (Originalgrösse geteilt durch gepackte Grösse)
- **T**: Zeit zum Packen in Mikrosekunden
- **r̄, T̄**: dieselben Werte für die Referenz gzip -6
- **α**: 1, die Referenz bekommt also genau 1.00

Die Formel haben Tsachy Weissman und Vinith Misra (Stanford) für die Serie entworfen. Sie belohnt Verfahren, die stark **und** schnell packen.

### Wie gemessen wird

- Kleine Dateien werden mehrmals gepackt, bis mindestens 0.25 Sekunden gemessen sind. Gezählt wird der Durchschnitt pro Durchlauf.
- Zeiten unter 10 µs werden auf 10 µs angehoben, damit `log T` nicht gegen null geht und der Score explodiert.
- Ab 64 MB überspringt das Tool die sehr langsamen Verfahren (xz -9e, zstd -19, brotli -11).
- Es läuft immer nur ein Test gleichzeitig, damit sich die Messungen nicht gegenseitig stören.

### Grenzen des Scores

Der Weissman-Score ist ein Gag aus einer Fernsehserie, kein echter Massstab:

- Das Ergebnis hängt von der Zeiteinheit ab. Mit Millisekunden statt Mikrosekunden kämen andere Werte heraus.
- Die Entpackzeit und der Speicherbedarf zählen nicht.
- Daten mit vielen Wiederholungen (Testdaten „Nur Nullen“) ergeben absurde Werte über 100.

Echte Vergleiche nutzen Rate und Geschwindigkeit (MB/s) getrennt, zum Beispiel mit lzbench und dem Silesia-Korpus.

## Starten

Das Tool besteht aus einem Python-Skript ohne Zusatzpakete (brotli ist freiwillig). Die Weboberfläche läuft lokal und lädt nichts aus dem Internet. Dateien verlassen den Rechner nicht.

```
python weissman.py
```

Danach öffnet sich der Browser mit `http://127.0.0.1:8752/`. Beenden mit Strg+C.

Mit `?test=text`, `?test=log`, `?test=random` oder `?test=zeros` hinter der Adresse startet der Test mit den passenden Testdaten sofort, zum Beispiel `http://127.0.0.1:8752/?test=zeros`.

Ohne Browser direkt im Terminal:

```
python weissman.py datei1.pdf datei2.log
```

Weitere Optionen:

| Option | Wirkung |
| --- | --- |
| `--port 9000` | andere Portnummer |
| `--host 0.0.0.0` | im Netz erreichbar statt nur auf diesem Rechner |
| `--kein-browser` | Browser nicht automatisch öffnen |

### Windows

1. Python 3.14 von [python.org](https://www.python.org/downloads/) installieren (Häkchen bei „Add python.exe to PATH“). Mit Python 3.12 oder 3.13 läuft das Tool auch, dann fehlt zstd.
2. Optional für brotli: `pip install brotli`
3. Im Ordner des Tools: `python weissman.py`

### Linux (Arch-basiert, z. B. CachyOS)

```
sudo pacman -S python python-brotli   # python-brotli ist optional
python weissman.py
```

### Proxmox (LXC)

Für ein Spassprojekt eigentlich unnötig. Wer es trotzdem im Netz haben will, nimmt einen kleinen LXC-Container (Debian 13 oder Arch, 1 Kern, 512 MB RAM), keine VM:

```
apt install python3 python3-brotli    # Debian; zstd gibt es erst ab Python 3.14
python3 weissman.py --host 0.0.0.0 --kein-browser
```

Dann ist die Oberfläche unter `http://<IP des Containers>:8752/` erreichbar. Es gibt keine Anmeldung, also nur im eigenen Netz betreiben. Für den Autostart eine systemd-Unit mit dieser Zeile als `ExecStart` anlegen.

**Achtung:** Die Messungen hängen stark von der CPU ab. Werte aus dem Container sind nicht mit Werten vom Laptop vergleichbar.

## Dateien

| Datei | Inhalt |
| --- | --- |
| `weissman.py` | Messung, Formel, Testdaten, Webserver und Terminal-Ausgabe |
| `static/index.html` | Weboberfläche (HTML, CSS und JavaScript in einer Datei) |

## Hinweis

Inoffizielles Fan-Projekt ohne Verbindung zu HBO oder der Serie „Silicon Valley“. Es verwendet keine Logos oder Bilder aus der Serie.

## Mitwirkende

- [M0nkeynaut](https://github.com/M0nkeynaut)
- Claudet (Anthropic, [claude.ai](https://claude.ai))
