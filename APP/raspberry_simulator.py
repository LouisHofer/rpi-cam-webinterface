"""
Raspberry Pi Simulator - MJPEG Stream Server
Simulates a Raspberry Pi camera by reading a video file and serving it as MJPEG via Flask.
Starts from 27 seconds (video) and streams to the end of the video.
Compatible with existing camera reading code.

Usage:
    python raspberry_simulator.py --video "TEST.mp4" --port 8080 --fps 5
    
Then access the stream at: http://localhost:8080/stream
"""

import cv2
import threading
import time
import argparse
from pathlib import Path
from flask import Flask, Response, jsonify, request
import logging
from datetime import datetime

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# CONFIG
class Config:
    def __init__(self):
        self.video_file = None
        self.port = 8080
        self.host = "0.0.0.0"
        self.fps = 5
        self.lock = threading.Lock()
        self.start_time = 27  # seconds
        self.width = 1920
        self.height = 1080
        self.quality = 80  # JPEG quality (1-100)
        self.rotate_180 = False # Rotate frame 180 degrees like Raspberry Pi
        
config = Config()

# ==================== FLASK APP ====================
app = Flask(__name__)

# Global state for stream
class StreamState:
    def __init__(self):
        self.frame = None
        self.frame_count = 0
        self.fps_actual = 0
        self.running = False
        self.lock = threading.Lock()
        self.start_time_unix = None
        
stream_state = StreamState()

# VIDEO CAPTURE
class VideoSimulator:
    def __init__(self, video_path, start_time_sec= 27):
        self.video_path = video_path
        self.start_time_sec = start_time_sec
        self.cap = None
        self.fps_video = 5
        self.frame_delay = 1.0 / self.fps_video
        self.frame_index = 0
        self.running = False
        
    def initialize(self):
        """Initialize video capture"""
        self.cap = cv2.VideoCapture(str(self.video_path))
        if not self.cap.isOpened():
            logger.error(f"Failed to open video: {self.video_path}")
            return False
            
        # Get video properties
        self.fps_video = self.cap.get(cv2.CAP_PROP_FPS)
        total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        total_duration = total_frames / self.fps_video
        
        logger.info(f"Video loaded: {self.video_path}")
        logger.info(f"  - FPS: {self.fps_video}")
        logger.info(f"  - Total frames: {total_frames}")
        logger.info(f"  - Duration: {total_duration:.2f}s")
        
        # Seek to start time
        start_frame = int(self.start_time_sec * self.fps_video)
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)
        logger.info(f"  - Starting from frame {start_frame} ({self.start_time_sec}s)")
        
        self.frame_delay = 1.0 / self.fps_video
        return True
        
    def release(self):
        """Release video capture"""
        if self.cap:
            self.cap.release()
            logger.info("Video capture released")
            
    def read_frame(self):
        """Read next frame from video"""
        if not self.cap:
            return False, None
            
        ret, frame = self.cap.read()
        if ret:
            self.frame_index += 1
            
            # Resize if needed
            if config.width and config.height:
                frame = cv2.resize(frame, (config.width, config.height))
            
            # Rotate 180 degrees to match Raspberry Pi camera orientation
            #if config.rotate_180:
            #    frame = cv2.rotate(frame, cv2.ROTATE_180)
            
            return True, frame
        else:
            logger.warning("End of video or frame read error")
            return False, None

# CAPTURE THREAD 
video_simulator = None

