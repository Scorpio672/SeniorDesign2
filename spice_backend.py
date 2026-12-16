import time
import threading
import stepperMotor
from stepperMotor import (
    rotate_motor,
    start_continuous,
    stop_motor,
    clear_stop,
    init_motor_gpio,
    close_motor_gpio
)

try:
    import lgpio
    LGPIO_AVAILABLE = True
except ImportError:
    LGPIO_AVAILABLE = False

CONFIG_FILE = "spice_config.json"

# --- Hardware Setup (Raspberry Pi 5 RP1 Chip) ---
MUX_DT_PIN = 26   # GPIO 26 (Physical 37) - Canister MUX HX711 Data
BASE_DT_PIN = 14  # GPIO 14 (Physical 8)  - Main Cup HX711 Data
SCK_PIN = 17      # GPIO 17 (Physical 11) - Shared HX711 Clock

# Level Shift Register / Flip-Flop Pins
TOKEN = 18        # GPIO 18 (Physical 12)
PULSE = 23        # GPIO 23 (Physical 16)
CNT_RST = 24      # GPIO 24 (Physical 18)

# 1-of-8 MUX Selector Pins & Agitator/Rumble
MUX_B0 = 25       # GPIO 25 (Physical 22) - LSB
MUX_B1 = 8        # GPIO 1  (Physical 24)
MUX_B2 = 6        # GPIO 6  (Physical 31) - MSB
RUMBLE = 21       # GPIO 21 (Physical 40)

HW_CONNECTED = False
RUMBLE_STATE = False
h = None
_gpio_lock = threading.Lock()
_hx711_lock = threading.Lock()


def init_hardware():
    global HW_CONNECTED, h
    try:
        if not LGPIO_AVAILABLE:
            raise ImportError("lgpio module not found")
        h = lgpio.gpiochip_open(4)

        # Explicitly claim input pins
        lgpio.gpio_claim_input(h, MUX_DT_PIN)
        lgpio.gpio_claim_input(h, BASE_DT_PIN)

        # Explicitly claim output pins and set initial state to LOW (0)
        lgpio.gpio_claim_output(h, SCK_PIN, 0)
        lgpio.gpio_claim_output(h, TOKEN, 0)
        lgpio.gpio_claim_output(h, PULSE, 0)
        lgpio.gpio_claim_output(h, CNT_RST, 1)
        lgpio.gpio_claim_output(h, MUX_B0, 0)
        lgpio.gpio_claim_output(h, MUX_B1, 0)
        lgpio.gpio_claim_output(h, MUX_B2, 0)
        lgpio.gpio_claim_output(h, RUMBLE, 0)

        # Share the open gpiochip4 handle with stepperMotor so both modules
        # use lgpio cleanly without gpiozero pin-driver conflicts
        init_motor_gpio(shared_handle=h)
        HW_CONNECTED = True
    except Exception as e:
        print(f"Warning: Hardware init failed ({e}). Running in simulation mode.")
        HW_CONNECTED = False


def reset_level_shift_register():
    """Clears all level flip-flops using CNT_RST."""
    if not HW_CONNECTED:
        return
    with _gpio_lock:
        lgpio.gpio_write(h, TOKEN, 0)
        lgpio.gpio_write(h, PULSE, 0)
        lgpio.gpio_write(h, CNT_RST, 0)
        time.sleep(0.001)
        lgpio.gpio_write(h, CNT_RST, 1)
        time.sleep(0.001)


def set_rumble(active=False):
    """Controls the rumble/agitator motor on GPIO 21."""
    global RUMBLE_STATE
    RUMBLE_STATE = bool(active)
    if not HW_CONNECTED:
        return
    with _gpio_lock:
        lgpio.gpio_write(h, RUMBLE, 1 if RUMBLE_STATE else 0)


def toggle_rumble():
    """Toggles the rumble motor state and returns the new state (True=ON, False=OFF)."""
    set_rumble(not RUMBLE_STATE)
    return RUMBLE_STATE


def deactivate_hardware_slots():
    """Clears the active level token and stops the rumble motor."""
    set_rumble(False)
    if not HW_CONNECTED:
        return
    with _hx711_lock:
        reset_level_shift_register()
        with _gpio_lock:
            lgpio.gpio_write(h, MUX_B0, 0)
            lgpio.gpio_write(h, MUX_B1, 0)
            lgpio.gpio_write(h, MUX_B2, 0)


def stop_dispensing_hardware():
    """Immediately stops the stepper motor, rumble motor, and clears level tokens."""
    stop_motor()
    deactivate_hardware_slots()


