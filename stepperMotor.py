import time

try:
    from gpiozero import OutputDevice
    # Define the GPIO pins connected to the ULN2803
    IN1 = OutputDevice(13)  # Physical 33
    IN2 = OutputDevice(16)  # Physical 36
    IN3 = OutputDevice(19)  # Physical 35
    IN4 = OutputDevice(20)  # Physical 38
    motor_pins = [IN1, IN2, IN3, IN4]
    GPIOZERO_AVAILABLE = True
except Exception as e:
    print(f"Warning: stepperMotor gpiozero init failed ({e}). Running in simulation mode.")
    motor_pins = []
    GPIOZERO_AVAILABLE = False

# 8-step half-stepping sequence
step_sequence = [
    [1, 0, 0, 0],
    [1, 1, 0, 0],
    [0, 1, 0, 0],
    [0, 1, 1, 0],
    [0, 0, 1, 0],
    [0, 0, 1, 1],
    [0, 0, 0, 1],
    [1, 0, 0, 1]
]


def cleanup():
    """Turn off all pins to prevent the motor from heating up."""
    if GPIOZERO_AVAILABLE:
        for pin in motor_pins:
            pin.off()


def rotate_motor(steps, delay=0.001):
    """
    Rotates the motor a given number of steps.
    A smaller delay means faster speed, but too small will stall the motor.
    """
    if not GPIOZERO_AVAILABLE:
        print(f"[SIMULATION] Rotating stepper motor for {steps} steps (delay={delay}s)...")
        time.sleep(steps * delay)
        print("[SIMULATION] Motor rotation complete.")
        return

    try:
        for i in range(steps):
            step_state = step_sequence[i % 8]
            for pin_index in range(4):
                if step_state[pin_index] != 0:
                    motor_pins[pin_index].on()
                else:
                    motor_pins[pin_index].off()
            time.sleep(delay)
    except KeyboardInterrupt:
        print("\nMotor test interrupted by user.")
    finally:
        cleanup()


if __name__ == "__main__":
    print("Starting motor test...")
    print("Rotating forward...")
    rotate_motor(4096, delay=0.001)
    time.sleep(1)
    step_sequence.reverse()
    print("Rotating backward...")
    rotate_motor(4096, delay=0.001)
    print("Test complete.")