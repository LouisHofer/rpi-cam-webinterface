# Multimeter Web App

## Abstract

Diese Webapplikation liest die Anzeige eines Fluke-177-Multimeters aus einem Kamerabild aus. Der Raspberry Pi streamt nur das Kamerabild als MJPEG und nimmt einfache Steuerbefehle wie FPS-Änderungen entgegen. Die rechenintensive 7-Segment-Erkennung läuft auf einem leistungsfähigeren Server-Computer lokal oder in Docker; der React-Client läuft im Webbrowser.

## Screenshot Client

![Client Screenshot](APP/docs/client-screenshot.png)

## Funktionsweise

Der Raspberry Pi ist nur die Kamera-Station. Auf ihm läuft `CAM_live_raspberry.py`, ein kleiner Flask-Server, der den stabilisierten Kamerastream unter `/stream` bereitstellt und z.B. über `/set_fps` die Bildrate auf 1 bis 5 FPS setzen kann. Die 7-Segment-Erkennung läuft nicht auf dem Raspberry Pi, weil dieser dafür zu langsam ist. Stattdessen läuft `server/backend.py` auf dem Server-Computer, entweder lokal oder als Docker-Container. Dieser Server liest den Stream vom Raspberry Pi, speichert das aktuelle Bild im Speicher und prüft an kalibrierten Pixelpositionen, welche LCD-Segmente dunkel sind. Der Browser-Client zeigt Stream, Messwert und Bedienelemente an.

```mermaid
flowchart LR
    Camera[Kamera] --> Pi[Raspberry Pi: CAM_live_raspberry.py]
    Pi -->|MJPEG /stream| Server[Server-PC oder Docker: backend.py]
    Server -->|/stream Proxy| Client[Browser: React Client]
    Client -->|REST API| Server
    Server -->|/set_fps| Pi
    Server -->|liest/schreibt| Config[Fluke177.json]
```

## Projektstruktur

```text
APP/
├── server/                 # Flask-Server, Bildverarbeitung, API
│   ├── backend.py
│   ├── CAM_live_raspberry.py
│   ├── Fluke177.json
│   ├── requirements.txt
│   └── Dockerfile
├── client/                 # React-JavaScript-Client mit Vite
│   ├── src/
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml
├── start.bat
├── stop.bat
├── start.sh
├── stop.sh
└── README.md

```

## Serverseitige API

| Endpoint | Methode | Zweck |
|---|---:|---|
| `/api/health` | GET | Prüft, ob der Server läuft und gibt Kalibrierstatus/FPS zurück. |
| `/api/state` | GET | Liefert aktuellen Messwert, Threshold, FPS und Kalibrierstatus. |
| `/stream` | GET | Proxy für den Raspberry-Pi-Kamerastream an den Client. |
| `/api/frame` | GET | Liefert ein einzelnes JPEG-Bild für die Kalibrierung. |
| `/api/config` | GET | Gibt die aktuelle Kalibrierkonfiguration zurück. |
| `/api/config` | POST | Speichert neue Segmentpositionen in `Fluke177.json`. |
| `/api/threshold` | GET | Gibt den aktuellen Schwellwert für die Segmenterkennung zurück. |
| `/api/threshold` | POST | Setzt den Schwellwert für dunkle/helle Segmente. |
| `/api/recognize` | POST | Führt eine Erkennung auf dem aktuellen Frame aus. |
| `/api/fps` | POST | Leitet eine FPS-Änderung an den Raspberry-Pi-Kameraserver weiter. |

## Source Code

Der Raspberry Pi verwendet das Kamerascript `APP/server/CAM_live_raspberry.py`. Diese Datei liegt im Projekt im Server-Ordner und wird auf den Raspberry Pi kopiert, z.B. nach `/root/Documents/CAM_readIN/CAM_live_raspberry.py`. Dort greift das Script auf die Kamera zu, stabilisiert das Bild und stellt einen einfachen MJPEG-Stream bereit.

