# Multimeter Web App 

A **full-stack web application** for reading digital multimeter LCD displays via computer vision and pixel-based 7-segment LCD recognition.

```
Web UI (React)
    ↓
REST API (Flask)
    ↓
Camera Stream (Raspberry Pi)
```

---

## Features

✅ **Live MJPEG Stream** - Real-time video from Raspberry Pi camera  
✅ **Interactive Calibration** - Click-to-mark segment positions on live stream  
✅ **7-Segment LCD Recognition** - Pixel-based digit reading (no OCR/Tesseract needed)  
✅ **Threshold Tuning** - Fine-tune pixel intensity detection  
✅ **FPS Control** - Adjust camera framerate via API  
✅ **Persistent Config** - Save/load calibration as JSON  
✅ **Docker Support** - Run with one command  
✅ **Dark UI** - Beautiful, responsive design  

---

## Architecture

| Layer | Tech | Port |
|-------|------|------|
| **Frontend** | React + TypeScript + Vite | 3000 |
| **Backend** | Flask + Python | 5000 |
| **Camera** | Raspberry Pi (CAM_live_raspberry.py) | 8080 |
| **Database** | JSON config file | - |

---

## Quick Start

### Option 1: Docker (Recommended)

```bash
cd Kamera/APP
docker-compose up
```

Open `http://localhost:3000`

**See [DOCKER.md](./DOCKER.md) for full Docker guide**

---

### Option 2: Local Development

#### Prerequisites
- Python 3.10+
- Node.js 18+
- RPi with CAM_live_raspberry.py running on :8080

#### Backend how to get ready 
```bash
cd App 
python -m venv venv 
.\venv\Scripts\Activate.ps1 #manchmal: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
pip install -r requirements.txt #fals fehler Ctrl + Shift + P Python: Select Interpreter
#start CAM_live_raspberry.py on raspberry ssh username@ip #enter password 
#go to location on raspberrry python CAM_live_raspberry.py
# or start simulator video with: python .\raspberry_simulator.py --video test.mp4 
#in a new terminal: 
.\venv\Scripts\Activate.ps1
python backend.py #or python app.py for simple app version

```

#### Frontend how to get ready 
```bash
#install npm from net installer
cd .\APP\frontend\
npm install
npm run dev
```

---

## Workflow how to start app 
#start CAM_live_raspberry.py on raspberry ssh username@ip #enter password 
#go to location on raspberrry python CAM_live_raspberry.py
# or start simulator video with: 
#.\venv\Scripts\Activate.ps1 
#python .\raspberry_simulator.py --video test.mp4 #to start endless simulating loop
#in a new terminal:
1. **Start App** with cd App 
.\start.bat  → Open `http://localhost:3000`
2. **Click "Calibrate Segments"** → Overlay canvas appears
3. **Click on LCD segments** → Mark positions for a-g (7-segment LCD digits)
4. **Auto-advances** → After digit 1, moves to digit 2, etc.
5. **Save** → Config saved to `calibration_config.json`
6. **Tune Threshold** → Adjust slider until reading is stable
7. **Done!** → Reading updates in real-time

---

## Project Structure

```
Kamera/APP/
├── README.md                    ← You are here
├── SETUP_GUIDE.md              ← Local dev instructions
├── DOCKER.md                   ← Docker instructions
├── start.sh / start.bat        ← Quick start scripts
│
├── backend.py                  ← Flask REST API
├── requirements.txt            ← Python dependencies
├── docker-compose.yml          ← Docker orchestration
├── Dockerfile.backend          ← Backend image
├── .dockerignore
├── .env.example                ← Environment variables template
│
├── frontend/                   ← React TypeScript app
│   ├── package.json
│   ├── vite.config.ts
│   ├── Dockerfile              ← Frontend image
│   ├── nginx.conf              ← Nginx reverse proxy config
│   ├── src/
│   │   ├── App.tsx             ← Main component
│   │   ├── App.css
│   │   ├── main.tsx
│   │   ├── components/
│   │   │   ├── LiveStream.tsx
│   │   │   ├── ReadingDisplay.tsx
│   │   │   ├── ThresholdSlider.tsx
│   │   │   ├── FpsControl.tsx
│   │   │   └── CalibrationPanel.tsx ← Click to calibrate
│   │   └── store/
│   │       └── useStore.ts     ← Zustand state management
│   └── index.html
│
└── fluke177.json     ← Auto-created after calibration
```

