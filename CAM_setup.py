import cv2
import numpy as np
import json
import os
import statistics
from pypylon import pylon
import serial  # pyserial library
import time
import threading
from tkinter import filedialog, messagebox, ttk
import serial.tools.list_ports
import tkinter as tk


# --- Global config ---
config = {}
CONFIG_FILE = ""
NUM_DIGITS = 4
num_decimal_points = 3
STABLE_FRAMES_BEFORE_READING = 6
FRAME_SPACING_BETWEEN_READINGS = 4
SERIAL_PORT = "COM9"
bbox_selection_complete = False
selected_points = []
start_point = None
end_point = None


digit_segments = ['a', 'b', 'c', 'd', 'e', 'f', 'g']
point_segments = ['p', 'q', 'r', 's', 't'][:num_decimal_points]
minus_segments = ['m']

segments_to_digit_map = {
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
    frozenset([]):'e'
}
minus_sign = {'m'}
decimal_points = {'p', 'q', 'r', 's','t'}

# --- Global variables for setup and data storage ---
digit_segments_points = []
minus_points = {}
point_points = {}
setup_mode = True
setup_phase = "digit_segments"  # stages: digit_segments, minus_segments, point_segments, done
current_digit = 0
current_segment_index = 0
current_points_collected = []
value_history = []
config_preview = False
setup_done = False
message_to_display = None
message_display_counter = 0
MESSAGE_DISPLAY_FRAMES = 60  # Show for ~1.3 seconds at 45 FPS

# --- Initialize empty data structures ---
def initialize_segment_data():
    global digit_segments_points, minus_points, point_points
    global start_point, end_point

    digit_segments_points = [{seg: [] for seg in digit_segments} for _ in range(NUM_DIGITS)]
    minus_points.clear()
    minus_points.update({seg: [] for seg in minus_segments})
    point_points.clear()
    point_points.update({seg: [] for seg in point_segments})


# --- Load config from file ---
def load_config():
    global digit_segments_points, minus_points, point_points
    global start_point, end_point
    global NUM_DIGITS, num_decimal_points

    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            config = json.load(f)

        NUM_DIGITS = config.get("num_digits", NUM_DIGITS)
        num_decimal_points = config.get("num_decimal_points", num_decimal_points)

        # digits
        digit_segments_points[:] = [
            {seg: [tuple(pt) for pt in d.get(seg, [])] for seg in digit_segments}
            for d in config.get("digits", [])
        ]

        # minus
        minus_points.update({
            seg: [tuple(pt) for pt in config.get("minus", {}).get(seg, [])]
            for seg in minus_segments
        })

        # points
        point_points.update({
            seg: [tuple(pt) for pt in config.get("points", {}).get(seg, [])]
            for seg in point_segments
        })

        # ROI points
        roi_config = config.get("roi", {})
        start_point = tuple(roi_config.get("start_point")) if roi_config.get("start_point") else None
        print(f"startpoint loaded: {start_point}")
        end_point = tuple(roi_config.get("end_point")) if roi_config.get("end_point") else None
        print(f"endpoint loaded: {end_point}")

        return True
    else:
        initialize_segment_data()
        return False


