"""
CAM_live_raspberry.py
- live camera reading Basler camera (pypylon if available, else OpenCV)
- Stabilized camera stream
- Exactly N FPS output (default 5)
- Browser accessible via MJPEG (Flask)
"""
import time
import threading
import logging
import os
from typing import Tuple, Optional, Any
from flask import Flask, Response, request, jsonify
import cv2
import numpy as np

try:
    from waitress import serve as waitress_serve
except Exception:
    waitress_serve = None

# Optional pypylon
USE_PYPYLON = False
try:
    from pypylon import pylon
    USE_PYPYLON = True
except Exception:
    USE_PYPYLON = False

logging.basicConfig(level=logging.INFO)
LOG = logging.getLogger("cam")

# config
FPS = int(os.environ.get("FPS", "5"))
fps_generation = 0
fps_lock = threading.Lock()
JPEG_QUALITY = int(os.environ.get("JPEG_QUALITY", "40"))
WAITRESS_THREADS = int(os.environ.get("WAITRESS_THREADS", "8"))
CAM_INDEX = 0
ROI = {
    "start_point": [388, 240], #predefined ROI for stabilisation Fluke 1777
    "end_point": [2738, 421]
}
ROTATE_180 = True

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024


@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response

latest_frame_lock = threading.Lock()
latest_frame_bytes = None
latest_frame_id = 0
stop_event = threading.Event()
recapture_reference_event = threading.Event()

cap = None
camera = None
camera_lock = threading.Lock()
# =========================================

@app.route("/")
def index():
    return """
    <html>
        <body style="margin:0;background:black;">
            <img src="/stream" style="width:100%;" />
        </body>
    </html>
    """
#not used yet, can be used to replace a multimeter and recapture stabilisation reference
'''@app.route("/set_roi", methods=["POST"]) # set ROI for stabilization if another multimeter
def set_roi():
    global ROI

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"status": "error", "message": "JSON object expected"}), 400

    try:
        start_point = data["start_point"]
        end_point = data["end_point"]

        if not (
            isinstance(start_point, list)
            and isinstance(end_point, list)
            and len(start_point) >= 2
            and len(end_point) >= 2
        ):
            raise ValueError("start_point and end_point must be [x, y]")

        ROI = {
            "start_point": [max(0, int(start_point[0])), max(0, int(start_point[1]))],
            "end_point": [max(0, int(end_point[0])), max(0, int(end_point[1]))],
        }
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 400

    return jsonify({"status":"ok","roi":ROI})'''

@app.route("/set_fps", methods=["GET", "POST"])
def set_fps_api():
    try:
        data = request.get_json(silent=True) or {}
        fps = request.args.get("fps", data.get("fps"))

        if fps is None:
            return jsonify({
                "status": "error",
                "message": "send {'fps':1-5}"
            }), 400

        new_fps = set_fps(fps)

        return jsonify({
            "status": "ok",
            "fps": new_fps
        })

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": str(e)
        }), 400
#not implemented yet, can be used to replace a multimeter and recapture stabilisation reference 
'''@app.route('/recapture_reference', methods=['POST'])
def recapture_reference():
    recapture_reference_event.set()

    return jsonify({
        "status": "ok",
        "message": "Reference recapture requested"
    })'''
# FPS helper

def get_fps():
    with fps_lock:
        return FPS

def set_fps(value):
    global FPS, fps_generation
    value = max(1, min(5, int(value)))   # clamp 1..5 for safety

    with fps_lock:
        FPS = value
        fps_generation += 1

    LOG.info(f"FPS updated to {FPS}")
    return FPS


def get_fps_state():
    with fps_lock:
        return FPS, fps_generation
# CAMERA

def start_camera():
    global cap, camera

    if USE_PYPYLON:
        try:
            tl = pylon.TlFactory.GetInstance()
            devices = tl.EnumerateDevices()

            if devices:
                camera = pylon.InstantCamera(tl.CreateDevice(devices[0]))
                camera.Open()
                camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)
                LOG.info("Using pypylon camera")
                return

        except Exception:
            LOG.exception("pypylon failed, fallback to OpenCV")

    # OpenCV fallback
    cap = cv2.VideoCapture(CAM_INDEX)
    if not cap.isOpened():
        raise RuntimeError("Camera failed to open")
    LOG.info("Using OpenCV camera")

