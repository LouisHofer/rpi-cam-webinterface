# Multimeter Web App

## Abstract

Diese Webapplikation liest die Anzeige eines Fluke-177-Multimeters aus einem Kamerabild aus. Der Raspberry Pi streamt nur das Kamerabild als MJPEG und nimmt einfache Steuerbefehle wie FPS-Aenderungen entgegen. Die rechenintensive 7-Segment-Erkennung laeuft auf einem leistungsfaehigeren Server-Computer lokal oder in Docker; der React-Client laeuft im Webbrowser.

## Screenshot Client

![Client Screenshot](docs/client-screenshot.svg)

> Fuer die finale Abgabe sollte diese Platzhaltergrafik durch einen echten Screenshot des laufenden Clients ersetzt werden.

## Funktionsweise

Der Raspberry Pi ist nur die Kamera-Station. Auf ihm laeuft `CAM_live_raspberry.py`, ein kleiner Flask-Server, der den stabilisierten Kamerastream unter `/stream` bereitstellt und z.B. ueber `/set_fps` die Bildrate auf 1 bis 5 FPS setzen kann. Die 7-Segment-Erkennung laeuft nicht auf dem Raspberry Pi, weil dieser dafuer zu langsam ist. Stattdessen laeuft `server/backend.py` auf dem Server-Computer, entweder lokal oder als Docker-Container. Dieser Server liest den Stream vom Raspberry Pi, speichert das aktuelle Bild im Speicher und prueft an kalibrierten Pixelpositionen, welche LCD-Segmente dunkel sind. Der Browser-Client zeigt Stream, Messwert und Bedienelemente an.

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
│   ├── raspberry_simulator.py
│   ├── Fluke177.json
│   ├── requirements.txt
│   └── Dockerfile
├── client/                 # React-JavaScript-Client mit Vite
│   ├── src/
│   ├── package.json
│   └── Dockerfile
├── docker-compose.yml
├── start.bat
└── README.md

```

## Serverseitige API

| Endpoint | Methode | Zweck |
|---|---:|---|
| `/api/health` | GET | Prueft, ob der Server laeuft und gibt Kalibrierstatus/FPS zurueck. |
| `/api/state` | GET | Liefert aktuellen Messwert, Threshold, FPS und Kalibrierstatus. |
| `/stream` | GET | Proxy fuer den Raspberry-Pi-Kamerastream an den Client. |
| `/api/frame` | GET | Liefert ein einzelnes JPEG-Bild fuer die Kalibrierung. |
| `/api/config` | GET | Gibt die aktuelle Kalibrierkonfiguration zurueck. |
| `/api/config` | POST | Speichert neue Segmentpositionen in `Fluke177.json`. |
| `/api/threshold` | GET | Gibt den aktuellen Schwellwert fuer die Segmenterkennung zurueck. |
| `/api/threshold` | POST | Setzt den Schwellwert fuer dunkle/helle Segmente. |
| `/api/recognize` | POST | Fuehrt eine Erkennung auf dem aktuellen Frame aus. |
| `/api/fps` | POST | Leitet eine FPS-Aenderung an den Raspberry-Pi-Kameraserver weiter. |

## Source Code

Der Raspberry Pi verwendet `CAM_live_raspberry.py` ausserhalb des `APP`-Ordners. Dieses Script greift auf die Kamera zu, stabilisiert das Bild und stellt einen einfachen MJPEG-Stream bereit.

Der Erkennungsserver befindet sich in `server/backend.py`. Er laeuft auf dem Server-Computer, nicht zwingend auf dem Raspberry Pi. Er startet zwei Hintergrund-Threads: Einer liest fortlaufend den MJPEG-Stream vom Raspberry Pi, der andere wandelt das letzte Bild in Graustufen um und erkennt daraus den Messwert. Die Kalibrierung wird in `server/Fluke177.json` gespeichert. Mit `server/raspberry_simulator.py` kann der Raspberry-Pi-Stream lokal aus `test.mp4` simuliert werden.

Der Client befindet sich in `client/` und ist eine React-JavaScript-App mit Vite. Er zeigt den Live-Stream, den aktuellen Messwert, den berechneten Dezimalwert und Bedienelemente fuer Threshold, FPS und Kalibration. Der Kalibrationsmodus fuehrt wie `CAM_setup.py` durch 4 Digits mit je 7 Segmenten, ein Minuszeichen und 3 Dezimalpunkte. Die Punkte werden als `Fluke177.json` lokal ueber die Server-API auf dem Server-Computer gespeichert und koennen wieder geladen werden. Zusaetzlich kann eine JSON-Datei im Browser geladen oder als `Fluke177.json` heruntergeladen werden. Im Entwicklungsmodus leitet Vite API-Anfragen an den lokalen Erkennungsserver weiter; im Docker-Betrieb uebernimmt Nginx das Proxying.

## Inbetriebnahme

### Lokal unter Windows

```powershell
cd "C:\Users\louis.hofer\Nextcloud\Python Projekte\Kamera\APP"

py -3.11 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r .\server\requirements.txt

cd .\client
npm install
cd ..

.\start.bat
#zum stopen 
.\stop.bat 
```

Danach ist der Client unter `http://localhost:3000` erreichbar, der lokale Erkennungsserver unter `http://localhost:5000`. Der Raspberry Pi muss separat den Kamerastream unter Port `8080` bereitstellen.

### Lokaler Kamerasimulator

In einem separaten Terminal:

```powershell
cd "C:\Users\louis.hofer\Nextcloud\Python Projekte\Kamera\APP"
.\venv\Scripts\Activate.ps1
cd .\server
python .\raspberry_simulator.py --video ..\test.mp4
```

### Docker auf dem Server-Computer

```bash
cd APP
docker compose up --build
```

Der Client ist danach unter `http://localhost:3000` verfuegbar. Auch im Docker-Betrieb laeuft die Erkennung auf dem Server-Computer; der Raspberry Pi liefert nur den Kamerastream.

### Raspberry Pi Kamerastream

Auf dem Raspberry Pi muss nur der Kamerastream auf Port `8080` laufen. Wenn DietPi systemweite `pip`-Installationen blockiert, kann das Script weiterhin ohne Waitress laufen. Fuer Waitress nutze eine venv:

```bash
cd /root/Documents/CAM_readIN
python3 -m venv .venv
. .venv/bin/activate
python -m pip install waitress opencv-python numpy flask
python CAM_live_raspberry.py
```

Auf dem Server-Computer werden die Raspberry-Pi-URLs fuer `backend.py` gesetzt:

```bash
export CAMERA_STREAM_URL=http://dietpi.local:8080/stream
export CAMERA_FPS_URL=http://dietpi.local:8080/stream
cd APP/server
python backend.py
```
### Kamerascript auf den Raspberry kopieren

Aus dem Projektordner `Kamera`:

```powershell
scp ".\APP\server\CAM_live_raspberry.py" root@dietpi.local:/root/Documents/CAM_readIN/CAM_live_raspberry.py
```

Aus dem Ordner `Kamera\APP`:

```powershell
scp ".\server\CAM_live_raspberry.py" root@dietpi.local:/root/Documents/CAM_readIN/CAM_live_raspberry.py
```