def capture_thread_func():
    """Background thread: continuously read frames from video and update stream_state"""
    global video_simulator
    
    logger.info("Capture thread started")
    stream_state.running = True
    stream_state.start_time_unix = time.time()
    
    frame_count = 0
    last_fps_time = time.time()
    
    try:
        while stream_state.running:
            ret, frame = video_simulator.read_frame()
            
            if not ret:
                logger.info("Video ended → restarting from start frame")
                
                # Reset to start time WITHOUT reloading everything
                video_simulator.cap.set(
                    cv2.CAP_PROP_POS_FRAMES,
                    int(video_simulator.start_time_sec * video_simulator.fps_video)
                )
                continue
            
            # Update frame
            with stream_state.lock:
                stream_state.frame = frame
                stream_state.frame_count += 1
            
            frame_count += 1
            
            # Calculate actual FPS
            current_time = time.time()
            elapsed = current_time - last_fps_time
            if elapsed >= 1.0:
                stream_state.fps_actual = frame_count / elapsed
                frame_count = 0
                last_fps_time = current_time
                logger.debug(f"Actual FPS: {stream_state.fps_actual:.1f}, Frames: {stream_state.frame_count}")
            
            # Sleep to maintain video FPS
            time.sleep(video_simulator.frame_delay)
            
    except Exception as e:
        logger.error(f"Error in capture thread: {e}")
    finally:
        stream_state.running = False
        logger.info("Capture thread stopped")

# FLASK ROUTES
def generate_mjpeg():
    logger.info("MJPEG stream started")

    last_time = time.time()
    frame_interval = 0

    while stream_state.running:

        with config.lock:
            fps = max(1, config.fps)

        frame_interval = 1.0 / fps
        now = time.time()

        sleep_time = frame_interval - (now - last_time)

        if sleep_time > 0:
            time.sleep(sleep_time)
            continue

        # FIX: advance by fixed step (prevents drift)
        last_time += frame_interval

        with stream_state.lock:
            frame = stream_state.frame

        if frame is None:
            time.sleep(0.01)
            continue

        ret, buffer = cv2.imencode(
            '.jpg',
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, config.quality]
        )

        if not ret:
            continue

        frame_bytes = buffer.tobytes()

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n'
            b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' +
            frame_bytes + b'\r\n'
        )

    logger.info("MJPEG stream started")

    last_time = time.time()

    while stream_state.running:

        with config.lock:
            fps = max(1, config.fps)

        frame_interval = 1.0 / fps
        now = time.time()

        sleep_time = frame_interval - (now - last_time)
        if sleep_time > 0:
            time.sleep(sleep_time)
            continue

        last_time = time.time()

        with stream_state.lock:
            frame = stream_state.frame

        if frame is None:
            time.sleep(0.01)
            continue

        ret, buffer = cv2.imencode(
            '.jpg',
            frame,
            [cv2.IMWRITE_JPEG_QUALITY, config.quality]
        )

        if not ret:
            continue

        frame_bytes = buffer.tobytes()

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n'
            b'Content-Length: ' + str(len(frame_bytes)).encode() + b'\r\n\r\n' +
            frame_bytes + b'\r\n'
        )

@app.route('/stream')
def stream():
    """Main MJPEG stream endpoint"""
    return Response(
        generate_mjpeg(),
        mimetype='multipart/x-mixed-replace; boundary=frame',
        headers={'Cache-Control': 'no-cache, no-store, must-revalidate'}
    )

@app.route('/set_fps', methods=['GET', 'POST'])
def set_fps():
    try:
        # Support both GET and JSON POST
        fps = request.args.get('fps', type=int)

        if fps is None and request.is_json:
            data = request.get_json(silent=True) or {}
            fps = data.get("fps")

        if fps is None:
            return jsonify({
                "status": "error",
                "msg": "missing fps"
            }), 400

        fps = int(fps)

        if not (1 <= fps <= 60):
            return jsonify({
                "status": "error",
                "msg": "fps must be 1–60",
                "fps": config.fps
            }), 400

        with config.lock:
            config.fps = fps

        logger.info(f"Output FPS set to {fps}")

        return jsonify({
            "status": "ok",
            "fps": fps
        })

    except Exception as e:
        logger.error(f"Error setting FPS: {e}")
        return jsonify({
            "status": "error",
            "msg": str(e)
        }), 500

@app.route('/status')
def status():
    """Get simulator status"""
    return jsonify({
        "status": "running" if stream_state.running else "stopped",
        "frame_count": stream_state.frame_count,
        "fps_actual": round(stream_state.fps_actual, 1),
        "fps_output": config.fps,
        "video_file": config.video_file,
        "uptime": round(time.time() - stream_state.start_time_unix) if stream_state.start_time_unix else 0
    })

