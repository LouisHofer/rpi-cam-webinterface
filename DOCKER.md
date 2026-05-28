# Docker Setup Guide

Run the entire app (backend + frontend) with a single Docker command!

## Prerequisites

- **Docker** (20.10+)
- **Docker Compose** (2.0+)
- Raspberry Pi with **CAM_live_raspberry.py** running on `:8080`

## Quick Start

### 1. Set Raspberry Host

`docker-compose.yml` uses `RASPBERRY_HOST`. By default this is `dietpi.local`:

```yaml
services:
  backend:
    environment:
      CAMERA_STREAM_URL: http://${RASPBERRY_HOST:-dietpi.local}:8080/stream
      CAMERA_FPS_URL: http://${RASPBERRY_HOST:-dietpi.local}:8080/set_fps
```

If Docker can resolve `dietpi.local`, no change is needed. If it cannot, create `APP/.env` with the Raspberry IPv4 address.

PowerShell from the project root:

```powershell
$ip = [System.Net.Dns]::GetHostAddresses("dietpi.local") |
  Where-Object { $_.AddressFamily -eq "InterNetwork" } |
  Select-Object -First 1 -ExpandProperty IPAddressToString

"RASPBERRY_HOST=$ip" | Set-Content .\APP\.env
```

Manual `.env` example:

```env
RASPBERRY_HOST=192.168.20.85
```

### 2. Build & Run

```bash
cd Kamera/APP

# Build images
docker-compose build
# Start services
docker-compose up
```

Open `http://localhost:3000`

---

## What's Running

| Service | Port | URL |
|---------|------|-----|
| **Frontend** | 3000 | http://localhost:3000 |
| **Backend** | 5000 | http://localhost:5000 |

---

## Common Commands

### Start services
```bash
docker-compose up
```

### Start in background
```bash
docker-compose up -d
```

### View logs
```bash
docker-compose logs -f          # All services
docker-compose logs -f backend  # Just backend
docker-compose logs -f frontend # Just frontend
```

### Stop services
```bash
docker-compose down
```

### Rebuild images (after code changes)
```bash
docker-compose down
docker-compose build --no-cache
docker-compose up
```

### Remove all volumes (reset calibration config)
```bash
docker-compose down -v
```

---

## Architecture

```
┌─────────────────────────────────────────┐
│         Docker Network                  │
│                                         │
│  ┌──────────┐         ┌─────────────┐   │
│  │ Frontend │         │  Backend    │   │
│  │ (Nginx)  │◄───────►│  (Flask)    │   │
│  │ :80      │         │  :5000      │   │
│  └──────────┘         └─────────────┘   │
│                             │           │
│                             │ Proxies to│
│                             ▼           │
│                      Raspberry Pi       │
│                      :8080 (camera)     │
│                                         │
└─────────────────────────────────────────┘
```

---

## Environment Variables

Set these in `docker-compose.yml` under `backend.environment`:

| Variable | Default | Description |
|----------|---------|-------------|
| `RASPBERRY_HOST` | `dietpi.local` | Raspberry hostname or resolved IPv4 address used by Compose |
| `CAMERA_STREAM_URL` | `http://${RASPBERRY_HOST}:8080/stream` | MJPEG stream URL |
| `CAMERA_FPS_URL` | `http://${RASPBERRY_HOST}:8080/set_fps` | FPS control endpoint |
| `CONFIG_FILE` | `/app/calibration_config.json` | Config storage location |
| `FLASK_HOST` | `0.0.0.0` | Flask bind address |
| `FLASK_PORT` | `5000` | Flask port |

---

## Persistent Volumes


To reset calibration:
```bash
docker-compose down -v
```

---

## Troubleshooting

### Frontend shows "Cannot reach backend"
- ✓ Ensure backend is healthy: `docker-compose logs backend`
- ✓ Check network connectivity in compose logs
- ✓ Verify backend URL in frontend (should be `http://localhost:5000` from browser)

### Backend can't reach camera
- ✓ Check RPi host/IP is correct: `docker-compose exec backend python -c "import requests; print(requests.get('http://dietpi.local:8080/frame.jpg', timeout=3).status_code)"`
- ✓ Verify RPi firewall isn't blocking (ping it first)
- ✓ If `dietpi.local` does not resolve inside Docker, set `RASPBERRY_HOST=<ip>` in `APP/.env`

### Rebuild takes too long
```bash
# Use build cache
docker-compose build

# Or skip cache
docker-compose build --no-cache
```

### View running containers
```bash
docker ps
docker-compose ps
```

### Shell into container (debugging)
```bash
docker-compose exec backend bash
docker-compose exec frontend sh
```

---

---

## Production Tips

### Use managed volumes instead of bind mounts
```yaml
volumes:
  calibration:

services:
  backend:
    volumes:
      - calibration:/app/config
```

### Add restart policy
```yaml
services:
  backend:
    restart: always  # or 'on-failure'
  frontend:
    restart: always
```

### Add resource limits
```yaml
services:
  backend:
    deploy:
      resources:
        limits:
          cpus: '1'
          memory: 512M
  frontend:
    deploy:
      resources:
        limits:
          cpus: '0.5'
          memory: 256M
```

```yaml
# docker-compose.yml
services:
  backend:
    environment:
      - CAMERA_STREAM_URL=${CAMERA_STREAM_URL}
```

---

## File Structure

```
Kamera/APP/
├── docker-compose.yml          ← Orchestration
├── Dockerfile.backend          ← Backend image
├── requirements.txt            ← Python deps
├── backend.py                  ← Flask app
├── DOCKER.md                   ← This file
├── frontend/
│   ├── Dockerfile              ← Frontend image
│   ├── nginx.conf              ← Nginx config
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       └── ...
│
└── Fluke177.json    
```

---