Der Erkennungsserver befindet sich in `server/backend.py`. Er läuft auf dem Server-Computer, nicht zwingend auf dem Raspberry Pi. Er startet zwei Hintergrund-Threads: Einer liest fortlaufend den MJPEG-Stream vom Raspberry Pi, der andere wandelt das letzte Bild in Graustufen um und erkennt daraus den Messwert. Die Kalibrierung wird in `server/Fluke177.json` gespeichert.

Der Client befindet sich in `client/` und ist eine React-JavaScript-App mit Vite. Er zeigt den Live-Stream, den aktuellen Messwert, den berechneten Dezimalwert und Bedienelemente für Threshold, FPS und Kalibration. Der Kalibrationsmodus führt durch 4 Digits mit je 7 Segmenten, ein Minuszeichen und 3 Dezimalpunkte. Die Punkte werden als `Fluke177.json` lokal über die Server-API auf dem Server-Computer gespeichert und können wieder geladen werden. Zusätzlich kann eine JSON-Datei im Browser geladen oder als `Fluke177.json` heruntergeladen werden.

## Inbetriebnahme und Bedienung

Die Anwendung besteht aus drei laufenden Teilen:

| Teil | Wo läuft es? | Aufgabe | URL/Port |
|---|---|---|---|
| Raspberry-Kamerastream | Raspberry Pi / DietPi | Liest die Kamera, stabilisiert das Bild und stellt MJPEG/JPEG bereit. | `http://<raspberry>:8080/stream` |
| Backend | Server-Computer | Holt den Kamerastream, erkennt die 7-Segment-Anzeige und stellt die API bereit. | `http://localhost:5000` |
| Frontend | Server-Computer / Browser | React-Oberfläche für Livebild, Messwert, FPS, Threshold und Kalibrierung. | `http://localhost:3000` |

Die Startskripte starten diese drei Teile in dieser Reihenfolge:

1. Per SSH auf dem Raspberry Pi `CAM_live_raspberry.py` starten.
2. Lokal das Flask-Backend `APP/server/backend.py` mit den passenden Kamera-URLs starten.
3. Lokal den React/Vite-Client aus `APP/client` starten.

Die Stoppskripte beenden Frontend, Backend, die lokale SSH-Sitzung und fordern auf dem Raspberry Pi per `pkill` das Stoppen von `CAM_live_raspberry.py` an. 

### Voraussetzungen

Auf dem Server-Computer:

- Python 3.11 oder kompatibel
- Node.js und npm
- SSH-Zugriff auf den Raspberry Pi (dietpi darauf installiert), standardmäßig als `root@dietpi.local` (dietpi als user angelegt)
- Netzwerkzugriff auf den Raspberry Pi Port `8080`

Auf dem Raspberry Pi:

- `CAM_live_raspberry.py` liegt standardmäßig unter `/root/Documents/CAM_readIN/CAM_live_raspberry.py`
- Für den Flask-Kameraserver müssen `flask` und `waitress` installiert sein.
- Für Bildverarbeitung und Kamera müssen `opencv-python`, `numpy` und `pypylon` installiert sein.
- Basler Pylon Runtime/SDK ist installiert, damit die Basler-Kamera über `pypylon` gefunden wird
- Auf DietPi ist bei Installation ins System-Python normalerweise `--break-system-packages` nötig:

```bash
python3 -m pip install --break-system-packages flask waitress
python3 -m pip install --break-system-packages opencv-python numpy pypylon
```

- SSH ist erreichbar

Die Standardwerte der Startskripte sind:

| Variable | Standard | Bedeutung |
|---|---|---|
| `RASPBERRY_HOST` | `dietpi.local` | Hostname, der auf die Raspberry-Pi-IP aufgelöst wird. |
| `RASPBERRY_SSH_USER` | `root` | SSH-Benutzer für den Raspberry Pi. |
| `RASPBERRY_SCRIPT_DIR` | `Documents/CAM_readIN` | Arbeitsordner auf dem Raspberry Pi. |
| `RASPBERRY_SCRIPT` | `CAM_live_raspberry.py` | Kamerascript auf dem Raspberry Pi. |
| `START_RASPBERRY` | `1` | Startet den Raspberry-Kamerastream mit. Bei `0` wird nur lokal Backend/Frontend gestartet. |
| `CONFIGURE_WINDOWS_ETHERNET` | `1` | Nur Windows: setzt beim Start den lokalen Ethernet-Adapter statisch und beim Stop wieder auf DHCP. |
| `WINDOWS_ETHERNET_IP` | `192.168.20.85` | Nur Windows: statische IPv4-Adresse des Laptops/Computers am direkten Ethernet-Kabel. |
| `WINDOWS_ETHERNET_PREFIX` | `24` | Nur Windows: Netzmaske als Prefix, entspricht `255.255.255.0`. |
| `WINDOWS_ETHERNET_ALIAS` | leer | Nur Windows: optionaler Adaptername, z.B. `Ethernet`. Leer bedeutet: aktiven Ethernet-Adapter automatisch suchen. |
| `CONFIGURE_LINUX_ETHERNET` | `1` | Nur Linux: setzt beim Start den lokalen Ethernet-Adapter statisch und beim Stop wieder auf DHCP/Auto. |
| `LINUX_ETHERNET_IP` | `192.168.20.85` | Nur Linux: statische IPv4-Adresse des Laptops/Computers am direkten Ethernet-Kabel. |
| `LINUX_ETHERNET_PREFIX` | `24` | Nur Linux: Netzmaske als Prefix, entspricht `255.255.255.0`. |
| `LINUX_ETHERNET_IFACE` | leer | Nur Linux: optionaler Interface-Name, z.B. `enp3s0` oder `eth0`. Leer bedeutet: Ethernet-Interface automatisch suchen. |

### Lokaler Start unter Windows

```powershell
cd "C:\Users\...\...\APP"

py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r .\server\requirements.txt

cd .\client
npm install
cd ..
```

Starten:

```powershell
.\start.bat
```

Wenn die Windows-Ethernet-Konfiguration aktiv ist, fragt `start.bat` automatisch per Windows-UAC nach Administratorrechten. Diese Rechte werden nur für das Setzen der Ethernet-Adresse benötigt. Wenn die Abfrage abgelehnt wird, wird die Netzwerkkonfiguration übersprungen und Backend/Frontend/Raspberry-Start laufen trotzdem weiter.

```powershell
cd "C:\Users\louis.hofer\Nextcloud\Python Projekte\Kamera\APP"
.\start.bat
```

Stoppen:

```powershell
cd App
.\stop.bat
```

`start.bat` löst `dietpi.local` automatisch zu einer IPv4-Adresse auf und nutzt diese Adresse für SSH, Backend und Frontend. Wenn mehrere IPv4-Adressen gefunden werden, bevorzugt das Skript eine Link-Local-Adresse aus dem Bereich `169.254.x.x`. Diese Adresse ist typisch für eine direkte Ethernet-Verbindung ohne DHCP-Server und kann vom Raspberry-Pi-Kameraserver/Flask beim Start angezeigt werden. Es öffnet drei separate Windows-Terminalfenster:

- `Raspberry Camera`: SSH-Sitzung zum Raspberry Pi und Start von `CAM_live_raspberry.py`
- `Backend`: Flask-Server auf Port `5000`
- `Frontend`: Vite-Entwicklungsserver auf Port `3000`

Zusätzlich setzt `start.bat` standardmäßig den lokalen Windows-Ethernet-Adapter von DHCP/Automatik auf statisch:

```text
Windows Ethernet IP: 192.168.20.85
Netzmaske:           255.255.255.0
Gateway:             keines
```

Das ist für den Direktbetrieb gedacht: Raspberry Pi per Ethernet-Kabel direkt an Laptop oder Computer, ohne Router und ohne Internet. Der Raspberry Pi muss dann im selben Netz erreichbar sein.

