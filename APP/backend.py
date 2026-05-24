"""
Enhanced Flask backend for multimeter reading via pixel recognition.
- Proxies MJPEG stream from CAM_live_raspberry
- Manages segment calibration config (JSON)
- Provides APIs for recognition, FPS control, threshold tuning
"""

from flask import Flask, Response, jsonify, request
import requests
import threading
import time
import json
import cv2
import numpy as np
from pathlib import Path
from typing import Optional, Dict, List, Any
import logging
import os

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger("backend")

# CONFIG 
# Read from environment variables (with defaults for local dev)
#CAMERA_STREAM_URL = os.environ.get("CAMERA_STREAM_URL", "http://192.168.20.85:8080/stream")
#CAMERA_FPS_URL = os.environ.get("CAMERA_FPS_URL", "http://192.168.20.85:8080/set_fps")
CAMERA_STREAM_URL = os.environ.get("CAMERA_STREAM_URL", "http://localhost:8080/stream")
CAMERA_FPS_URL = os.environ.get("CAMERA_FPS_URL", "http://localhost:8080/set_fps")
CONFIG_FILE = os.environ.get("CONFIG_FILE", "Fluke177.json")
FLASK_HOST = os.environ.get("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))

# Segment definitions (7-segment LCD)
DIGIT_SEGMENTS = ['a', 'b', 'c', 'd', 'e', 'f', 'g']
MINUS_SEGMENTS = ['m']
POINT_SEGMENTS = ['p', 'q', 'r', 's', 't']  # decimal points

SEGMENTS_TO_DIGIT_MAP = {
    frozenset(['a', 'b', 'c', 'd', 'e', 'f']): '0',
    frozenset(['b', 'c']): '1',
    frozenset(['a', 'b', 'g', 'e', 'd']): '2',
    frozenset(['a', 'b', 'c', 'd', 'g']): '3',
    frozenset(['f', 'g', 'b', 'c']): '4',
    frozenset(['a', 'f', 'g', 'c', 'd']): '5',
    frozenset(['a', 'f', 'e', 'd', 'c', 'g']): '6',
    frozenset(['a', 'b', 'c']): '7',
    frozenset(['a', 'b', 'c', 'd', 'e', 'f', 'g']): '8',
    frozenset(['a', 'b', 'c', 'd', 'f', 'g']): '9',
    frozenset(['g']): '-',
    frozenset([]): 'e'
}

app = Flask(__name__)

# STATE 
state = {
    "threshold": 100,
    "fps": 5,
    "last_frame": None,
    "last_reading": "...",
    "calibrated": False,
}
state_lock = threading.Lock()

config = {
    "num_digits": 4,
    "num_decimal_points": 3,
    "digits": [],  # List of digit configs
    "minus": {},   # Minus segment points
    "points": {},  # Decimal point positions
    "roi": {"start_point": [0, 0], "end_point": [0, 0]},  # ROI bounding box
}

# CONFIG I/O 
def save_config():
    """Save calibration config to JSON."""
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)
    LOG.info(f"Config saved to {CONFIG_FILE}")

def load_config_from_file():
    """Load calibration config from JSON if it exists."""
    global config
    if Path(CONFIG_FILE).exists():
        with open(CONFIG_FILE, 'r') as f:
            config = json.load(f)
        LOG.info(f"Config loaded from {CONFIG_FILE}")
        state["calibrated"] = len(config.get("digits", [])) > 0
        return True
    return False

# Initialize on startup
load_config_from_file()

# STREAM HANDLING 

camera_stream = None
stream_lock = threading.Lock()

def camera_stream_reader():
    global camera_stream

    while True:
        try:
            if camera_stream is None:
                camera_stream = requests.get(
                    CAMERA_STREAM_URL,
                    stream=True,
                    timeout=5
                )

            bytes_buffer = b""

            for chunk in camera_stream.iter_content(chunk_size=1024):
                bytes_buffer += chunk

                a = bytes_buffer.find(b'\xff\xd8')
                b = bytes_buffer.find(b'\xff\xd9')

                if a != -1 and b != -1:
                    jpg = bytes_buffer[a:b+2]
                    bytes_buffer = bytes_buffer[b+2:]

                    frame = cv2.imdecode(
                        np.frombuffer(jpg, np.uint8),
                        cv2.IMREAD_COLOR
                    )

                    if frame is not None:
                        with state_lock:
                            state["last_frame"] = frame

        except Exception as e:
            LOG.error(f"Stream error: {e}")
            camera_stream = None
            time.sleep(1)

def mjpeg_generator():
    """Stream MJPEG from latest shared frame."""
    while True:
        with state_lock:
            frame = state["last_frame"]

        if frame is None:
            time.sleep(0.05)
            continue

        ret, jpg = cv2.imencode('.jpg', frame)
        if not ret:
            continue

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' +
            jpg.tobytes() + b'\r\n'
        )

        #time.sleep(0.2)  # optional throttle


# RECOGNITION 

