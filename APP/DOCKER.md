# Docker Setup Guide

Run the entire app (backend + frontend) with a single Docker command!

## Prerequisites

- **Docker** (20.10+)
- **Docker Compose** (2.0+)
- Raspberry Pi with **CAM_live_raspberry.py** running on `:8080`

## Quick Start

### 1. Update Camera URL (if needed)

Edit `docker-compose.yml` and set your camera IP:

```yaml
services:
  backend:
    environment:
      CAMERA_STREAM_URL: http://YOUR_PI_IP:8080/stream  # Update this!
      CAMERA_FPS_URL: http://YOUR_PI_IP:8080/set_fps
```

### 2. Build & Run

```bash
cd Kamera/APP

# Build images
docker-compose build

# Start services
docker-compose up
```

✓ **Done!** Open `http://localhost:3000`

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
│  ┌──────────┐         ┌─────────────┐  │
│  │ Frontend │         │  Backend    │  │
│  │ (Nginx)  │◄───────►│  (Flask)    │  │
│  │ :80      │         │  :5000      │  │
│  └──────────┘         └─────────────┘  │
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
| `CAMERA_STREAM_URL` | `http://192.168.20.85:8080/stream` | MJPEG stream URL |
| `CAMERA_FPS_URL` | `http://192.168.20.85:8080/set_fps` | FPS control endpoint |
| `CONFIG_FILE` | `/app/calibration_config.json` | Config storage location |
| `FLASK_HOST` | `0.0.0.0` | Flask bind address |
| `FLASK_PORT` | `5000` | Flask port |

---

## Persistent Volumes

The `calibration_config.json` is mounted as a volume, so your calibration survives container restarts:

```yaml
backend:
  volumes:
    - ./calibration_config.json:/app/calibration_config.json
```

To reset calibration:
```bash
docker-compose down -v
```

---

## Troubleshooting

### Port already in use
```bash
# Change ports in docker-compose.yml
ports:
  - "3001:80"   # Frontend (change left port)
  - "5001:5000" # Backend (change left port)
```

### Frontend shows "Cannot reach backend"
- ✓ Ensure backend is healthy: `docker-compose logs backend`
- ✓ Check network connectivity in compose logs
- ✓ Verify backend URL in frontend (should be `http://localhost:5000` from browser)

### Backend can't reach camera
- ✓ Check RPi IP is correct: `docker-compose exec backend curl http://192.168.20.85:8080/stream`
- ✓ Verify RPi firewall isn't blocking (ping it first)
- ✓ Update `CAMERA_STREAM_URL` in `docker-compose.yml`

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

## Deployment on Raspberry Pi

### Install Docker + Compose on RPi

```bash
curl -sSL https://get.docker.com | sh
sudo usermod -aG docker $USER
sudo apt-get install -y docker-compose-plugin
```

### Deploy

```bash
# Copy files to RPi
scp -r Kamera/APP pi@192.168.20.85:/home/pi/

# SSH to RPi
ssh pi@192.168.20.85

# Update compose with local RPi camera URL
# (no need to change CAMERA_STREAM_URL if running on same Pi)

# Start
cd ~/APP
docker-compose up -d
```

✓ Access web UI: `http://192.168.20.85:3000`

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

### Use .env file for secrets
```bash
# .env
CAMERA_STREAM_URL=http://192.168.20.85:8080/stream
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
│
├── frontend/
│   ├── Dockerfile              ← Frontend image
│   ├── nginx.conf              ← Nginx config
│   ├── package.json
│   ├── vite.config.ts
│   └── src/
│       └── ...
│
└── calibration_config.json     ← Persisted config (auto-created)
```

---

## Next Steps

- ✅ Docker setup complete!
- 📋 See [SETUP_GUIDE.md](./SETUP_GUIDE.md) for local (non-Docker) setup
- 🚀 Deploy on Raspberry Pi using Docker
- 📊 Build your multimeter readings dashboard

Happy containerizing! 🐳