def gui_config_loader():
    global config, CONFIG_FILE, NUM_DIGITS, num_decimal_points
    global STABLE_FRAMES_BEFORE_READING, FRAME_SPACING_BETWEEN_READINGS
    global SERIAL_PORT, point_segments
    global start_point, end_point

    def auto_save_config(*args):
        try:
            updated_fields = {
                "num_digits": int(num_digits_var.get()),
                "num_decimal_points": int(decimal_points_var.get()),
                "stable_frames_before_reading": int(stable_frames_before_reading_var.get()),
                "frame_spacing_between_readings": int(frame_spacing_var.get()),
            }

            # Only include ROI if valid
            if start_point is not None and end_point is not None:
                updated_fields["roi"] = {
                    "start_point": start_point,
                    "end_point": end_point
                }

            if CONFIG_FILE and os.path.exists(CONFIG_FILE):
                # Re-load latest version of config to avoid overwriting
                with open(CONFIG_FILE, "r") as f:
                    current_config = json.load(f)

                # Update only selected fields
                current_config.update(updated_fields)

                # Write updated config
                with open(CONFIG_FILE, "w") as f:
                    json.dump(current_config, f, indent=4)

                status_var.set(f"Autosaved to: {os.path.basename(CONFIG_FILE)}")
                root.after(2500, lambda: status_var.set(""))

        except ValueError:
            # Silent fail on input errors
            pass
        except Exception as e:
            print(f"Autosave failed: {e}")

    def load_file_and_update_fields(file_path):
        global config, CONFIG_FILE, NUM_DIGITS, num_decimal_points, STABLE_FRAMES_BEFORE_READING, FRAME_SPACING_BETWEEN_READINGS, SERIAL_PORT, point_segments, start_point, end_point

        if not file_path or not os.path.exists(file_path):
            return
        try:
            with open(file_path, "r") as f:
                loaded = json.load(f)
            config.update(loaded)
            CONFIG_FILE = file_path

            num_digits_var.set(str(loaded.get("num_digits", NUM_DIGITS)))
            decimal_points_var.set(str(loaded.get("num_decimal_points", num_decimal_points)))
            stable_frames_before_reading_var.set(
                str(loaded.get("stable_frames_before_reading", STABLE_FRAMES_BEFORE_READING)))
            frame_spacing_var.set(str(loaded.get("frame_spacing_between_readings", FRAME_SPACING_BETWEEN_READINGS)))
            manual_config_name_var.set(file_path)
            file_var.set(file_path)
            status_var.set(f"Loaded config: {os.path.basename(file_path)}")
            roi = loaded.get("roi", {})
            start_point = tuple(roi.get("start_point", (0, 0)))
            end_point = tuple(roi.get("end_point", (0, 0)))

        except Exception as e:
            messagebox.showerror("Error", f"Could not load config file:\n{e}")

    def submit():
        global config, CONFIG_FILE, NUM_DIGITS, num_decimal_points, STABLE_FRAMES_BEFORE_READING, FRAME_SPACING_BETWEEN_READINGS, SERIAL_PORT, point_segments, start_point, end_point

        selected_file = file_var.get().strip()
        selected_port = port_var.get().strip()
        manual_config_name = manual_config_name_var.get().strip()

        if selected_file and os.path.exists(selected_file):
            try:
                with open(selected_file, "r") as f:
                    loaded = json.load(f)

                CONFIG_FILE = selected_file

                # Update only basic config parameters
                NUM_DIGITS = int(loaded.get("num_digits", 4))
                num_decimal_points = int(loaded.get("num_decimal_points", 3))
                STABLE_FRAMES_BEFORE_READING = int(loaded.get("stable_frames_before_reading", 6))
                FRAME_SPACING_BETWEEN_READINGS = int(loaded.get("frame_spacing_between_readings", 4))
                point_segments = ['p', 'q', 'r', 's', 't'][:num_decimal_points]
                roi = loaded.get("roi", {})
                start_point = tuple(roi.get("start_point", (0, 0)))
                end_point = tuple(roi.get("end_point", (0, 0)))

                # Only load segment points if they exist in the file
                if "digits" in loaded and "minus" in loaded and "points" in loaded:
                    # Load segment points but DO NOT initialize_segment_data beforehand
                    global digit_segments_points, minus_points, point_points
                    digit_segments_points[:] = [
                        {seg: [tuple(pt) for pt in d.get(seg, [])] for seg in digit_segments}
                        for d in loaded.get("digits", [])
                    ]
                    minus_points.clear()
                    minus_points.update(
                        {seg: [tuple(pt) for pt in loaded.get("minus", {}).get(seg, [])] for seg in minus_segments})
                    point_points.clear()
                    point_points.update(
                        {seg: [tuple(pt) for pt in loaded.get("points", {}).get(seg, [])] for seg in
                         point_segments})
                else:
                    # If segment data missing, maybe initialize or warn
                    initialize_segment_data()
                    messagebox.showwarning("Warning", "Segment point data missing in config file.")

            except Exception as e:
                messagebox.showerror("Error", f"Failed to load JSON config:\n{e}")
                return
        else:
            try:
                # Manual entry case — update config only, do not reset segment points
                NUM_DIGITS = int(num_digits_var.get())
                num_decimal_points = int(decimal_points_var.get())
                STABLE_FRAMES_BEFORE_READING = int(stable_frames_before_reading_var.get())
                FRAME_SPACING_BETWEEN_READINGS = int(frame_spacing_var.get())
                point_segments = ['p', 'q', 'r', 's', 't'][:num_decimal_points]

                config = {
                    "num_digits": NUM_DIGITS,
                    "num_decimal_points": num_decimal_points,
                    "stable_frames_before_reading": STABLE_FRAMES_BEFORE_READING,
                    "frame_spacing_between_readings": FRAME_SPACING_BETWEEN_READINGS,
                    "roi": {
                        "start_point": start_point,
                        "end_point": end_point
                    }
                }

                CONFIG_FILE = manual_config_name if manual_config_name else "manual_config_entry.json"

                with open(CONFIG_FILE, "w") as f:
                    json.dump(config, f, indent=4)

            except ValueError:
                messagebox.showerror("Error", "Please enter valid numeric values.")
                return

        if not selected_port:
            messagebox.showerror("Error", "Please select a valid serial port.")
            return

        SERIAL_PORT = selected_port
        root.destroy()

    # --- GUI ---
    root = tk.Tk()
    root.title("Load or Create Configuration")

    status_var = tk.StringVar()
    tk.Label(root, textvariable=status_var, fg="green").pack(pady=(5, 0))

    # File Picker
    tk.Label(root, text="Select JSON Config File (or leave empty to enter manually):").pack(pady=(10, 0))
    file_frame = tk.Frame(root)
    file_var = tk.StringVar()
    tk.Entry(file_frame, textvariable=file_var, width=120).pack(side=tk.LEFT, padx=5)
    tk.Button(file_frame, text="Browse", command=lambda: load_file_and_update_fields(
        filedialog.askopenfilename(
            title="Select Configuration JSON File",
            filetypes=[("JSON Files", "*.json")],
        )
    )).pack(side=tk.LEFT)
    file_frame.pack(pady=5)

    # Manual Config Frame
    manual_frame = tk.LabelFrame(root, text="Manual Config (if no file selected) or Autoupdate when selected")
    manual_frame.pack(padx=10, pady=10, fill="both")

    def add_labeled_entry(parent, label, var, default):
        frame = tk.Frame(parent)
        tk.Label(frame, text=label, width=35, anchor='w').pack(side=tk.LEFT, padx=5)
        entry = tk.Entry(frame, textvariable=var, width=75)
        entry.insert(0, str(default))
        entry.pack(side=tk.LEFT)
        entry.bind("<FocusOut>", lambda e: auto_save_config())  # Save on leaving field
        frame.pack(anchor='w', padx=5, pady=2)
        return entry

    # Input Vars
    num_digits_var = tk.StringVar()
    decimal_points_var = tk.StringVar()
    stable_frames_before_reading_var = tk.StringVar()
    frame_spacing_var = tk.StringVar()
    read_burst_interval_var = tk.StringVar()
    read_burst_count_var = tk.StringVar()
    stream_enabled_var = tk.StringVar()
    stream_method_var = tk.StringVar()
    stream_host_var = tk.StringVar()
    stream_port_var = tk.StringVar()
    stream_fps_var = tk.StringVar()
    stream_quality_var = tk.StringVar()
    manual_config_name_var = tk.StringVar(value="")

    # Trace auto-save on typing
    for var in [num_digits_var, decimal_points_var, stable_frames_before_reading_var, frame_spacing_var,
               read_burst_interval_var, read_burst_count_var, stream_enabled_var, stream_method_var,
               stream_host_var, stream_port_var, stream_fps_var, stream_quality_var]:
        var.trace_add("write", auto_save_config)

    add_labeled_entry(manual_frame, "Number of Digits:", num_digits_var, NUM_DIGITS)
    add_labeled_entry(manual_frame, "Decimal Points:", decimal_points_var, num_decimal_points)
    add_labeled_entry(manual_frame, "Stable Frames before Reading:", stable_frames_before_reading_var, STABLE_FRAMES_BEFORE_READING)
    add_labeled_entry(manual_frame, "Frame Spacing:", frame_spacing_var, FRAME_SPACING_BETWEEN_READINGS)
    add_labeled_entry(manual_frame, "Read Burst Interval (s):", read_burst_interval_var, 0.2)
    add_labeled_entry(manual_frame, "Read Burst Count:", read_burst_count_var, 6)
    add_labeled_entry(manual_frame, "Stream Enabled (True/False):", stream_enabled_var, "True")
    add_labeled_entry(manual_frame, "Stream Method (udp):", stream_method_var, "udp")
    add_labeled_entry(manual_frame, "Stream Host:", stream_host_var, "239.0.0.1")
    add_labeled_entry(manual_frame, "Stream Port:", stream_port_var, 5000)
    add_labeled_entry(manual_frame, "Stream FPS:", stream_fps_var, 5)
    add_labeled_entry(manual_frame, "Stream Quality:", stream_quality_var, 80)
    add_labeled_entry(manual_frame, "Manual Config File Name (add .json):", manual_config_name_var, "")

    # Serial Port Dropdown
    tk.Label(root, text="Select Serial Port:").pack(pady=(10, 0))
    port_var = tk.StringVar()
    available_ports = [port.device for port in serial.tools.list_ports.comports()]
    if not available_ports:
        available_ports = ["COM9"]
    port_dropdown = ttk.Combobox(root, textvariable=port_var, values=available_ports, state="readonly")
    port_dropdown.pack(pady=5)
    port_dropdown.current(0)

    # Submit Button
    tk.Button(root, text="Load/Create Config", command=submit).pack(pady=15)

    def on_closing():
        root.destroy()
        os._exit(0)

    root.protocol("WM_DELETE_WINDOW", on_closing)
    root.mainloop()