def retrieve_frame() -> Tuple[bool, Optional[Any]]:
    if camera is not None:
        with camera_lock:
            try:
                res = camera.RetrieveResult(
                    2000,
                    pylon.TimeoutHandling_ThrowException
                )
                if res.GrabSucceeded():
                    img = res.Array
                    res.Release()
                    return True, img
                res.Release()
                return False, None
            except Exception:
                LOG.exception("pypylon frame grab failed")
                return False, None
    ret, frame = cap.read()
    return ret, frame

# STABILIZATION THREAD
def processing_thread():
    global latest_frame_bytes, latest_frame_id

    LOG.info("Processing thread started")

    orb = cv2.ORB_create(400)
    bf = cv2.BFMatcher(
        cv2.NORM_HAMMING,
        crossCheck=True
    )
    def capture_reference():
        nonlocal kp_ref, des_ref

        LOG.info("Capturing stabilization reference...")

        ref = None
        for _ in range(20):
            ret, f = retrieve_frame()
            if ret:
                ref = f
                break

        if ref is None:
            LOG.error("No reference frame available")
            return False

        # rotate reference too
        if ROTATE_180:
            ref = cv2.rotate(
                ref,
                cv2.ROTATE_180
            )

        if len(ref.shape) == 2:
            ref_gray = ref
            ref_display = cv2.cvtColor(
                ref,
                cv2.COLOR_GRAY2BGR
            )
        else:
            ref_gray = cv2.cvtColor(
                ref,
                cv2.COLOR_BGR2GRAY
            )
            ref_display = ref

        # dimensions
        nonlocal h, w
        h, w = ref_display.shape[:2]

        # ROI
        x1, y1 = ROI["start_point"]
        x2, y2 = ROI["end_point"]

        x1c = max(0, min(x1, w-1))
        x2c = max(0, min(x2, w))
        y1c = max(0, min(y1, h-1))
        y2c = max(0, min(y2, h))

        if x2c <= x1c or y2c <= y1c:
            LOG.error("Invalid ROI")
            return False

        ref_roi = ref_gray[
            y1c:y2c,
            x1c:x2c
        ]

        kp_ref_roi, des_tmp = orb.detectAndCompute(
            ref_roi,
            None
        )

        if des_tmp is None:
            LOG.error(
                "No reference features in ROI"
            )
            return False

        shifted = []
        for kp in kp_ref_roi:
            kp.pt = (
                kp.pt[0] + x1c,
                kp.pt[1] + y1c
            )
            shifted.append(kp)

        kp_ref = shifted
        des_ref = des_tmp

        LOG.info(
            f"Reference recaptured ({len(kp_ref)} features)"
        )

        return True

    # placeholders for closure
    kp_ref = None
    des_ref = None
    h = 0
    w = 0

    if not capture_reference():
        return

    # Scheduler
    next_frame_time = time.time()
    last_fps_generation = -1

    while not stop_event.is_set():

        # live recapture request 
        if recapture_reference_event.is_set():
            recapture_reference_event.clear()
            capture_reference()

        fps, current_fps_generation = get_fps_state()
        if current_fps_generation != last_fps_generation:
            next_frame_time = time.time()
            last_fps_generation = current_fps_generation

        interval = 1.0 / fps

        if time.time() < next_frame_time:
            time.sleep(
                next_frame_time - time.time()
            )

        next_frame_time += interval

        ret, frame = retrieve_frame()
        if not ret:
            continue

        # rotate 180 degrees

        if ROTATE_180:
            frame = cv2.rotate(
                frame,
                cv2.ROTATE_180
            )

        if len(frame.shape) == 2:
            gray = frame
            display_frame = cv2.cvtColor(
                frame,
                cv2.COLOR_GRAY2BGR
            )
        else:
            gray = cv2.cvtColor(
                frame,
                cv2.COLOR_BGR2GRAY
            )
            display_frame = frame

        stabilized = display_frame.copy()

        # current ROI
        x1, y1 = ROI["start_point"]
        x2, y2 = ROI["end_point"]

        x1 = max(0, min(x1, w-1))
        x2 = max(0, min(x2, w))
        y1 = max(0, min(y1, h-1))
        y2 = max(0, min(y2, h))

        gray_roi = gray[
            y1:y2,
            x1:x2
        ]

        kp_cur_roi, des_cur = orb.detectAndCompute(
            gray_roi,
            None
        )

        if (
            kp_cur_roi is not None and
            des_cur is not None and
            des_ref is not None
        ):

            kp_cur = []
            for kp in kp_cur_roi:
                kp.pt = (
                    kp.pt[0] + x1,
                    kp.pt[1] + y1
                )
                kp_cur.append(kp)

            matches = bf.match(
                des_ref,
                des_cur
            )

            matches = sorted(
                matches,
                key=lambda m: m.distance
            )[:50]

            if len(matches) > 10:

                pts_ref = np.float32([
                    kp_ref[m.queryIdx].pt
                    for m in matches
                ]).reshape(-1,1,2)

                pts_cur = np.float32([
                    kp_cur[m.trainIdx].pt
                    for m in matches
                ]).reshape(-1,1,2)

                M, _ = cv2.estimateAffinePartial2D(
                    pts_cur,
                    pts_ref,
                    method=cv2.RANSAC
                )

                if M is not None:
                    stabilized = cv2.warpAffine(
                        display_frame,
                        M,
                        (w,h)
                    )

        if len(stabilized.shape) == 2:
            stabilized = cv2.cvtColor(
                stabilized,
                cv2.COLOR_GRAY2BGR
            )

        ok, jpeg = cv2.imencode(
            '.jpg',
            stabilized,
            [int(cv2.IMWRITE_JPEG_QUALITY), JPEG_QUALITY]
        )

        if ok:
            with latest_frame_lock:
                latest_frame_bytes = jpeg.tobytes()
                latest_frame_id += 1