Das Ändern der Windows-Netzwerkkonfiguration braucht Administratorrechte. Wenn die UAC-Abfrage abgelehnt wird oder `Set-NetIPInterface : Zugriff verweigert` erscheint, wird die Netzwerkkonfiguration übersprungen. Falls der Ethernet-Adapter nicht automatisch erkannt wird, kann in `APP/start.bat` und `APP/stop.bat` `WINDOWS_ETHERNET_ALIAS` auf den Windows-Adaptername gesetzt werden, z.B.:

```bat
set WINDOWS_ETHERNET_ALIAS=Ethernet
```

Nach dem Start sind diese URLs wichtig:

| Dienst | URL |
|---|---|
| Raspberry-Stream | `http://<raspberry-ip>:8080/stream` |
| Backend | `http://localhost:5000` |
| Frontend | `http://localhost:3000` |

`stop.bat` beendet Prozesse auf den Ports `3000` und `5000`, schließt die lokalen Startfenster, beendet die lokale SSH-Sitzung und sendet an den Raspberry Pi:

```bash
pkill -f CAM_live_raspberry.py
```

Danach setzt `stop.bat` den Windows-Ethernet-Adapter wieder auf DHCP und automatische DNS-Server zurück. Auch dafür fragt `stop.bat` automatisch per Windows-UAC nach Administratorrechten. Wenn die Abfrage abgelehnt wird, wird der DHCP-Reset übersprungen und muss bei Bedarf manuell erledigt werden. Wenn die Netzwerkkonfiguration nicht automatisch geändert werden soll, kann in beiden Batch-Dateien gesetzt werden:

```bat
set CONFIGURE_WINDOWS_ETHERNET=0
```

### Lokaler Start unter Linux

```bash
cd /pfad/zum/Projekt/Kamera/APP

python3 -m venv venv
. venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r ./server/requirements.txt

cd ./client
npm install
cd ..
```

Vor dem ersten Start die Shell-Skripte ausführbar machen:

```bash
chmod +x start.sh stop.sh
```

Starten:

```bash
./start.sh
```

Stoppen:

```bash
./stop.sh
```

`start.sh` macht dasselbe wie `start.bat`, aber Linux-typisch im Hintergrund:

- legt `APP/.run/` an
- setzt standardmäßig den lokalen Linux-Ethernet-Adapter auf `192.168.20.85/24`
- startet optional die Raspberry-Kamera per SSH
- startet das Backend mit `CAMERA_STREAM_URL` und `CAMERA_FPS_URL`
- startet das Frontend mit `VITE_STREAM_URL` und `VITE_FRAME_URL`
- schreibt Prozess-IDs nach `APP/.run/*.pid`
- schreibt Logs nach `APP/.run/*.log`

Der Linux-Direktbetrieb ist wie unter Windows gedacht: Raspberry Pi per Ethernet-Kabel direkt an Laptop oder Computer, ohne Router und ohne Internet. Der Linux-Rechner nutzt standardmäßig `192.168.20.85`

Auch `start.sh` versucht `dietpi.local` zu einer IPv4-Adresse aufzulösen. Wenn dabei eine Link-Local-Adresse aus dem Bereich `169.254.x.x` gefunden wird, wird diese bevorzugt. Das ist nützlich, wenn der Raspberry Pi bei direkter Ethernet-Verbindung ohne DHCP eine solche Adresse nutzt und der Kameraserver/Flask diese Adresse beim Start anzeigt.

Für die Änderung der Netzwerkkonfiguration braucht `start.sh` Root-Rechte. Das Skript ruft dafür `sudo` auf. Falls das falsche Ethernet-Interface erkannt wird, den Interface-Namen explizit setzen:

```bash
LINUX_ETHERNET_IFACE=enp3s0 ./start.sh
```

Wenn `dietpi.local` bei direkter Ethernet-Verbindung nicht aufgelöst wird, die Raspberry-Adresse direkt setzen:

```bash
RASPBERRY_HOST=192.168.20.86 ./start.sh
```

Wichtige Logdateien:

| Datei | Inhalt |
|---|---|
| `APP/.run/raspberry.log` | SSH/Kamerascript-Ausgabe vom Raspberry-Start |
| `APP/.run/backend.log` | Ausgabe von `server/backend.py` |
| `APP/.run/frontend.log` | Ausgabe von `npm run dev` |

