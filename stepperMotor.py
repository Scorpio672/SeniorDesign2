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

# 8-step half-stepping sequence
STEP_SEQUENCE = [
    (1, 0, 0, 0),
    (1, 1, 0, 0),
    (0, 1, 0, 0),
    (0, 1, 1, 0),
    (0, 0, 1, 0),
    (0, 0, 1, 1),
    (0, 0, 0, 1),
    (1, 0, 0, 1)
]

_chip_handle = None
_owns_handle = False
_motor_Ready = False

_stop_event = threading.Event()
_motor_lock = threading.Lock()
_continuous_thread = None
_step_index = 0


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
                # Pin may already be claimed; set low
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


def _continuous_worker(delay=0.0012):
    """
    Dedicated high-priority stepping loop that runs uninterrupted while
    the sensor thread reads the HX711 in parallel.
    """
    global _step_index
    if not _motor_Ready:
        init_motor_gpio()

    with _motor_lock:
        try:
            next_t = time.perf_counter()
            while not _stop_event.is_set():
                if _motor_Ready:
                    _write_coils(STEP_SEQUENCE[_step_index & 7])
                    _step_index = (_step_index + 1) & 7

                next_t += delay
                sleep_dt = next_t - time.perf_counter()
                if sleep_dt > 0:
                    time.sleep(sleep_dt)
                else:
                    next_t = time.perf_counter()
        finally:
            cleanup()


def start_continuous(delay=0.0012):
    """Starts smooth, uninterrupted motor rotation in a background thread."""
    global _continuous_thread
    stop_motor()
    clear_stop()
    _continuous_thread = threading.Thread(
        target=_continuous_worker, args=(delay,), daemon=True
    )
    _continuous_thread.start()


def rotate_motor(steps, delay=0.0012):
    """
    Rotates the motor for a fixed number of steps smoothly.
    Uses perf_counter timing to eliminate sporadic jitter.
    """
    global _step_index
    if not _motor_Ready:
        init_motor_gpio()

    clear_stop()
    with _motor_lock:
        try:
            next_t = time.perf_counter()
            for _ in range(steps):
                if _stop_event.is_set():
                    break
                if _motor_Ready:
                    _write_coils(STEP_SEQUENCE[_step_index & 7])
                    _step_index = (_step_index + 1) & 7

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


if __name__ == "__main__":
    init_motor_gpio()
    print("Starting motor test (1 full revolution forward)...")
    rotate_motor(4096, delay=0.0012)
    time.sleep(1)
    STEP_SEQUENCE.reverse()
    print("Rotating backward...")
    rotate_motor(4096, delay=0.0012)
    close_motor_gpio()
    print("Test complete.")