@app.route('/health')
def health():
    """Health check endpoint"""
    return jsonify({"status": "healthy" if stream_state.running else "not_running"}), 200

#  MAIN 

def main():
    """Main entry point"""
    global video_simulator
    
    parser = argparse.ArgumentParser(
        description='Raspberry Pi Camera Simulator - MJPEG Stream Server',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python raspberry_simulator.py --video video.mp4
  python raspberry_simulator.py --video video.mp4 --port 8080 --fps 5 --start 27 # Start from 27 seconds
      """
    )
    
    parser.add_argument(
        '--video', 
        type=str,
        required=True,
        help='Path to video file (required)'
    )
    parser.add_argument(
        '--port',
        type=int,
        default=8080,
        help='Flask server port (default: 8080)'
    )
    parser.add_argument(
        '--fps',
        type=int,
        default=5,
        help='Output stream FPS (default: 5)'
    )
    parser.add_argument(
        '--start',
        type=float,
        default=27,
        help='Start time in seconds (default: 27)'
    )
    parser.add_argument(
        '--width',
        type=int,
        default=1920,
        help='Frame width (default: 1920)'
    )
    parser.add_argument(
        '--height',
        type=int,
        default=1080,
        help='Frame height (default: 1080)'
    )
    parser.add_argument(
        '--quality',
        type=int,
        default=80,
        help='JPEG quality 1-100 (default: 80)'
    )
    parser.add_argument(
        '--no-rotate',
        action='store_true',
        help='Do not rotate frame 180 degrees'
    )
    parser.add_argument(
        '--host',
        type=str,
        default='0.0.0.0',
        help='Flask host address (default: 0.0.0.0)'
    )
    parser.add_argument(
        '--debug',
        action='store_true',
        help='Enable debug logging'
    )
    
    args = parser.parse_args()
    
    # Update config
    config.video_file = args.video
    config.port = args.port
    config.fps = args.fps
    config.start_time = args.start
    config.width = args.width
    config.height = args.height
    config.quality = args.quality
    config.host = args.host
    config.rotate_180 = not args.no_rotate
    
    if args.debug:
        logger.setLevel(logging.DEBUG)
    
    # Check video file exists
    video_path = Path(args.video)
    if not video_path.exists():
        # Try to find it in the workspace
        workspace_path = Path(__file__).parent / args.video
        if workspace_path.exists():
            video_path = workspace_path
        else:
            logger.error(f"Video file not found: {args.video}")
            return 1
    
    logger.info("=" * 60)
    logger.info("Raspberry Pi Camera Simulator - MJPEG Stream Server")
    logger.info("=" * 60)
    logger.info(f"Video: {video_path}")
    logger.info(f"Start time: {config.start_time}s")
    logger.info(f"Output resolution: {config.width}x{config.height}")
    logger.info(f"Output FPS: {config.fps}")
    logger.info(f"JPEG Quality: {config.quality}")
    logger.info(f"Rotate 180°: {config.rotate_180}")
    logger.info("=" * 60)
    
    # Initialize video simulator
    video_simulator = VideoSimulator(video_path, args.start)
    if not video_simulator.initialize():
        logger.error("Failed to initialize video simulator")
        return 1
    
    # Start capture thread
    capture_thread = threading.Thread(target=capture_thread_func, daemon=True)
    capture_thread.start()
    
    # Give capture thread time to start
    time.sleep(0.5)
    
    # Start Flask server
    try:
        logger.info(f"Starting Flask server on {config.host}:{config.port}")
        logger.info(f"Stream URL: http://localhost:{config.port}/stream")
        logger.info(f"Status URL: http://localhost:{config.port}/status")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 60)
        
        app.run(
            host=config.host,
            port=config.port,
            debug=False,
            threaded=True,
            use_reloader=False
        )
    except KeyboardInterrupt:
        logger.info("\nShutdown signal received")
    finally:
        stream_state.running = False
        if video_simulator:
            video_simulator.release()
        logger.info("Simulator stopped")

if __name__ == '__main__':
    exit(main())