def _opposite_motor_mode(current_mode):
    mode_upper = str(current_mode or "").upper()
    if "COUNTER" in mode_upper or "CCW" in mode_upper:
        return "CLOCKWISE"
    return "COUNTERCLOCKWISE"


def release_gear_tension(steps=16, delay=0.0012):
    """
    Steps the currently routed stepper motor backward after dispensing
    to relieve mechanical tension in the gears, then clears active slot routing.
    """
    n_steps = abs(int(steps))
    if n_steps == 0:
        stop_dispensing_hardware()
        return

    set_rumble(False)
    clear_stop()

    orig_mode = stepperMotor.get_motor_mode() if hasattr(stepperMotor, "get_motor_mode") else None
    target_mode = _opposite_motor_mode(orig_mode) if orig_mode else None

    try:
        if hasattr(stepperMotor, "reverse_motor"):
            stepperMotor.reverse_motor(n_steps, delay=delay)
        elif hasattr(stepperMotor, "step_backward"):
            stepperMotor.step_backward(n_steps, delay=delay)
        elif target_mode and hasattr(stepperMotor, "set_motor_mode"):
            stepperMotor.set_motor_mode(target_mode)
            rotate_motor(n_steps, delay=delay)
        elif target_mode and hasattr(stepperMotor, "cycle_motor_mode"):
            for _ in range(4):
                if stepperMotor.get_motor_mode() == target_mode:
                    break
                stepperMotor.cycle_motor_mode()
            rotate_motor(n_steps, delay=delay)
        else:
            rotate_motor(-n_steps, delay=delay)
    finally:
        if orig_mode and hasattr(stepperMotor, "set_motor_mode"):
            try:
                stepperMotor.set_motor_mode(orig_mode)
            except Exception:
                pass
        stop_dispensing_hardware()


def reset_hx711_bus():
    """
    Pulses SCK_PIN HIGH for 100 microseconds then pulls it LOW to reset and
    wake all HX711 chips on the shared clock bus so DOUT goes LOW (ready).
    Must be called while holding _gpio_lock.
    """
    lgpio.gpio_write(h, SCK_PIN, 1)
    time.sleep(0.0001)  # >60us triggers HX711 internal power-down reset
    lgpio.gpio_write(h, SCK_PIN, 0)


def select_hardware_slot(level, location, reset_sck=True):
    """
    Activates the specified level (1..3) via the token shift-register flip-flops
    and selects the canister location (1..8) via the 3-bit MUX selector pins.
    Only resets the shared SCK bus if reset_sck=True (kept False during bottom-cup
    dispensing so the BASE HX711 is never power-cycled mid-blend).
    """
    mux_val = max(0, min(7, location - 1))
    b0 = (mux_val >> 0) & 1
    b1 = (mux_val >> 1) & 1
    b2 = (mux_val >> 2) & 1

    if not HW_CONNECTED:
        return

    with _hx711_lock:
        # 1. Clear flip-flops so no level is enabled while switching
        reset_level_shift_register()

        with _gpio_lock:
            # 2. Set MUX selector lines for location (0-7)
            lgpio.gpio_write(h, MUX_B0, b0)
            lgpio.gpio_write(h, MUX_B1, b1)
            lgpio.gpio_write(h, MUX_B2, b2)

            # 3. Pass TOKEN into Level 1 on the first rising edge of PULSE
            lgpio.gpio_write(h, TOKEN, 1)
            time.sleep(0.001)
            lgpio.gpio_write(h, PULSE, 1)
            time.sleep(0.001)
            lgpio.gpio_write(h, PULSE, 0)
            time.sleep(0.001)

            # Pull TOKEN low so subsequent pulses shift the single high bit upward
            lgpio.gpio_write(h, TOKEN, 0)
            time.sleep(0.001)

            # 4. Shift token up to target level (Level 2 = 1 extra pulse, Level 3 = 2 extra pulses)
            for _ in range(level - 1):
                lgpio.gpio_write(h, PULSE, 1)
                time.sleep(0.001)
                lgpio.gpio_write(h, PULSE, 0)
                time.sleep(0.001)

            # 5. Only reset shared SCK bus when reading MUX_DT_PIN, NOT when using BASE_DT_PIN
            if reset_sck:
                reset_hx711_bus()