gui_config_loader()
print (f" n{NUM_DIGITS} dec {num_decimal_points} fpr:{STABLE_FRAMES_BEFORE_READING}  fpb{FRAME_SPACING_BETWEEN_READINGS}")
# Set up serial port to TYP1 Adaptor
ser = serial.Serial(SERIAL_PORT, 115200, timeout=1)
latest_mean_value = None
latest_std_dev = None
operation_complete = False

# Get the transport layer factory.
factory = pylon.TlFactory.GetInstance()
# Get all attached devices
devices = factory.EnumerateDevices()
print(f"Found {len(devices)} Basler camera.")
for i, dev in enumerate(devices):
    print(f"[{i}] {dev.GetFriendlyName()}")

MAX_FEATURES = 200
QUALITY_LEVEL = 0.01
MIN_DISTANCE = 8
REQUIRED_STABLE_READINGS = 6       # Number of readings to collect

frame_index_counter = 0
last_final_str = None
last_change_frame = None
calibration_mode = False
calibration_phase = "up"  # "up" to find 8, "down" to find 0
threshold_up = 0
threshold_down = 255
found_8_threshold = None
found_0_threshold = None

waiting_for_stable_display = True
stable_counter = 0
last_stable_string = None

reading_frame_timer = 0
collected_readings = []
current_frame_reading_buffer = [[] for _ in range(NUM_DIGITS)]

def listen_serial():
    global latest_mean_value, latest_std_dev, operation_complete

    while True:
        if ser.in_waiting:
            data = ser.readline().decode('utf-8', errors='ignore').strip().upper()

            if data == 'READ?':
                operation_complete = False  # New read triggered, reset flag
                latest_mean_value = None
                latest_std_dev = None
                trigger_read_event.set()
                print("READ ? Received")

            elif data == 'STAT:MEAN?':
                print("STAT:MEAN? Received")
                operation_complete = False
                latest_mean_value = None
                trigger_read_event.set()
                start_time = time.time()
                while not operation_complete and (time.time() - start_time < 30):
                    time.sleep(0.1)

                if latest_mean_value is not None and operation_complete:
                    ser.write(f"{latest_mean_value:.6f}\n".encode())
                    latest_mean_value = None

                else:
                    ser.write(b"NO DATA\n")

            elif data == 'STAT:STDDEV?':
                print("STAT:STDDEV? Received")
                #trigger_read_event.set()
                start_time = time.time()
                while not operation_complete and (time.time() - start_time < 30):
                    time.sleep(0.1)

                if latest_std_dev is not None and operation_complete:
                    ser.write(f"{latest_std_dev:.6f}\n".encode())
                    latest_std_dev = None

                else:
                    ser.write(b"NO DATA\n")

            elif data == '*OPC?':
                ser.write(b"1\n" if operation_complete else b"0\n")
                print("*OPC? Received")

            elif data == '*IDN?':
                ser.write(b'KOSLeseCam\n')
                print("*IDN? Received")