def recognize(gray: np.ndarray, segment_points: Dict[str, List], threshold: int) -> List[str]:
    """
    Recognize which segments are active (ON) in the LCD.
    
    Args:
        gray: Grayscale image
        segment_points: Dict mapping segment name -> [(x, y), ...]
        threshold: Pixel intensity threshold (< threshold = ON)
    
    Returns:
        List of active segment names
    """
    active = []
    
    for seg, pts in segment_points.items():
        if not pts or len(pts) == 0:
            continue
        
        x, y = pts[0]
        box_size = 10
        
        x1 = max(0, x - box_size)
        y1 = max(0, y - box_size)
        x2 = min(gray.shape[1], x + box_size)
        y2 = min(gray.shape[0], y + box_size)
        
        roi = gray[y1:y2, x1:x2]
        
        if roi.size == 0:
            continue
        
        mean_intensity = np.mean(roi)
        
        if mean_intensity < threshold:
            active.append(seg)
    
    return active


def segments_to_digit(segments: List[str]) -> str:
    """Convert active segments to digit character."""
    key = frozenset(segments)
    return SEGMENTS_TO_DIGIT_MAP.get(key, '?')


def recognize_reading(gray: np.ndarray, threshold: int) -> str:
    """Recognize full multimeter reading from all digits."""
    if not config.get("digits"):
        return "..."
    
    result = ""
    
    # Add minus sign if active
    if config.get("minus"):
        minus_segs = recognize(gray, config["minus"], threshold)
        if minus_segs:
            result += "-"
    
    # Read each digit
    for digit_config in config["digits"]:
        segs = recognize(gray, digit_config, threshold)
        digit_char = segments_to_digit(segs)
        result += digit_char
    
    # Add decimal points
    if config.get("points"):
        pts_segs = recognize(gray, config["points"], threshold)
        if pts_segs:
            result += "."  # Simple: just mark if decimals are ON
    
    return result


#BACKGROUND READING THREAD 
def reading_thread():
    """Continuously read values and update state."""
    while True:
        frame = None
        with state_lock:
            frame = state["last_frame"]
        
        if frame is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            threshold = state["threshold"]
            reading = recognize_reading(gray, threshold)
            
            with state_lock:
                state["last_reading"] = reading
        
        time.sleep(0.1)  # Update 10x per second


# Start reading thread
reading_t = threading.Thread(target=reading_thread, daemon=True)
reading_t.start()

threading.Thread(target=camera_stream_reader, daemon=True).start()

# ============= ROUTES =============

@app.route('/')
def index():
    """Serve React app."""
    return "Frontend served by npm dev server on :3000"


@app.route('/stream')
def stream():
    """Proxy MJPEG stream from camera."""
    return Response(
        mjpeg_generator(),
        mimetype='multipart/x-mixed-replace; boundary=frame'
    )


@app.route('/api/frame')
def get_frame_api():
    """Get current frame as JPEG (for calibration)."""
    with state_lock:
        frame = state["last_frame"]
    
    if frame is None:
        return jsonify({"error": "No frame available"}), 503
    
    ret, jpg = cv2.imencode('.jpg', frame)
    if ret:
        return Response(jpg.tobytes(), mimetype='image/jpeg')
    
    return jsonify({"error": "Encoding failed"}), 500


@app.route('/api/config', methods=['GET'])
def get_config():
    """Get current calibration config."""
    return jsonify(config)


@app.route('/api/config', methods=['POST'])
def set_config():
    """Update calibration config."""
    global config
    try:
        new_config = request.json
        config = new_config
        save_config()
        with state_lock:
            state["calibrated"] = len(config.get("digits", [])) > 0
        LOG.info("Config updated")
        return jsonify({"status": "ok"})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route('/api/threshold', methods=['GET'])
def get_threshold():
    """Get current threshold."""
    with state_lock:
        return jsonify({"threshold": state["threshold"]})


@app.route('/api/threshold', methods=['POST'])
def set_threshold():
    """Set pixel intensity threshold."""
    try:
        threshold = request.json.get("threshold")
        with state_lock:
            state["threshold"] = int(threshold)
        return jsonify({"threshold": threshold})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route('/api/state')
def get_state():
    """Get current state (reading, fps, etc.)."""
    with state_lock:
        return jsonify({
            "reading": state["last_reading"],
            "threshold": state["threshold"],
            "fps": state["fps"],
            "calibrated": state["calibrated"],
        })


@app.route('/api/recognize', methods=['POST'])
def recognize_api():
    """Test recognition on current frame (for debugging)."""
    with state_lock:
        frame = state["last_frame"]
        threshold = state["threshold"]
    
    if frame is None:
        return jsonify({"error": "No frame"}), 503
    
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    reading = recognize_reading(gray, threshold)
    
    return jsonify({
        "reading": reading,
        "threshold": threshold,
    })


@app.route('/api/fps', methods=['POST'])
def set_fps_api():
    """Set camera FPS on CAM_live_raspberry."""
    try:
        fps = request.json.get("fps")
        fps = int(max(1, min(5, fps)))  # Clamp to 1-5
        
        # Forward to camera
        resp = requests.post(
            CAMERA_FPS_URL,
            json={"fps": fps},
            timeout=5
        )
        
        with state_lock:
            state["fps"] = fps
        
        return jsonify({"fps": fps, "status": "ok"})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route('/api/health')
def health():
    """Health check."""
    with state_lock:
        return jsonify({
            "status": "ok",
            "calibrated": state["calibrated"],
            "fps": state["fps"],
        })


if __name__ == '__main__':
    LOG.info(f"Starting backend (config file: {CONFIG_FILE})")
    LOG.info(f"Camera stream: {CAMERA_STREAM_URL}")
    LOG.info(f"Listening on {FLASK_HOST}:{FLASK_PORT}")
    app.run(host=FLASK_HOST, port=FLASK_PORT, threaded=True, debug=False)