`stop.sh` liest zuerst die PID-Dateien aus `APP/.run/` und beendet diese Prozesse. Zusätzlich beendet es Prozesse auf den Ports `3000` und `5000`, falls noch etwas läuft. Danach wird die lokale SSH-Sitzung beendet und auf dem Raspberry Pi `pkill -f CAM_live_raspberry.py` ausgeführt.

Danach setzt `stop.sh` den Linux-Ethernet-Adapter wieder auf DHCP/Auto zurück. Wenn NetworkManager (`nmcli`) vorhanden ist, wird das aktive Verbindungsprofil von `manual` zurück auf `auto` gesetzt. Ohne NetworkManager nutzt das Skript `ip` und danach, falls vorhanden, `dhclient` oder `networkctl renew`.

Wenn die Linux-Netzwerkkonfiguration nicht automatisch geändert werden soll:

```bash
CONFIGURE_LINUX_ETHERNET=0 ./start.sh
CONFIGURE_LINUX_ETHERNET=0 ./stop.sh
```

Wenn der Raspberry-Kamerastream bereits separat läuft, kann der automatische SSH-Start deaktiviert werden:

```bash
START_RASPBERRY=0 ./start.sh
```

Wenn der Raspberry Pi nicht über `dietpi.local` erreichbar ist:

```bash
RASPBERRY_HOST=192.168.20.86 ./start.sh
```

Wenn ein anderer SSH-Benutzer verwendet wird:

```bash
RASPBERRY_SSH_USER=dietpi ./start.sh
```

### Docker auf dem Server-Computer

```bash
cd APP
docker compose up --build
```

Der Client ist danach unter `http://localhost:3000` verfügbar. Auch im Docker-Betrieb läuft die Erkennung auf dem Server-Computer; der Raspberry Pi liefert nur den Kamerastream.

Docker stoppen:

```bash
docker compose down
```

Docker startet nur Backend und Frontend als Container. Der Raspberry-Pi-Kamerastream muss separat laufen oder über einen eigenen Dienst gestartet werden. Weitere Details stehen in `DOCKER.md`.

### Raspberry Pi Kamerastream

Auf dem Raspberry Pi muss nur der Kamerastream auf Port `8080` laufen. Das Script dafür liegt im Projekt unter `APP/server/CAM_live_raspberry.py`.

Kamerascript aus dem Projektordner `APP` auf den Raspberry Pi kopieren:

```powershell
scp ".\server\CAM_live_raspberry.py" root@dietpi.local:/root/Documents/CAM_readIN/CAM_live_raspberry.py
```

Unter Linux oder macOS ist der Befehl entsprechend:

```bash
scp ./server/CAM_live_raspberry.py root@dietpi.local:/root/Documents/CAM_readIN/CAM_live_raspberry.py
```

Für die Basler-Kamera muss auf dem Raspberry Pi zusätzlich die Basler Pylon Runtime/SDK installiert sein. `pypylon` ist nur die Python-Anbindung; ohne die Pylon-Systeminstallation kann die Kamera nicht über die Basler-Schnittstelle geöffnet werden.

Empfohlene Variante mit virtueller Umgebung:

```bash
cd /root/Documents/CAM_readIN
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install flask waitress opencv-python numpy pypylon
python CAM_live_raspberry.py
```

Auf DietPi kann eine systemweite Installation durch die Python-Umgebung blockiert werden. Wenn bewusst ohne venv direkt ins System-Python installiert werden soll, wird `--break-system-packages` benötigt:

```bash
cd /root/Documents/CAM_readIN
python3 -m pip install --break-system-packages flask waitress opencv-python numpy pypylon
python3 CAM_live_raspberry.py
```

Die venv-Variante ist sauberer. Die `--break-system-packages`-Variante verändert die System-Python-Installation von DietPi und sollte nur verwendet werden, wenn das auf diesem Raspberry Pi gewollt ist.

