import time
import threading

try:
    import lgpio
    LGPIO_AVAILABLE = True
except ImportError:
    LGPIO_AVAILABLE = False

# GPIO pins connected to the ULN2803 (BCM numbering)
IN1_PIN = 13  # Physical 33
IN2_PIN = 16  # Physical 36
IN3_PIN = 19  # Physical 35
IN4_PIN = 20  # Physical 38
MOTOR_PINS = [IN1_PIN, IN2_PIN, IN3_PIN, IN4_PIN]

# 8-step half-stepping sequence (4096 half-steps = 360 deg on motor shaft)
STEP_SEQUENCE_HALF = [
    (1, 0, 0, 0),
    (1, 1, 0, 0),
    (0, 1, 0, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 0),
    (0, 0, 1, 1),
    (0, 0, 0, 1),
    (1, 0, 0, 1)
]

# 4-step two-phase full-stepping sequence (2048 full-steps = 360 deg on motor shaft)
STEP_SEQUENCE_FULL = [
    (1, 1, 0, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 1),
    (1, 0, 0, 1)
]

# Use 8-step half-stepping by default (set USE_FULL_STEP = True if augers need extra reverse torque)
USE_FULL_STEP = False
STEP_SEQUENCE = STEP_SEQUENCE_FULL if USE_FULL_STEP else STEP_SEQUENCE_HALF
SEQ_LEN = len(STEP_SEQUENCE)
GEAR_RATIO = 16

MOTOR_STEPS_PER_REV = 2048 if USE_FULL_STEP else 4096
STEPS_PER_REV = MOTOR_STEPS_PER_REV * GEAR_RATIO


def steps_for_angle(angle_deg, gear_ratio=GEAR_RATIO, steps_per_motor_rev=MOTOR_STEPS_PER_REV):
    """Converts an output-shaft angle in degrees into stepper steps using the gear ratio."""
    total_output_steps = steps_per_motor_rev * gear_ratio
    return max(1, int(round(total_output_steps * (angle_deg / 360.0))))


ALTERNATE_ANGLE_DEG = 45.0
STEPS_90_DEG = steps_for_angle(90.0)
STEPS_PER_ALT_LEG = steps_for_angle(ALTERNATE_ANGLE_DEG)
DEFAULT_STEP_DELAY = 0.002        # Slightly slower pulse for reliable CW & CCW torque

# Sign mapping: -1 = clockwise, +1 = counterclockwise
DIR_CLOCKWISE = -1
DIR_COUNTERCLOCKWISE = 1

MOTOR_MODES = ["CLOCKWISE", "COUNTERCLOCKWISE", "ALTERNATING"]
MOTOR_MODE = "COUNTERCLOCKWISE"

_chip_handle = None
_owns_handle = False
_motor_Ready = False

_stop_event = threading.Event()
_motor_lock = threading.Lock()
_continuous_thread = None
_step_index = 0


def _direction_for_mode(mode):
    """Returns the initial step delta for a given motor mode."""
    if mode == "COUNTERCLOCKWISE":
        return DIR_COUNTERCLOCKWISE
    # CLOCKWISE and ALTERNATING both start moving clockwise
    return DIR_CLOCKWISE


def get_motor_mode():
    """Returns the current stepper motor mode string."""
    return MOTOR_MODE


def set_motor_mode(mode):
    """Sets the stepper motor mode ('CLOCKWISE', 'COUNTERCLOCKWISE', 'ALTERNATING')."""
    global MOTOR_MODE
    mode_upper = str(mode).strip().upper()
    if mode_upper in MOTOR_MODES:
        MOTOR_MODE = mode_upper
    return MOTOR_MODE


def cycle_motor_mode():
    """Cycles between CLOCKWISE -> COUNTERCLOCKWISE -> ALTERNATING and returns the new mode."""
    global MOTOR_MODE
    idx = (MOTOR_MODES.index(MOTOR_MODE) + 1) % len(MOTOR_MODES)
    MOTOR_MODE = MOTOR_MODES[idx]
    return MOTOR_MODE


def init_motor_gpio(shared_handle=None):
    """
    Initializes the 4 stepper motor pins using lgpio on Pi 5 (gpiochip4).
    Can share the chip handle opened by spice_backend.py to avoid conflicts.
    """
    global _chip_handle, _owns_handle, _motor_Ready
    if _motor_Ready:
        return True

    if not LGPIO_AVAILABLE:
        print("Warning: lgpio not available for stepperMotor. Running in simulation mode.")
        return False

    try:
        if shared_handle is not None:
            _chip_handle = shared_handle
            _owns_handle = False
        else:
            _chip_handle = lgpio.gpiochip_open(4)
            _owns_handle = True

        for pin in MOTOR_PINS:
            try:
                lgpio.gpio_claim_output(_chip_handle, pin, 0)
            except Exception:
                lgpio.gpio_write(_chip_handle, pin, 0)

        _motor_Ready = True
        return True
    except Exception as e:
        print(f"Warning: Stepper motor GPIO init failed ({e}). Running in simulation mode.")
        _motor_Ready = False
        return False


