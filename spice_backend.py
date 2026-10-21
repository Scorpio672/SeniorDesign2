import time
import threading
from stepperMotor import rotate_motor

try:
    import lgpio
    LGPIO_AVAILABLE = True
except ImportError:
    LGPIO_AVAILABLE = False

CONFIG_FILE = "spice_config.json"

# --- Hardware Setup (Raspberry Pi 5 RP1 Chip) ---
DT_PIN =  26 #GPIO 26 (Physical 37)
SCK_PIN = 3  # GPIO 3 (Physical Pin 5)

TOKEN =   18 #GPIO 18 (Physical 12)
PULSE =   23 #GPIO 23 (Physical 16)
CNT_RST = 24 #GPIO 24 (Physical 18)
#Stepper Motors in stepperMotor.py
MUX_B0 =  25 #GPIO 25 (Physical 22)
MUX_B1 =  1  #GPIO 12 (Physical 32)
MUX_B2 =  6  #GPIO 6  (Physical 31)
RUMBLE =  21 #GPIO 21 (Physical 40)

HW_CONNECTED = False
h = None

def init_hardware():
    global HW_CONNECTED, h
    try:
        if not LGPIO_AVAILABLE:
            raise ImportError("lgpio module not found")
        h = lgpio.gpiochip_open(4)
        lgpio.gpio_claim_input(h, DT_PIN)
        lgpio.gpio_claim_output(h, SCK_PIN)
        lgpio.gpio_write(h, SCK_PIN, 0)
        HW_CONNECTED = True
    except Exception as e:
        print(f"Warning: Hardware init failed ({e}). Run on Pi 5 with lgpio installed.")
        HW_CONNECTED = False

def read_hx711():
    """Reads 24 bits of data from the HX711."""
    if not HW_CONNECTED:
        return 0
        
    while lgpio.gpio_read(h, DT_PIN) == 1:
        time.sleep(0.001)

    count = 0
    for _ in range(24):
        lgpio.gpio_write(h, SCK_PIN, 1)
        count = count << 1
        if lgpio.gpio_read(h, DT_PIN) == 1:
            count += 1
        lgpio.gpio_write(h, SCK_PIN, 0)

    # 25th pulse for 128 gain
    lgpio.gpio_write(h, SCK_PIN, 1)
    lgpio.gpio_write(h, SCK_PIN, 0)

    # Convert 2's complement
    if count & 0x800000:
        count -= 0x1000000

    return count

def get_average(readings=3):
    """Takes multiple readings, filters out massive jumps, and averages them."""
    if not HW_CONNECTED:
        return 0
        
    valid_readings = []
    
    while len(valid_readings) < readings:
        val = read_hx711()
        if val != 8388607 and val != -8388608 and val != 0:
            valid_readings.append(val)
        time.sleep(0.01)
        
    return sum(valid_readings) / len(valid_readings)

def cleanup_gpio():
    """Ensure GPIO resources are freed when the window is closed."""
    if HW_CONNECTED and h is not None:
        try:
            lgpio.gpio_free(h, DT_PIN)
            lgpio.gpio_free(h, SCK_PIN)
            lgpio.gpiochip_close(h)
        except Exception as e:
            print(f"Error during GPIO cleanup: {e}")

def run_motor_test():
    """Runs the stepper motor for 4096 steps (1 revolution) in a background thread."""
    threading.Thread(target=lambda: rotate_motor(4096, delay=0.001), daemon=True).start()