# MJPEG STREAM

def mjpeg_generator():
    last_frame_id = 0

    while not stop_event.is_set():
        with latest_frame_lock:
            frame_bytes = latest_frame_bytes
            frame_id = latest_frame_id

        if frame_bytes is None or frame_id == last_frame_id:
            time.sleep(0.005)
            continue

        last_frame_id = frame_id

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n'
               b'Cache-Control: no-store\r\n'
               b'X-Frame-Id: ' + str(frame_id).encode() + b'\r\n'
               b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' +
               frame_bytes + b'\r\n')


@app.route('/stream')
def stream():
    response = Response(
        mjpeg_generator(),
        mimetype='multipart/x-mixed-replace; boundary=frame',
        direct_passthrough=True,
    )
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"
    return response


@app.route('/frame.jpg')
def frame_jpg():
    with latest_frame_lock:
        frame_bytes = latest_frame_bytes
        frame_id = latest_frame_id

    if frame_bytes is None:
        return jsonify({"error": "No frame available"}), 503

    response = Response(frame_bytes, mimetype='image/jpeg', direct_passthrough=True)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["X-Accel-Buffering"] = "no"
    response.headers["X-Frame-Id"] = str(frame_id)
    return response


# MAIN
def main():
    LOG.info("Starting camera system...")

    # 1. Start camera FIRST
    start_camera()

    # 2. Small warm-up so sensor + grab loop stabilizes
    time.sleep(0.5)

    # 3. Start processing thread (ONLY ONCE)
    proc_thread = threading.Thread(
        target=processing_thread,
        daemon=True,
        name="processing_thread"
    )
    proc_thread.start()

    LOG.info("Processing thread started")

    # 4. Start MJPEG web server
    LOG.info("Starting web server on :8080")

    try:
        if waitress_serve is not None:
            waitress_serve(app, host='0.0.0.0', port=8080, threads=WAITRESS_THREADS)
        else:
            LOG.warning("waitress not installed, falling back to Flask built-in server")
            app.run(
                host='0.0.0.0',
                port=8080,
                threaded=True,
                use_reloader=False,
                debug=False
            )
    finally:
        # 5. Clean shutdown signal
        stop_event.set()

        LOG.info("Shutting down...")


if __name__ == "__main__":
    main()