def _write_coils(state_tuple):
    """Writes a 4-tuple (c1, c2, c3, c4) to the ULN2803 inputs."""
    if _motor_Ready and _chip_handle is not None:
        lgpio.gpio_write(_chip_handle, IN1_PIN, state_tuple[0])
        lgpio.gpio_write(_chip_handle, IN2_PIN, state_tuple[1])
        lgpio.gpio_write(_chip_handle, IN3_PIN, state_tuple[2])
        lgpio.gpio_write(_chip_handle, IN4_PIN, state_tuple[3])


def cleanup():
    """De-energizes all 4 motor coils so the motor does not overheat."""
    _write_coils((0, 0, 0, 0))


def close_motor_gpio():
    """Frees motor GPIO pins on application exit."""
    global _motor_Ready, _chip_handle
    stop_motor()
    if _motor_Ready and _chip_handle is not None:
        try:
            cleanup()
            for pin in MOTOR_PINS:
                lgpio.gpio_free(_chip_handle, pin)
            if _owns_handle:
                lgpio.gpiochip_close(_chip_handle)
        except Exception as e:
            print(f"Error freeing motor pins: {e}")
    _motor_Ready = False


def stop_motor():
    """Signals any running motor loop to stop immediately and de-energizes coils."""
    _stop_event.set()
    if _continuous_thread is not None and _continuous_thread.is_alive():
        if threading.current_thread() != _continuous_thread:
            _continuous_thread.join(timeout=0.3)
    cleanup()


def clear_stop():
    """Clears the stop flag before starting a new motor operation."""
    _stop_event.clear()


def is_stopped():
    """Returns True if a stop has been requested."""
    return _stop_event.is_set()


def _continuous_worker(delay=DEFAULT_STEP_DELAY, alternate_deg=ALTERNATE_ANGLE_DEG):
    """
    Dedicated high-priority stepping loop that runs uninterrupted while
    the sensor thread reads the HX711 in parallel. Dynamically reads MOTOR_MODE
    so mode changes take effect immediately:
    - CLOCKWISE: steps clockwise (DIR_CLOCKWISE)
    - COUNTERCLOCKWISE: steps counterclockwise (DIR_COUNTERCLOCKWISE)
    - ALTERNATING: sweeps alternate_deg each way based on GEAR_RATIO with a reversal pause
    """
    global _step_index
    if not _motor_Ready:
        init_motor_gpio()

    leg_steps = steps_for_angle(alternate_deg)

    with _motor_lock:
        try:
            last_mode = MOTOR_MODE
            direction = _direction_for_mode(last_mode)
            alt_counter = 0

            next_t = time.perf_counter()
            while not _stop_event.is_set():
                current_mode = MOTOR_MODE
                if current_mode != last_mode:
                    last_mode = current_mode
                    direction = _direction_for_mode(current_mode)
                    alt_counter = 0

                if _motor_Ready:
                    _step_index = (_step_index + direction) % SEQ_LEN
                    _write_coils(STEP_SEQUENCE[_step_index])

                if current_mode == "ALTERNATING":
                    alt_counter += 1
                    if alt_counter >= leg_steps:
                        alt_counter = 0
                        direction = -direction
                        # Brief 40ms dwell while holding coil state so rotor stops before reversing
                        time.sleep(0.04)
                        next_t = time.perf_counter()

                next_t += delay
                sleep_dt = next_t - time.perf_counter()
                if sleep_dt > 0:
                    time.sleep(sleep_dt)
                else:
                    next_t = time.perf_counter()
        finally:
            cleanup()


def start_continuous(delay=DEFAULT_STEP_DELAY, alternate_deg=ALTERNATE_ANGLE_DEG):
    """Starts smooth, uninterrupted motor rotation in a background thread."""
    global _continuous_thread
    stop_motor()
    clear_stop()
    _continuous_thread = threading.Thread(
        target=_continuous_worker, args=(delay, alternate_deg), daemon=True
    )
    _continuous_thread.start()


def rotate_motor(steps, delay=DEFAULT_STEP_DELAY, alternate_deg=ALTERNATE_ANGLE_DEG):
    """
    Rotates the motor for a fixed number of steps smoothly using the current MOTOR_MODE:
    - CLOCKWISE: steps clockwise (DIR_CLOCKWISE)
    - COUNTERCLOCKWISE: steps counterclockwise (DIR_COUNTERCLOCKWISE)
    - ALTERNATING: sweeps alternate_deg each way based on GEAR_RATIO
    """
    global _step_index
    if not _motor_Ready:
        init_motor_gpio()

    leg_steps = steps_for_angle(alternate_deg)

    clear_stop()
    with _motor_lock:
        try:
            mode = MOTOR_MODE
            direction = _direction_for_mode(mode)
            alt_counter = 0

            next_t = time.perf_counter()
            for _ in range(steps):
                if _stop_event.is_set():
                    break

                if _motor_Ready:
                    _step_index = (_step_index + direction) % SEQ_LEN
                    _write_coils(STEP_SEQUENCE[_step_index])

                if mode == "ALTERNATING":
                    alt_counter += 1
                    if alt_counter >= leg_steps:
                        alt_counter = 0
                        direction = -direction
                        time.sleep(0.04)
                        next_t = time.perf_counter()

                next_t += delay
                sleep_dt = next_t - time.perf_counter()
                if sleep_dt > 0:
                    time.sleep(sleep_dt)
                else:
                    next_t = time.perf_counter()
        except KeyboardInterrupt:
            print("\nMotor test interrupted by user.")
        finally:
            cleanup()