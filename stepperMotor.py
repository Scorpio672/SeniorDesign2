from gpiozero import OutputDevice
import time

# Define the GPIO pins connected to the ULN2803
IN1 = OutputDevice(13) #Physical 33
IN2 = OutputDevice(16) #Physical 36
IN3 = OutputDevice(19) #Physical 35
IN4 = OutputDevice(20) #Physical 38

# Group the pins into a list for easy iteration
motor_pins = [IN1, IN2, IN3, IN4]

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
    for pin in motor_pins:
        pin.off()

def rotate_motor(steps, delay=0.001):
    """
    Rotates the motor a given number of steps.
    A smaller delay means faster speed, but too small will stall the motor.
    """
    try:
        for i in range(steps):
            # Find the current step in the sequence
            step_state = step_sequence[i % 8]
            
            # Apply the state to each pin
            for pin_index in range(4):
                if step_state[pin_index] != 0:
                    motor_pins[pin_index].on()
                else:
                    motor_pins[pin_index].off()
            
            # Wait before moving to the next step
            time.sleep(delay)
            
    except KeyboardInterrupt:
        print("\nMotor test interrupted by user.")
    finally:
        cleanup()

if __name__ == "__main__":
    print("Starting motor test...")
    
    # 512 steps * 8-step sequence = 4096 steps (roughly one full revolution for a 28BYJ-48)
    print("Rotating forward...")
    rotate_motor(4096, delay=0.001)
    
    time.sleep(1)
    
    # Reverse the sequence list to rotate backwards
    step_sequence.reverse()
    print("Rotating backward...")
    rotate_motor(4096, delay=0.001)
    
    print("Test complete.")