---

## API Reference

### Health & State

```
GET /api/health
GET /api/state
```

### Calibration Config

```
GET  /api/config
POST /api/config
```

### Threshold Control

```
GET  /api/threshold
POST /api/threshold        {threshold: 0-255}
```

### FPS Control

```
POST /api/fps              {fps: 1-5}
```

### Streams

```
GET /stream                ← MJPEG proxy from RPi
GET /api/frame             ← Single JPEG snapshot
POST /api/recognize        ← Test recognition on current frame
```

---

## Configuration Format

`calibration_config.json` stores segment positions:

```json
{
  "num_digits": 4,
  "num_decimal_points": 3,
  "digits": [
    {
      "a": [[x1, y1]],
      "b": [[x2, y2]],
      "c": [[x3, y3]],
      "d": [[x4, y4]],
      "e": [[x5, y5]],
      "f": [[x6, y6]],
      "g": [[x7, y7]]
    },
    { ... },
    { ... },
    { ... }
  ],
  "minus": {
    "m": [[x, y]]
  },
  "points": {
    "p": [[x, y]],
    "q": [[x, y]],
    "r": [[x, y]]
  },
  "roi": {
    "start_point": [0, 0],
    "end_point": [800, 600]
  }
}
```

---

## 7-Segment LCD Layout

```
 aaa
f   b
 ggg
e   c
 ddd
```

Each digit in the display has 7 segments (a-g) that can be ON or OFF.  
App recognizes which segments are lit to determine the digit.

**Example: Digit "8"**
```
 ON
ON ON  (all segments ON)
 ON
ON ON
 ON
```

---

## Troubleshooting

### "⚠ Not calibrated" badge
→ Click "Calibrate Segments" and mark all segment positions

### Reading shows "..." or random characters
→ Adjust threshold slider to match your LCD brightness

### No video stream
→ Verify `CAM_live_raspberry.py` is running on RPi  
→ Check camera URL in backend config

### Docker container won't start
→ Check logs: `docker-compose logs backend`  
→ Verify Python dependencies in `requirements.txt`

### Port conflicts
→ Change ports in `docker-compose.yml` or local dev setup

---

## Deployment

### Docker on Raspberry Pi

```bash
# Install Docker
curl -sSL https://get.docker.com | sh

# Clone/copy app
git clone ... && cd APP

# Start
docker-compose up -d

# Access: http://192.168.20.85:3000
```

### Systemd Service (auto-start on boot)

Create `/etc/systemd/system/multimeter.service`:
```ini
[Unit]
Description=Multimeter Web App
After=docker.service
Requires=docker.service

[Service]
WorkingDirectory=/opt/multimeter-app
ExecStart=/usr/bin/docker-compose up
ExecStop=/usr/bin/docker-compose down
Restart=always

[Install]
WantedBy=multi-user.target
```

Enable:
```bash
sudo systemctl enable multimeter.service
sudo systemctl start multimeter.service
```

---

## Next Steps

- [ ] **Calibrate** your multimeter display
- [ ] **Tune threshold** for best recognition
- [ ] **Record readings** to CSV (future feature)
- [ ] **Send via serial** to instrument (future feature)
- [ ] **Add database** for historical tracking (future feature)
- [ ] **Mobile app** version (future feature)

---

## Documentation

- [DOCKER.md](./DOCKER.md) - Docker deployment guide
- `.env.example` - Environment variables reference

---

## How It Works

### Pixel Recognition Algorithm

1. **Capture frame** from camera stream
2. **Convert to grayscale**
3. For each **segment position** (a-g):
   - Sample **10×10 pixel region** around marked position
   - Calculate **mean pixel intensity**
   - If intensity < threshold → segment is **ON**
4. **Map active segments** to digit using 7-segment map
5. **Repeat for all 4 digits** → get full reading


---

## License

MIT

---