def read_hx711(dt_pin=BASE_DT_PIN, timeout=0.5):
    """
    Reads 24 bits of data from the specified HX711 data pin (MUX_DT_PIN or BASE_DT_PIN)
    using the shared SCK_PIN. Uses a 0.5s timeout (needed for 10 SPS settling) and
    resets the SCK bus if DT is stuck HIGH so SCK continues pulsing cleanly.
    """
    if not HW_CONNECTED:
        return 0

    with _hx711_lock:
        deadline = time.perf_counter() + timeout
        # Wait for the HX711 to pull the data line LOW (ready state)
        while lgpio.gpio_read(h, dt_pin) == 1:
            if time.perf_counter() > deadline:
                # If DT is stuck HIGH (desynced or asleep), reset SCK bus once
                with _gpio_lock:
                    reset_hx711_bus()
                return 0
            time.sleep(0.001)

        count = 0
        with _gpio_lock:
            for _ in range(24):
                # Pulse HIGH
                lgpio.gpio_write(h, SCK_PIN, 1)
                i = 0
                while i < 20:
                    i += 1

                # Read Data while SCK is HIGH
                count = count << 1
                if lgpio.gpio_read(h, dt_pin) == 1:
                    count += 1

                # Pulse LOW
                lgpio.gpio_write(h, SCK_PIN, 0)
                i = 0
                while i < 10:
                    i += 1

            # 25th pulse for 128 gain (Channel A)
            lgpio.gpio_write(h, SCK_PIN, 1)
            i = 0
            while i < 20:
                i += 1
            lgpio.gpio_write(h, SCK_PIN, 0)
            while i < 30:
                i += 1

        # Convert 2's complement
        if count & 0x800000:
            count -= 0x1000000
        i = 0
        while i < 10000:
            i = i + 1
        return count


def get_average(readings=2, dt_pin=BASE_DT_PIN):
    """Takes multiple readings from the selected dt_pin, filters jumps, and averages them."""
    if not HW_CONNECTED:
        return 0

    valid_readings = []
    attempts = 0
    max_attempts = max(readings * 3, 2)
    while len(valid_readings) < readings and attempts < max_attempts:
        attempts += 1
        val = read_hx711(dt_pin=dt_pin)
        if val not in (8388607, -8388608, 0):
            valid_readings.append(val)
        if len(valid_readings) < readings:
            time.sleep(0.004)

    if not valid_readings:
        return 0
    return sum(valid_readings) / len(valid_readings)


def read_base_cup(readings=2):
    """Reads the Main Cup load cell (BASE_DT_PIN)."""
    return get_average(readings=readings, dt_pin=BASE_DT_PIN)


def read_canister(level, location, readings=2, settle_delay=0.03, select_slot=True):
    """
    Routes the flip-flop & MUX to (level, location) if select_slot=True,
    and reads MUX_DT_PIN.
    """
    if select_slot:
        select_hardware_slot(level, location)
        if settle_delay > 0:
            time.sleep(settle_delay)
    return get_average(readings=readings, dt_pin=MUX_DT_PIN)


def cleanup_gpio():
    """Ensure GPIO resources are freed when the window is closed."""
    stop_motor()
    if HW_CONNECTED and h is not None:
        try:
            deactivate_hardware_slots()
            close_motor_gpio()

            # Explicitly free input pins
            lgpio.gpio_free(h, MUX_DT_PIN)
            lgpio.gpio_free(h, BASE_DT_PIN)

            # Explicitly free output pins
            lgpio.gpio_free(h, SCK_PIN)
            lgpio.gpio_free(h, TOKEN)
            lgpio.gpio_free(h, PULSE)
            lgpio.gpio_free(h, CNT_RST)
            lgpio.gpio_free(h, MUX_B0)
            lgpio.gpio_free(h, MUX_B1)
            lgpio.gpio_free(h, MUX_B2)
            lgpio.gpio_free(h, RUMBLE)

            lgpio.gpiochip_close(h)
        except Exception as e:
            print(f"Error during GPIO cleanup: {e}")


def run_motor_test():
    """Runs the stepper motor for 4096 steps (1 revolution) smoothly in a background thread."""
    threading.Thread(target=lambda: rotate_motor(4096, delay=0.0012), daemon=True).start()


def run_slot_motor_test(level=1, location=1, steps=4096, use_rumble=False, on_complete=None):
    """
    Routes the flip-flop token to `level` (1..3) and sets the 3-bit DEMUX to
    `location` (1..8), spins the stepper motor for `steps` (4096 = 1 rev),
    releases gear tension, and deactivates the hardware slots when finished.
    """
    def _worker():
        try:
            clear_stop()
            select_hardware_slot(level, location)
            time.sleep(0.05)
            if use_rumble:
                set_rumble(True)
            rotate_motor(steps, delay=0.0012)
            time.sleep(0.05)
            select_hardware_slot(level, location, reset_sck=False)
            time.sleep(0.03)
            release_gear_tension(steps=16, delay=0.0012)
        finally:
            stop_dispensing_hardware()
            if on_complete:
                on_complete()

    threading.Thread(target=_worker, daemon=True).start()