def save_config():
    config = {
        "num_digits": NUM_DIGITS,
        "num_decimal_points": num_decimal_points,
        "stable_frames_before_reading": STABLE_FRAMES_BEFORE_READING,
        "read_burst": {
            "interval_s": 0.2,
            "count": 6
        },
        "digits": [
            {seg: list(pt) for seg, pt in d.items()}
            for d in digit_segments_points
        ],
        "minus": {seg: list(pt) for seg, pt in minus_points.items()},
        "points": {seg: list(pt) for seg, pt in point_points.items()},
        "roi": {
            "start_point": list(start_point) if start_point else None,
            "end_point": list(end_point) if end_point else None
        },
        "stream": {
            "enabled": True,
            "method": "udp",
            "host": "239.0.0.1",
            "port": 5000,
            "fps": 5,
            "quality": 80
        }
    }

    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f, indent=2)

    print(f"Configuration saved to {CONFIG_FILE}.")

def draw_polygons(img):

    for d in range(min(NUM_DIGITS, len(digit_segments_points))):
        for seg, pt in digit_segments_points[d].items():
            if pt:
                cv2.circle(img, pt[0], 10, (0, 255, 255), -1)

    for seg, pt_list in minus_points.items():
        if pt_list:
            cv2.circle(img, pt_list[0], 10, (0, 255, 0), -1)

    for seg, pt_list in point_points.items():
        if pt_list:
            cv2.circle(img, pt_list[0], 10, (255, 0, 255), -1)


def recognize(gray, segment_points, threshold, box_size=10):
    active_segs = []
    for seg, pt_list in segment_points.items():
        if not pt_list:
            continue
        x, y = pt_list[0]
        x1 = max(0, x - box_size)
        y1 = max(0, y - box_size)
        x2 = min(gray.shape[1], x + box_size)
        y2 = min(gray.shape[0], y + box_size)
        roi = gray[y1:y2, x1:x2]
        mean_val = np.mean(roi)
        if mean_val < threshold:
            active_segs.append(seg)

    if minus_sign.intersection(active_segs):
        return '-'
    if any(dp in active_segs for dp in decimal_points):
        return '.'

    return segments_to_digit_map.get(frozenset(active_segs), '?')


def on_mouse(event, x, y, flags, param):
    global current_digit, current_segment_index, setup_phase, setup_done
    global selected_points, bbox_selection_complete, start_point, end_point

    if setup_done or event != cv2.EVENT_LBUTTONDOWN:
        return

    # Scale mouse position back to original resolution
    scale = 2.0  # same as inverse of fx, fy used in resize
    x_orig = int(x * scale)
    y_orig = int(y * scale)
    pt = (x_orig, y_orig)

    print(f"Click at scaled-down ({x}, {y}) mapped to original {pt}")

    # Bounding box selection before setup
    if not bbox_selection_complete:
        if len(selected_points) < 2:
            selected_points.append((x, y))
            print(f"Selected point {len(selected_points)}: ({x}, {y})")
        if len(selected_points) == 2:
            x1, y1 = selected_points[0]
            x2, y2 = selected_points[1]
            start_point = (min(x1, x2), min(y1, y2))
            end_point = (max(x1, x2), max(y1, y2))
            bbox_selection_complete = True
            print(f"Bounding box for stabilization defined from {start_point} to {end_point}")
        return

    pt = (x, y)

    if setup_phase == "digit_segments":
        seg = digit_segments[current_segment_index]
        pt = (int(x * scale), int(y * scale))
        digit_segments_points[current_digit][seg] = [pt]
        print(f"Digit {current_digit+1} segment '{seg}' point saved at {pt}")
        current_segment_index += 1
        if current_segment_index >= len(digit_segments):
            current_segment_index = 0
            current_digit += 1
            if current_digit >= NUM_DIGITS:
                setup_phase = "minus_segments"
                print("All digit segments done. Starting minus sign setup.")
    elif setup_phase == "minus_segments":
        pt = (int(x * scale), int(y * scale))
        minus_points[minus_segments[0]] = [pt]
        print(f"Minus point saved at {pt}")
        setup_phase = "point_segments"
    elif setup_phase == "point_segments":
        pt = (int(x * scale), int(y * scale))
        seg = point_segments[current_segment_index]
        point_points[seg].append(pt)
        current_segment_index += 1

        if current_segment_index >= len(point_segments):
            setup_done = True
            print("Setup complete! Press ESC to finish and save.")

def is_minus_active(gray, threshold, box_size=10):
    for pt in minus_points.get('m', []):
        x, y = pt
        x1 = max(0, x - box_size)
        y1 = max(0, y - box_size)
        x2 = min(gray.shape[1], x + box_size)
        y2 = min(gray.shape[0], y + box_size)
        roi = gray[y1:y2, x1:x2]
        mean_val = np.mean(roi)
        if mean_val < threshold:
            return True
    return False

def is_zero_like(s):
    # Accept only if all characters are 0, 'e', or '?'
    return all(c in ('0', 'e', '?') for c in s)

# Assume recognize, digit_segments_points, NUM_DIGITS, NonBlockingPopup are already defined elsewhere

