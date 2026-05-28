"""
Enhanced Flask backend for multimeter reading via pixel recognition.
- Proxies MJPEG stream from CAM_live_raspberry
- Manages segment calibration config (JSON)
- Provides APIs for recognition, FPS control, threshold tuning
"""

from flask import Flask, Response, jsonify, request
from waitress import serve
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
import socket

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger("backend")

cv2.setUseOptimized(True)
cv2.setNumThreads(max(1, os.cpu_count() or 1))

# CONFIG 
# Read from environment variables (with defaults for local dev)
RASPBERRY_HOST = os.environ.get("RASPBERRY_HOST", "dietpi.local")


def resolve_raspberry_host(host: str) -> str:
    resolved_ips = []

    try:
        resolved_ips.append(socket.gethostbyname(host))
    except socket.gaierror:
        pass

    try:
        addresses = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
        resolved_ips.extend(address[4][0] for address in addresses)
    except socket.gaierror:
        pass

    for ip_address in resolved_ips:
        if ip_address.startswith("169.254."):
            return ip_address

    if resolved_ips:
        return resolved_ips[0]

    return host


RASPBERRY_ADDRESS = os.environ.get("RASPBERRY_ADDRESS", resolve_raspberry_host(RASPBERRY_HOST))
CAMERA_STREAM_URL = os.environ.get("CAMERA_STREAM_URL", f"http://{RASPBERRY_ADDRESS}:8080/stream")
CAMERA_FPS_URL = os.environ.get("CAMERA_FPS_URL", f"http://{RASPBERRY_ADDRESS}:8080/set_fps")
CONFIG_FILE = os.environ.get("CONFIG_FILE", "Fluke177.json")
FLASK_HOST = os.environ.get("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))
WAITRESS_THREADS = int(os.environ.get("WAITRESS_THREADS", "8"))
FRAME_WIDTH = int(os.environ.get("FRAME_WIDTH", "1920"))
FRAME_HEIGHT = int(os.environ.get("FRAME_HEIGHT", "1080"))
STREAM_DISPLAY_WIDTH = int(os.environ.get("STREAM_DISPLAY_WIDTH", str(FRAME_WIDTH)))
STREAM_DISPLAY_HEIGHT = int(os.environ.get("STREAM_DISPLAY_HEIGHT", str(FRAME_HEIGHT)))
STREAM_JPEG_QUALITY = int(os.environ.get("STREAM_JPEG_QUALITY", "40"))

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
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response

# STATE 
state = {
    "threshold": 100,
    "fps": 5,
    "last_frame": None,
    "last_jpeg": None,
    "frame_id": 0,
    "frame_timestamp": None,
    "reading_frame_id": 0,
    "reading_timestamp": None,
    "last_reading": "...",
    "decimal_value": None,
    "segment_states": {},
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
config_mtime = None


def empty_config() -> Dict[str, Any]:
    return {
        "num_digits": 4,
        "num_decimal_points": 3,
        "digits": [],
        "minus": {},
        "points": {},
        "roi": {"start_point": [0, 0], "end_point": [0, 0]},
    }


def clamp_int(value: Any, minimum: int, maximum: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = minimum
    return max(minimum, min(maximum, number))


def clean_point(value: Any) -> List[int]:
    if (
        not isinstance(value, list)
        or len(value) < 2
        or not isinstance(value[0], (int, float))
        or not isinstance(value[1], (int, float))
    ):
        return []

    return [
        clamp_int(round(value[0]), 0, FRAME_WIDTH - 1),
        clamp_int(round(value[1]), 0, FRAME_HEIGHT - 1),
    ]


def clean_point_list(value: Any) -> List[List[int]]:
    if not isinstance(value, list) or not value:
        return []

    point = clean_point(value[0])
    return [point] if point else []


def require_json_object() -> Dict[str, Any]:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("JSON object expected")
    return data


def validate_config(raw_config: Any) -> Dict[str, Any]:
    if not isinstance(raw_config, dict):
        raise ValueError("Calibration config must be a JSON object")

    next_config = empty_config()
    next_config["num_digits"] = 4
    next_config["num_decimal_points"] = clamp_int(
        raw_config.get("num_decimal_points", 3),
        0,
        len(POINT_SEGMENTS),
    )

    raw_digits = raw_config.get("digits", [])
    if not isinstance(raw_digits, list):
        raw_digits = []

    next_config["digits"] = []
    for digit_index in range(4):
        source_digit = raw_digits[digit_index] if digit_index < len(raw_digits) and isinstance(raw_digits[digit_index], dict) else {}
        next_config["digits"].append({
            segment: clean_point_list(source_digit.get(segment))
            for segment in DIGIT_SEGMENTS
        })

    raw_minus = raw_config.get("minus", {})
    if not isinstance(raw_minus, dict):
        raw_minus = {}
    next_config["minus"] = {"m": clean_point_list(raw_minus.get("m"))}

    raw_points = raw_config.get("points", {})
    if not isinstance(raw_points, dict):
        raw_points = {}
    next_config["points"] = {
        segment: clean_point_list(raw_points.get(segment))
        for segment in POINT_SEGMENTS
    }

    raw_roi = raw_config.get("roi", {})
    if not isinstance(raw_roi, dict):
        raw_roi = {}
    next_config["roi"] = {
        "start_point": clean_point(raw_roi.get("start_point")) or [0, 0],
        "end_point": clean_point(raw_roi.get("end_point")) or [0, 0],
    }

    return next_config


def has_calibration_points(clean_config: Dict[str, Any]) -> bool:
    for digit in clean_config.get("digits", []):
        for segment in DIGIT_SEGMENTS:
            if digit.get(segment):
                return True

    if clean_config.get("minus", {}).get("m"):
        return True

    return any(clean_config.get("points", {}).get(segment) for segment in POINT_SEGMENTS)

# CONFIG I/O 
def save_config():
    """Save calibration config to JSON."""
    global config_mtime
    with open(CONFIG_FILE, 'w') as f:
        json.dump(config, f, indent=2)
    config_mtime = Path(CONFIG_FILE).stat().st_mtime
    LOG.info(f"Config saved to {CONFIG_FILE}")

def load_config_from_file():
    """Load calibration config from JSON if it exists."""
    global config, config_mtime
    config_path = Path(CONFIG_FILE)
    if config_path.exists():
        with open(config_path, 'r') as f:
            config = validate_config(json.load(f))
        config_mtime = config_path.stat().st_mtime
        LOG.info(f"Config loaded from {CONFIG_FILE}")
        state["calibrated"] = has_calibration_points(config)
        return True
    return False


def reload_config_if_changed():
    """Reload Fluke177.json when it was changed outside the running backend."""
    global config_mtime
    config_path = Path(CONFIG_FILE)
    if not config_path.exists():
        return

    current_mtime = config_path.stat().st_mtime
    if config_mtime is None or current_mtime > config_mtime:
        load_config_from_file()


def resize_to_working_resolution(frame: np.ndarray) -> np.ndarray:
    """Keep recognition and calibration in a fixed 1920x1080 coordinate system."""
    height, width = frame.shape[:2]
    if width == FRAME_WIDTH and height == FRAME_HEIGHT:
        return frame
    return cv2.resize(frame, (FRAME_WIDTH, FRAME_HEIGHT), interpolation=cv2.INTER_AREA)


def encode_stream_frame(frame: np.ndarray) -> Optional[bytes]:
    """Encode browser preview while keeping recognition at full resolution."""
    display_frame = frame
    height, width = frame.shape[:2]
    display_width = max(1, STREAM_DISPLAY_WIDTH)
    display_height = max(1, STREAM_DISPLAY_HEIGHT)
    jpeg_quality = max(10, min(95, STREAM_JPEG_QUALITY))

    if width != display_width or height != display_height:
        display_frame = cv2.resize(
            frame,
            (display_width, display_height),
            interpolation=cv2.INTER_AREA,
        )

    ret, jpg = cv2.imencode(
        '.jpg',
        display_frame,
        [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality],
    )
    return jpg.tobytes() if ret else None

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
                    timeout=5,
                    headers={"Cache-Control": "no-cache"},
                )
                camera_stream.raise_for_status()

            bytes_buffer = b""

            for chunk in camera_stream.iter_content(chunk_size=4096):
                bytes_buffer += chunk
                latest_jpg = None

                while True:
                    a = bytes_buffer.find(b'\xff\xd8')
                    b = bytes_buffer.find(b'\xff\xd9', a + 2 if a != -1 else 0)

                    if a == -1:
                        bytes_buffer = b""
                        break

                    if b == -1:
                        bytes_buffer = bytes_buffer[a:]
                        break

                    latest_jpg = bytes_buffer[a:b+2]
                    bytes_buffer = bytes_buffer[b+2:]

                if latest_jpg is None:
                    continue

                frame = cv2.imdecode(
                    np.frombuffer(latest_jpg, np.uint8),
                    cv2.IMREAD_COLOR
                )

                if frame is not None:
                    frame = resize_to_working_resolution(frame)
                    frame_timestamp = time.time()
                    with state_lock:
                        state["last_frame"] = frame
                        state["frame_id"] += 1
                        state["frame_timestamp"] = frame_timestamp

                    frame_bytes = encode_stream_frame(frame)
                    with state_lock:
                        if frame_bytes is not None:
                            state["last_jpeg"] = frame_bytes

        except Exception as e:
            LOG.error(f"Stream error: {e}")
            if camera_stream is not None:
                try:
                    camera_stream.close()
                except Exception:
                    pass
            camera_stream = None
            time.sleep(1)

def mjpeg_generator():
    """Stream MJPEG from latest shared frame."""
    last_sent_frame_id = -1

    while True:
        with state_lock:
            frame_bytes = state["last_jpeg"]
            frame_id = state["frame_id"]

        if frame_bytes is None or frame_id == last_sent_frame_id:
            time.sleep(0.01)
            continue

        last_sent_frame_id = frame_id

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n'
            b'Cache-Control: no-store\r\n'
            b'X-Frame-Id: ' + str(frame_id).encode() + b'\r\n'
            b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' +
            frame_bytes + b'\r\n'
        )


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


def is_segment_active(gray: np.ndarray, point: List[int], threshold: int) -> bool:
    if not point or len(point) < 2:
        return False

    x, y = point
    box_size = 10

    x1 = max(0, x - box_size)
    y1 = max(0, y - box_size)
    x2 = min(gray.shape[1], x + box_size)
    y2 = min(gray.shape[0], y + box_size)
    roi = gray[y1:y2, x1:x2]

    if roi.size == 0:
        return False

    return bool(np.mean(roi) < threshold)


def build_segment_states(gray: np.ndarray, threshold: int) -> Dict[str, int]:
    segment_states = {}

    for digit_index, digit_config in enumerate(config.get("digits", [])):
        for segment in DIGIT_SEGMENTS:
            point = (digit_config.get(segment) or [None])[0]
            segment_states[f"d{digit_index}-{segment}"] = int(is_segment_active(gray, point, threshold))

    minus_point = (config.get("minus", {}).get("m") or [None])[0]
    segment_states["minus-m"] = int(is_segment_active(gray, minus_point, threshold))

    point_count = int(config.get("num_decimal_points", len(config.get("points", {}))))
    for segment in POINT_SEGMENTS[:point_count]:
        point = (config.get("points", {}).get(segment) or [None])[0]
        segment_states[f"point-{segment}"] = int(is_segment_active(gray, point, threshold))

    return segment_states


def segments_to_digit(segments: List[str]) -> str:
    """Convert active segments to digit character."""
    key = frozenset(segments)
    return SEGMENTS_TO_DIGIT_MAP.get(key, '?')


def build_decimal_reading(gray: np.ndarray, threshold: int) -> Dict[str, Any]:
    """Build the decimal display value using the same rules as CAM_setup.py."""
    if not config.get("digits"):
        return {"reading": "...", "decimal_value": None}

    recognized_digits = []
    for digit_config in config["digits"]:
        segs = recognize(gray, digit_config, threshold)
        recognized_digits.append(segments_to_digit(segs))

    recognized_digits = ['0' if digit == 'e' else digit for digit in recognized_digits]

    minus_active = False
    if config.get("minus"):
        minus_segs = recognize(gray, config["minus"], threshold)
        minus_active = bool(minus_segs)

    embedded_minus = any(digit == '-' for digit in recognized_digits)
    is_negative = minus_active or embedded_minus

    cleaned_digits = []
    for digit in recognized_digits:
        if digit in '0123456789':
            cleaned_digits.append(digit)
        else:
            cleaned_digits.append('')

    digits_only = [digit for digit in cleaned_digits if digit]

    decimal_pos = None
    if config.get("points"):
        point_count = int(config.get("num_decimal_points", len(config["points"])))
        point_segments = POINT_SEGMENTS[:point_count]
        for index, seg in enumerate(point_segments):
            point_config = {seg: config["points"].get(seg, [])}
            if recognize(gray, point_config, threshold):
                decimal_pos = index + 1
                break

    if decimal_pos is not None and 0 <= decimal_pos <= len(digits_only):
        digits_with_dot = digits_only[:decimal_pos] + ['.'] + digits_only[decimal_pos:]
    else:
        digits_with_dot = digits_only

    number_part = ''.join(digits_with_dot)

    if not number_part:
        return {"reading": "...", "decimal_value": None}

    if '.' in number_part:
        integer_part, fractional_part = number_part.split('.', 1)
        integer_part = integer_part.lstrip('0') or '0'
        number_part = integer_part + '.' + fractional_part
    else:
        number_part = number_part.lstrip('0') or '0'

    reading = '-' + number_part if is_negative and not number_part.startswith('-') else number_part

    try:
        decimal_value = float(reading)
    except ValueError:
        decimal_value = None

    return {"reading": reading, "decimal_value": decimal_value}


def recognize_reading(gray: np.ndarray, threshold: int) -> str:
    """Recognize full multimeter reading from all digits."""
    return build_decimal_reading(gray, threshold)["reading"]


#BACKGROUND READING THREAD 
def reading_thread():
    """Continuously read values and update state."""
    last_processed_frame_id = -1

    while True:
        frame = None
        with state_lock:
            frame = state["last_frame"]
            frame_id = state["frame_id"]
            threshold = state["threshold"]
        
        if frame is not None and frame_id != last_processed_frame_id:
            reload_config_if_changed()
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            result = build_decimal_reading(gray, threshold)
            segment_states = build_segment_states(gray, threshold)
            
            with state_lock:
                state["last_reading"] = result["reading"]
                state["decimal_value"] = result["decimal_value"]
                state["segment_states"] = segment_states
                state["reading_frame_id"] = frame_id
                state["reading_timestamp"] = time.time()
            last_processed_frame_id = frame_id
            continue
        
        time.sleep(0.002)


# Start reading thread
reading_t = threading.Thread(target=reading_thread, daemon=True)
reading_t.start()

threading.Thread(target=camera_stream_reader, daemon=True).start()

# ROUTES 

@app.route('/')
def index():
    """Serve React app."""
    return "Frontend served by npm dev server on :3000"


@app.route('/stream')
def stream():
    """Proxy MJPEG stream from camera."""
    response = Response(
        mjpeg_generator(),
        mimetype='multipart/x-mixed-replace; boundary=frame',
        direct_passthrough=True,
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@app.route('/api/frame')
def get_frame_api():
    """Get current frame as JPEG (for calibration)."""
    with state_lock:
        frame = state["last_frame"]
    
    if frame is None:
        return jsonify({"error": "No frame available"}), 503
    
    ret, jpg = cv2.imencode('.jpg', frame)
    if ret:
        response = Response(jpg.tobytes(), mimetype='image/jpeg')
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        return response
    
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
        config = validate_config(require_json_object())
        save_config()
        with state_lock:
            state["calibrated"] = has_calibration_points(config)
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
        threshold = clamp_int(require_json_object().get("threshold"), 0, 255)
        with state_lock:
            state["threshold"] = threshold
        return jsonify({"threshold": threshold})
    except Exception as e:
        return jsonify({"error": str(e)}), 400


@app.route('/api/state')
def get_state():
    """Get current state (reading, fps, etc.)."""
    with state_lock:
        return jsonify({
            "reading": state["last_reading"],
            "decimal_value": state["decimal_value"],
            "segment_states": state["segment_states"],
            "threshold": state["threshold"],
            "fps": state["fps"],
            "calibrated": state["calibrated"],
            "frame_id": state["frame_id"],
            "frame_timestamp": state["frame_timestamp"],
            "reading_frame_id": state["reading_frame_id"],
            "reading_timestamp": state["reading_timestamp"],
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
    result = build_decimal_reading(gray, threshold)
    segment_states = build_segment_states(gray, threshold)
    
    return jsonify({
        "reading": result["reading"],
        "decimal_value": result["decimal_value"],
        "segment_states": segment_states,
        "threshold": threshold,
    })


@app.route('/api/fps', methods=['POST'])
def set_fps_api():
    """Set camera FPS on CAM_live_raspberry."""
    try:
        fps = clamp_int(require_json_object().get("fps"), 1, 5)

        last_error = None
        camera_response = None

        for attempt in range(3):
            try:
                resp = requests.post(
                    CAMERA_FPS_URL,
                    json={"fps": fps},
                    timeout=2
                )

                if not resp.ok:
                    # Older/simple camera endpoints may support query args better.
                    resp = requests.get(
                        CAMERA_FPS_URL,
                        params={"fps": fps},
                        timeout=2
                    )

                resp.raise_for_status()
                camera_response = resp.json() if resp.content else {"status": "ok", "fps": fps}
                break
            except Exception as e:
                last_error = e
                time.sleep(0.15 * (attempt + 1))

        if camera_response is None:
            raise RuntimeError(f"Camera FPS update failed: {last_error}")
        
        with state_lock:
            state["fps"] = fps
        
        return jsonify({"fps": fps, "status": "ok", "camera": camera_response})
    except Exception as e:
        LOG.error(f"FPS update failed: {e}")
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
    LOG.info(f"Raspberry host: {RASPBERRY_HOST}")
    LOG.info(f"Raspberry address: {RASPBERRY_ADDRESS}")
    LOG.info(f"Camera stream: {CAMERA_STREAM_URL}")
    LOG.info(f"Listening on {FLASK_HOST}:{FLASK_PORT}")
    serve(app, host=FLASK_HOST, port=FLASK_PORT, threads=WAITRESS_THREADS)
