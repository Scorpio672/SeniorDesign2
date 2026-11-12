import tkinter as tk
from gpiozero import DigitalOutputDevice

# Initialize GPIO pins using BCM numbering (gpiozero default)
# Physical Pin 11 (BCM GPIO 17) - Used for the 2Hz Square Wave
wave_pin = DigitalOutputDevice(17, initial_value=False)

# Physical Pin 13 (BCM GPIO 27) - Used for the Toggle switch
toggle_pin = DigitalOutputDevice(27, initial_value=False)

# Physical Pin 15 (BCM GPIO 22) - Used for the Single Pulse
pulse_pin = DigitalOutputDevice(22, initial_value=False)

# Explicitly engage the hardware internal pull-down resistor (~50k ohm) on all three pins.
# Strict pin factories (like lgpio on Raspberry Pi 5 / Bookworm) only allow setting the 
# pull state while the pin is in "input" mode, so we set it before switching back to "output".
for device in (wave_pin, toggle_pin, pulse_pin):
    device.pin.function = "input"
    device.pin.pull = "down"      # Explicitly enables internal pull-down resistor
    device.pin.function = "output"
    device.off()

# Track state for the square wave button
wave_running = False

def toggle_square_wave():
    """Starts or stops a 2Hz square wave on Physical Pin 11."""
    global wave_running
    if not wave_running:
        # 2Hz = 2 cycles per second (0.5s total period -> 0.25s ON, 0.25s OFF)
        wave_pin.blink(on_time=0.000001, off_time=0.000001)
        btn_wave.config(text="Stop 2Hz Wave (Active)", bg="lightgreen")
        wave_running = True
    else:
        wave_pin.off()
        btn_wave.config(text="Start 2Hz Square Wave", bg="lightgray")
        wave_running = False

def toggle_gpio():
    """Toggles the state of Physical Pin 13 on or off."""
    toggle_pin.toggle()
    if toggle_pin.value:
        btn_toggle.config(text="Toggle Pin: HIGH", bg="lightgreen")
    else:
        btn_toggle.config(text="Toggle Pin: LOW", bg="lightgray")

def single_pulse():
    """Pulses Physical Pin 15 HIGH once for 0.5 seconds, then turns OFF."""
    # n=1 runs the blink cycle exactly once in a background thread so the GUI won't freeze
    pulse_pin.blink(on_time=0.5, off_time=0.5, n=1)

def on_closing():
    """Stop active outputs, leave pins pulled down, and release GPIO resources."""
    for device in (wave_pin, toggle_pin, pulse_pin):
        device.off()
        # Return pin to input mode with internal pull-down active before closing
        device.pin.function = "input"
        device.pin.pull = "down"
        device.close()
    root.destroy()

# --- GUI Setup ---
root = tk.Tk()
root.title("GPIO Controller (gpiozero Pull-Down)")
root.geometry("300x230")
root.protocol("WM_DELETE_WINDOW", on_closing)

# Button 1: 2Hz Square Wave (Physical Pin 11 / BCM 17)
btn_wave = tk.Button(
    root, 
    text="Start 2Hz Square Wave", 
    command=toggle_square_wave, 
    width=25, 
    height=2, 
    bg="lightgray"
)
btn_wave.pack(pady=10)

# Button 2: Toggle Pin (Physical Pin 13 / BCM 27)
btn_toggle = tk.Button(
    root, 
    text="Toggle Pin: LOW", 
    command=toggle_gpio, 
    width=25, 
    height=2, 
    bg="lightgray"
)
btn_toggle.pack(pady=10)

# Button 3: Single Pulse (Physical Pin 15 / BCM 22)
btn_pulse = tk.Button(
    root, 
    text="Pulse Once (0.5s)", 
    command=single_pulse, 
    width=25, 
    height=2, 
    bg="lightgray"
)
btn_pulse.pack(pady=10)

root.mainloop()