final_str_history = []  # Global history of up to 100 values
float_values_buffer = []  # Collects 100 float readings per digit scan
trigger_read_event = threading.Event()

# --- Main function ---
def main():
    global setup_mode, setup_phase, current_digit, current_segment_index
    global current_points_collected, config_preview, setup_done
    global bbox_selection_complete, start_point, end_point
    global latest_mean_value, latest_std_dev, operation_complete
    global frame_index_counter, last_final_str, last_change_frame
    global waiting_for_stable_display, stable_counter, last_stable_string
    global reading_frame_timer, collected_readings
    global calibration_mode,calibration_phase, threshold_up, threshold_down,found_8_threshold,found_0_threshold
    global message_to_display, message_display_counter, MESSAGE_DISPLAY_FRAMES

    camera = pylon.InstantCamera(pylon.TlFactory.GetInstance().CreateFirstDevice())
    camera.Open()
    camera.StartGrabbing(pylon.GrabStrategy_LatestImageOnly)

    converter = pylon.ImageFormatConverter()
    converter.OutputPixelFormat = pylon.PixelType_BGR8packed
    converter.OutputBitAlignment = pylon.OutputBitAlignment_MsbAligned

    serial_thread = threading.Thread(target=listen_serial, daemon=True)
    serial_thread.start()

    # Load existing config or initialize
    if load_config():
        print("Configuration loaded.")
        setup_mode = False
        setup_done = False
        config_preview = True
    else:
        message_to_display = "No configuration found. Starting setup mode."
        message_display_counter = MESSAGE_DISPLAY_FRAMES
        initialize_segment_data()
        setup_mode = True
        setup_done = False
        setup_phase = "digit_segments"
        current_digit = 0
        current_segment_index = 0
        current_points_collected.clear()

    cv2.namedWindow("Align Multimeter", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("Align Multimeter", 1930, 1089)
    cv2.setMouseCallback("Align Multimeter", on_mouse)

   # Wait for bounding box selection
    while not bbox_selection_complete:
        if camera.IsGrabbing():
            grabResult = camera.RetrieveResult(5000, pylon.TimeoutHandling_ThrowException)
            if grabResult.GrabSucceeded():
                image = converter.Convert(grabResult)
                preview = image.GetArray()

                # Convert grayscale to BGR (if needed)
                if len(preview.shape) == 2:
                    preview = cv2.cvtColor(preview, cv2.COLOR_GRAY2BGR)

                # Ensure it's a writable copy
                preview = np.array(preview, copy=True)
                preview = cv2.rotate(preview, cv2.ROTATE_180) #rotate camera

                ret = True
            else:
                ret = False
            grabResult.Release()
        else:
            ret = False

        preview_copy = preview.copy()

        if len(selected_points) == 1:
            cv2.circle(preview_copy, selected_points[0], 5, (0, 255, 0), -1)
        elif len(selected_points) == 2:
            cv2.rectangle(preview_copy, selected_points[0], selected_points[1], (255, 0, 0), 2)

        cv2.putText(preview_copy, "Click two points to define label ROI for stabilization",
                    (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 3)
        cv2.imshow("Align Multimeter", preview_copy)

        if cv2.waitKey(1) & 0xFF == 27:
            print("Cancelled.")
            camera.StopGrabbing()
            camera.Close()
            cv2.destroyAllWindows()
            return

    for i in range(100, 0, -1):
        if camera.IsGrabbing():
            grabResult = camera.RetrieveResult(5000, pylon.TimeoutHandling_ThrowException)
            if grabResult.GrabSucceeded():
                image = converter.Convert(grabResult)
                preview = image.GetArray()
                preview = cv2.rotate(preview, cv2.ROTATE_180)
                ret = True
            else:
                ret = False
            grabResult.Release()
        else:
            ret = False

        if not ret:
            continue
        preview_copy = preview.copy()
        if config_preview:
            draw_polygons(preview_copy)
            cv2.putText(preview_copy, "Preview: Actual config ", (20, 120),
                        cv2.FONT_HERSHEY_SIMPLEX, 2, (255, 255, 0), 3)

        cv2.putText(preview_copy, f"Align multimeter... Capturing in {round(i/10)}s", (20, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 0, 255), 3)

        cv2.imshow("Align Multimeter", preview_copy)
        cv2.waitKey(100)
    cv2.destroyWindow("Align Multimeter")
    if camera.IsGrabbing():
        grabResult = camera.RetrieveResult(5000, pylon.TimeoutHandling_ThrowException)
        if grabResult.GrabSucceeded():
            image = converter.Convert(grabResult)
            ref_frame = image.GetArray()
            ref_frame = cv2.rotate(ref_frame, cv2.ROTATE_180)
            grabResult.Release()
        else:
            print("Error: Could not capture reference frame.")
            grabResult.Release()
            camera.StopGrabbing()
            camera.Close()
            return
    else:
        print("Camera not grabbing.")
        camera.StopGrabbing()
        camera.Close()
        return

    if not ret:
        message_to_display = "Error: Could not capture reference frame."
        message_display_counter = MESSAGE_DISPLAY_FRAMES
        camera.StopGrabbing()
        camera.Close()
        return
    ref_gray = cv2.cvtColor(ref_frame, cv2.COLOR_BGR2GRAY)
    features_ref = cv2.goodFeaturesToTrack(ref_gray, maxCorners=MAX_FEATURES, qualityLevel=QUALITY_LEVEL, minDistance=MIN_DISTANCE)
    if features_ref is not None:
        features_ref = np.float32(features_ref)
    else:
        features_ref = None
    ref_frame_gray = ref_gray.copy()
    height, width = ref_frame.shape[:2]

    if len(selected_points) < 2:
        message_to_display = "Error: Bounding box not properly selected."
        message_display_counter = MESSAGE_DISPLAY_FRAMES
        camera.StopGrabbing()
        camera.Close()

        return

    color = (255, 0, 0)  # Blue rectangle
    thickness = 3  # Thickness in pixels

    cv2.namedWindow("Symbol Recognition")
    cv2.createTrackbar("Threshold", "Symbol Recognition", 100, 255, lambda x: None)
    cv2.setMouseCallback("Symbol Recognition", on_mouse)

    config_saved = False

    # To collect 100 readings
    brightness_history = [[] for _ in range(NUM_DIGITS)]  # stores recognized digit chars over frames

    # === Prepare reference ORB features ===
    orb = cv2.ORB_create(500)
    kp_ref, des_ref = orb.detectAndCompute(ref_gray, None)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)

    collected_readings = [] # Initialize

    while True:
        if camera.IsGrabbing():
            grabResult = camera.RetrieveResult(5000, pylon.TimeoutHandling_ThrowException)
            if grabResult.GrabSucceeded():
                image = converter.Convert(grabResult)
                frame = image.GetArray()
                frame = cv2.rotate(frame, cv2.ROTATE_180)
                ret = True
            else:
                ret = False
            grabResult.Release()
        else:
            ret = False

        if not ret:
            break
        # --- Stabilization ---
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Match template in the current gray frame
        kp_cur, des_cur = orb.detectAndCompute(gray, None)

        if des_cur is not None and des_ref is not None:
            matches = bf.match(des_ref, des_cur)
            matches = sorted(matches, key=lambda x: x.distance)

            if len(matches) > 10:
                pts_ref = np.float32([kp_ref[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
                pts_cur = np.float32([kp_cur[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)

                # Estimate affine transform (allows rotation + translation)
                matrix, inliers = cv2.estimateAffinePartial2D(pts_cur, pts_ref)

                if matrix is not None:
                    stabilized_frame = cv2.warpAffine(frame, matrix, (width, height))
                else:
                    stabilized_frame = frame.copy()
            else:
                stabilized_frame = frame.copy()
        else:
            stabilized_frame = frame.copy()

        display = stabilized_frame.copy()
        gray_stabilized = cv2.cvtColor(stabilized_frame, cv2.COLOR_BGR2GRAY)

        key = cv2.waitKey(1) & 0xFF

        if key == ord('y') or key == ord('Y'):
            message_to_display = "Reconfiguring polygons..."
            message_display_counter = MESSAGE_DISPLAY_FRAMES
            # === Reset everything cleanly for fresh setup ===
            setup_mode = True
            setup_done = False
            config_preview = False
            setup_phase = "digit_segments"
            current_digit = 0
            current_segment_index = 0
            current_points_collected.clear()
            initialize_segment_data()

        elif key == ord('n') or key == ord('N'):
            message_to_display = "Continuing with current config."
            message_display_counter = MESSAGE_DISPLAY_FRAMES
            setup_mode = False
            config_preview = False
            setup_done = True
            message_to_display = "Starting automatic lighting calibration..."
            message_display_counter = MESSAGE_DISPLAY_FRAMES
            calibration_mode = True
            calibration_phase = "up"
            threshold_up = 50
            threshold_down = 255
            found_8_threshold = None
            found_0_threshold = None
            continue

        elif key == ord('c') or key == ord('C'):
            message_to_display = "Starting automatic lighting calibration..."
            message_display_counter = MESSAGE_DISPLAY_FRAMES
            calibration_mode = True
            calibration_phase = "up"
            threshold_up = 50
            threshold_down = 255
            found_8_threshold = None
            found_0_threshold = None

        # Draw polygons and instructions
        if config_preview:
            draw_polygons(display)
            cv2.putText(display, "New Setup for this Multimeter needed ? (Y/N)", (20, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 3)
        elif setup_mode and not setup_done:
            # Show instructions for setup
            cv2.putText(display, f"Setup phase: {setup_phase}", (20, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 3)
            if setup_phase == "digit_segments":
                cv2.putText(display, f"Digit {current_digit+1}/{NUM_DIGITS} segment '{digit_segments[current_segment_index]}'",
                            (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 3)
                cv2.putText(display, "Click points to define segments", (20, 180),
                            cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 3)
            elif setup_phase == "minus_segments":
                cv2.putText(display, "Setup minus sign, click on minus segment", (20, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 3)
            elif setup_phase == "point_segments":
                cv2.putText(display, f"Setup decimal point '{point_segments[current_segment_index]}', click 4 points", (20, 120),
                            cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 255), 3)
            # Draw points collected for current polygon
            for pt in current_points_collected:
                cv2.circle(display, pt, 5, (0, 0, 255), -1)

            # Draw polygons in progress
            draw_polygons(display)
            cv2.rectangle(display, start_point, end_point, color, thickness)

        elif setup_done and setup_mode:
            # Setup finished: switch to measurement mode automatically
            cv2.putText(display, "Setup completed!.", (20, 60),
                        cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 3)
            save_config()
            config_saved = True
            # Switch mode
            setup_mode = False
            config_preview = False
            setup_done = True
        else:
            # Measurement mode
            if not calibration_mode:
                threshold = cv2.getTrackbarPos("Threshold", "Symbol Recognition")
            else:
                threshold = threshold_up if calibration_phase == "up" else threshold_down

            # Recognize digits
            recognized_digits = []
            for d in range(NUM_DIGITS):
                digit = recognize(gray_stabilized, digit_segments_points[d], threshold)
                recognized_digits.append(digit)

            # Replace all 'e' with '0' to avoid invalid readings
            recognized_digits = ['0' if d == 'e' else d for d in recognized_digits]

            # Detect negative sign (before cleaning digits)
            minus_active = is_minus_active(gray_stabilized, threshold)  # dedicated minus segment
            embedded_minus = any(d == '-' for d in recognized_digits)  # embedded '-' anywhere (segment 'g' only)
            is_negative = minus_active or embedded_minus

            # Clean digits (keep only 0-9, discard dashes or blanks)
            cleaned_digits = []
            for d in recognized_digits:
                if d in '0123456789':
                    cleaned_digits.append(d)
                else:
                    cleaned_digits.append('')  # Ignore invalid/blank characters

            # Remove empty entries
            digits_only = [d for d in cleaned_digits if d]

            # Find decimal point
            decimal_pos = None
            for i, seg in enumerate(point_segments):
                if recognize(gray_stabilized, {seg: point_points[seg]}, threshold) == '.':
                    decimal_pos = i + 1  # shift to right
                    break

            # Insert decimal point
            if decimal_pos is not None and 0 <= decimal_pos <= len(digits_only):
                digits_with_dot = digits_only[:decimal_pos] + ['.'] + digits_only[decimal_pos:]
            else:
                digits_with_dot = digits_only

            # Join digits into string
            number_part = ''.join(digits_with_dot)

            # Strip leading zeros (unless it's before decimal point or only a single zero)
            if '.' in number_part:
                integer_part, fractional_part = number_part.split('.', 1)
                integer_part = integer_part.lstrip('0') or '0'
                number_part = integer_part + '.' + fractional_part
            else:
                number_part = number_part.lstrip('0') or '0'

            # Finalize number with minus sign
            final_str = '-' + number_part if is_negative and not number_part.startswith('-') else number_part

            #Track frame differences between display updates
            if final_str != last_final_str:
                if last_change_frame is not None:
                    frame_delta = frame_index_counter - last_change_frame
                    seconds = frame_delta / 45  # Assuming 45 FPS
                    message_to_display = f"Display changed: '{last_final_str}' → '{final_str}' after {frame_delta} frames (~{seconds:.2f}s)"
                    message_display_counter = MESSAGE_DISPLAY_FRAMES / 10

                # Update tracking
                last_final_str = final_str
                last_change_frame = frame_index_counter

            #Increment frame counter every frame
            frame_index_counter += 1

            #Show result
            display_text = f"Recognized: {final_str}"

            # Visualize digits string on image
            cv2.putText(display, f"{display_text}", (20, 60), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 3)

            # Draw all polygons for visualization
            draw_polygons(display)

            # === Draw recognized digits on screen ===
            digits_str = "".join(recognized_digits)
            start_x = 40
            start_y = 1000
            spacing = 60
            font_scale = 3
            thickness = 4

            for i, ch in enumerate(digits_str):
                x = start_x + i * spacing
                cv2.putText(display, ch, (x, start_y), cv2.FONT_HERSHEY_SIMPLEX, font_scale, (0, 255, 0), thickness)

            # === Append to brightness history (once per frame) ===
            for i, dgt in enumerate(recognized_digits):
                brightness_history[i].append(dgt)
                if len(brightness_history[i]) > 10:
                    brightness_history[i].pop(0)

            # === Handle SCPI trigger (READ?) ===
            if trigger_read_event.is_set():
                operation_complete = False

                # === 1. Wait for stable display ===
                if waiting_for_stable_display:
                    try:
                        # Attempt to clean and convert the current final_str
                        sanitized_str = final_str.replace('--', '-').replace('-0-', '-').replace('?', '').replace('e',
                                                                                                                  '')
                        current_value = float(sanitized_str)
                        last_value = float(
                            last_stable_string.replace('--', '-').replace('-0-', '-').replace('?', '').replace('e', '')
                            ) if last_stable_string is not None else None
                    except ValueError:
                        current_value = None
                        last_value = None

                    if current_value is not None and last_value is not None:
                        if abs(current_value) < 0.05:
                            is_stable = abs(current_value - last_value) <= 0.05
                        else:
                            is_stable = abs(current_value - last_value) / abs(current_value) <= 0.01
                    else:
                        is_stable = False

                    if is_stable:
                        stable_counter += 1
                    else:
                        stable_counter = 0

                    last_stable_string = final_str

                    if stable_counter >= STABLE_FRAMES_BEFORE_READING:
                        message_to_display = f"Display stable for {STABLE_FRAMES_BEFORE_READING} frames. Starting measurement."
                        message_display_counter = MESSAGE_DISPLAY_FRAMES
                        waiting_for_stable_display = False
                        stable_counter = 0
                        collected_readings = []
                        current_frame_reading_buffer = [[] for _ in range(NUM_DIGITS)]
                        reading_frame_timer = 0

                else:
                    # === 2. Collect frames for averaging ===
                    for i, dgt in enumerate(recognized_digits):
                        current_frame_reading_buffer[i].append(dgt)
                        if len(current_frame_reading_buffer[i]) > 1:
                            current_frame_reading_buffer[i].pop(0)

                    reading_frame_timer += 1

                    # === 3. Time to record a new averaged reading ===
                    if reading_frame_timer >= FRAME_SPACING_BETWEEN_READINGS:
                        reading_frame_timer = 0

                        mean_digits = []
                        for readings in current_frame_reading_buffer:
                            filtered = [r for r in readings if r.isdigit()]
                            if not filtered:
                                mean_digits.append('?')
                            else:
                                try:
                                    mean_digits.append(statistics.mode(filtered))
                                except statistics.StatisticsError:
                                    mean_digits.append(filtered[0])

                        # Step 3.1: Build clean digit string
                        clean_digits = [d if d.isdigit() else '0' for d in
                                        mean_digits]  # Replace '?' with '0' to keep structure
                        number_str = ''.join(clean_digits)

                        # Step 3.2: Insert decimal if needed
                        if decimal_pos is not None and 0 <= decimal_pos <= len(number_str):
                            number_str = number_str[:decimal_pos] + '.' + number_str[decimal_pos:]

                        # Step 3.3: Add minus if needed
                        if is_negative and not number_str.startswith('-'):
                            number_str = '-' + number_str

                        final_str_mean = number_str

                        try:
                            value = float(final_str_mean)
                            collected_readings.append(value)
                            print(f"Collected reading {len(collected_readings)}: {value}")
                        except ValueError:
                            print(f"Invalid value from: {final_str_mean}")

                        current_frame_reading_buffer = [[] for _ in range(NUM_DIGITS)]

                        # === 4. After enough readings, analyze for stability ===
                        if len(collected_readings) == REQUIRED_STABLE_READINGS:
                            mean_value = statistics.mean(collected_readings)
                            std_dev = statistics.stdev(collected_readings)
                            message_to_display = f"Stable readings found. MEAN: {mean_value:.6f}, STD: {std_dev:.6f}"
                            message_display_counter = MESSAGE_DISPLAY_FRAMES

                            latest_mean_value = mean_value
                            latest_std_dev = std_dev * 3
                            operation_complete = True
                            measurement_ready = True

                            # Reset measurement
                            collected_readings = []
                            waiting_for_stable_display = True
                            trigger_read_event.clear()

        if message_display_counter > 0 and message_to_display:
            cv2.putText(
                display,
                message_to_display,
                (1000, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                2,
                (0, 255, 0),
                3
            )
            message_display_counter -= 1

        scaled_display = cv2.resize(display, None, fx=0.5, fy=0.5)
        cv2.imshow("Symbol Recognition", scaled_display)

        if calibration_mode:
            threshold = threshold_up if calibration_phase == "up" else threshold_down

            cv2.putText(
                display,
                f"Calibrating: {calibration_phase.upper()} — Threshold: {threshold}",
                (20, 180),  # Position roughly center or wherever you want
                cv2.FONT_HERSHEY_SIMPLEX,
                2,
                (0, 255, 255),  # Yellow color
                3
            )

            # Resize and show calibration display ONLY
            scaled_display = cv2.resize(display, None, fx=0.5, fy=0.5)
            cv2.imshow("Symbol Recognition", scaled_display)

            # Update the trackbar to reflect threshold progress in real time
            cv2.setTrackbarPos("Threshold", "Symbol Recognition", threshold)

            recognized_digits = []
            for d in range(NUM_DIGITS):
                digit = recognize(gray_stabilized, digit_segments_points[d], threshold)
                recognized_digits.append(digit)

            # Remove noise or misreads
            cleaned_digits = [d for d in recognized_digits if d.isdigit()]
            digit_str = ''.join(cleaned_digits)

            if calibration_phase == "up":
                if digit_str == '8' * NUM_DIGITS:
                    found_8_threshold = threshold_up
                    threshold_down = threshold_up
                    print(f"Found threshold for all '8's: {found_8_threshold}")
                    calibration_phase = "down"
                elif threshold_up < 255:
                    threshold_up += 1
                else:
                    calibration_mode = False
                    cv2.putText(
                        display,
                        "Warning: Could not find threshold where all digits are '8'",
                        (20, 60),  # Position roughly center or wherever you want
                        cv2.FONT_HERSHEY_SIMPLEX,
                        2,
                        (255, 0, 0),  # Red color
                        3
                    )

                    # Resize and show calibration display ONLY
                    scaled_display = cv2.resize(display, None, fx=0.5, fy=0.5)
                    cv2.imshow("Symbol Recognition", scaled_display)


            elif calibration_phase == "down":
                print(f"[Calibration] Checking for 0s at threshold {threshold}: {recognized_digits}")

                if all(d in ['0', 'e'] for d in recognized_digits):
                    found_0_threshold = threshold_down
                    print(f"Found threshold for all '0's: {found_0_threshold}")
                    calibration_mode = False

                    if found_8_threshold is not None:
                        new_threshold = (found_8_threshold + found_0_threshold) // 2
                        print(f"Setting new threshold: {new_threshold}")
                        cv2.setTrackbarPos("Threshold", "Symbol Recognition", new_threshold)
                elif threshold_down > 0:
                    threshold_down -= 1
                else:
                    calibration_mode = False
                    cv2.putText(
                        display,
                        "Warning: Could not find threshold where all digits are '0'",
                        (20, 60),  # Position roughly center or wherever you want
                        cv2.FONT_HERSHEY_SIMPLEX,
                        2,
                        (255, 0, 0),  # Red color
                        3
                    )

                    # Resize and show calibration display ONLY
                    scaled_display = cv2.resize(display, None, fx=0.5, fy=0.5)
                    cv2.imshow("Symbol Recognition", scaled_display)


        else:
            # Measurement mode
            if key == 27:
                print("Exiting measurement mode.")
                break

    # Save config if setup just completed but not saved yet
    if setup_done and not config_saved:
        save_config()

    camera.StopGrabbing()
    camera.Close()

    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()

#use pyinstaller --onefile --noconsole CAM_setup.py
