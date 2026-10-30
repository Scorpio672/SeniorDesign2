import lgpio
import time

# Hardware pin configuration
DT_PIN = 14   # GPIO 14 (Physical Pin 08)
SCK_PIN = 17  # GPIO 17 (Physical Pin 11)

# Open the GPIO chip. On Raspberry Pi 5, the main header pins are on chip 4 (the RP1)
try:
    h = lgpio.gpiochip_open(4)
except Exception as e:
    print(f"Error opening GPIO chip: {e}")
    exit(1)

# Set pin directions
lgpio.gpio_claim_input(h, DT_PIN)
lgpio.gpio_claim_output(h, SCK_PIN)

# Initialize SCK to low
lgpio.gpio_write(h, SCK_PIN, 0)

def read_hx711():
    # Wait for the HX711 to become ready
    while lgpio.gpio_read(h, DT_PIN) == 1:
        time.sleep(0.001)

    count = 0
    for _ in range(24):
        # Pulse HIGH then immediately LOW to beat OS preemptions
        lgpio.gpio_write(h, SCK_PIN, 1)
        #time.sleep(0.0000001)
        i = 0
        while i < 10:
            i = i + 1
        lgpio.gpio_write(h, SCK_PIN, 0)
        time.sleep(0.001)
        
        # Math and reading happen safely while SCK is LOW (no timeout risk)
        count = count << 1
        if lgpio.gpio_read(h, DT_PIN) == 1:
            count += 1

    # Send one extra clock pulse to set the gain to 128
    time.sleep(0.001)
    lgpio.gpio_write(h, SCK_PIN, 1)
    time.sleep(0.00001)
    lgpio.gpio_write(h, SCK_PIN, 0)
    time.sleep(0.001)

    # Convert the 24-bit 2's complement number
    if count & 0x800000:
        count -= 0x1000000

    # Filter out obvious OS preemption failures (e.g., all 1s reads as -1)
    if count in (-1, 0, 8388607):
        return None 

    return count

    # Send one extra clock pulse to set the gain to 128 for the next reading
    lgpio.gpio_write(h, SCK_PIN, 1)
    lgpio.gpio_write(h, SCK_PIN, 0)

    # Convert the 24-bit 2's complement number into a signed integer
    if count & 0x800000:
        count -= 0x1000000

    return count

try:
    print("Initializing HX711...")
    # Cycle a few readings to let the load cell stabilize
    for _ in range(5):
        read_hx711()
        time.sleep(0.1)
        
    print("Reading load cell data. Press Ctrl+C to exit.")
    
    # Read in a loop
    while True:
        raw_val = read_hx711()
        print(f"Raw Value: {raw_val}")
        time.sleep(0.5)

except KeyboardInterrupt:
    print("\nExiting and cleaning up...")
finally:
    # Always free the GPIO lines and close the chip handle
    lgpio.gpio_free(h, DT_PIN)
    lgpio.gpio_free(h, SCK_PIN)
    lgpio.gpiochip_close(h)
