import time
import lgpio
from gpiozero import OutputDevice


# ============================================================
# LOAD CELL / HX711
# ============================================================

class HX711:
    def __init__(self, dt_pin, sck_pin, chip=4):
        self.dt_pin = dt_pin
        self.sck_pin = sck_pin

        self.h = lgpio.gpiochip_open(chip)

        lgpio.gpio_claim_input(self.h, self.dt_pin)
        lgpio.gpio_claim_output(self.h, self.sck_pin)
        lgpio.gpio_write(self.h, self.sck_pin, 0)

    def read_raw(self):
        # Wait until HX711 says data is ready
        timeout = time.monotonic() + 1.0

        while lgpio.gpio_read(self.h, self.dt_pin) == 1:
            if time.monotonic() > timeout:
                raise TimeoutError("HX711 did not become ready")
            time.sleep(0.001)

        count = 0

        # Read 24 bits
        for _ in range(24):
            lgpio.gpio_write(self.h, self.sck_pin, 1)

            count <<= 1

            if lgpio.gpio_read(self.h, self.dt_pin):
                count += 1

            lgpio.gpio_write(self.h, self.sck_pin, 0)

        # 25th pulse = Channel A, gain 128
        lgpio.gpio_write(self.h, self.sck_pin, 1)
        lgpio.gpio_write(self.h, self.sck_pin, 0)

        # Convert 24-bit two's complement
        if count & 0x800000:
            count -= 0x1000000

        return count

    def average_raw(self, samples=10):
        values = []

        for _ in range(samples):
            values.append(self.read_raw())

        return sum(values) / len(values)

    def close(self):
        lgpio.gpio_free(self.h, self.dt_pin)
        lgpio.gpio_free(self.h, self.sck_pin)
        lgpio.gpiochip_close(self.h)


# ============================================================
# CALIBRATED LOAD CELL
# ============================================================

class LoadCell:
    def __init__(self, hx711, zero_offset=0, grams_per_count=1.0):
        self.hx711 = hx711
        self.zero_offset = zero_offset
        self.grams_per_count = grams_per_count

    def read_grams(self, samples=5):
        raw = self.hx711.average_raw(samples)

        grams = (raw - self.zero_offset) * self.grams_per_count

        return max(0.0, grams)

    def tare(self, samples=20):
        self.zero_offset = self.hx711.average_raw(samples)
        return self.zero_offset


# ============================================================
# STEPPER MOTOR
# ============================================================

class StepperMotor:
    STEP_SEQUENCE = [
        [1, 0, 0, 0],
        [1, 1, 0, 0],
        [0, 1, 0, 0],
        [0, 1, 1, 0],
        [0, 0, 1, 0],
        [0, 0, 1, 1],
        [0, 0, 0, 1],
        [1, 0, 0, 1]
    ]

    def __init__(self, pins):
        self.pins = [OutputDevice(pin) for pin in pins]
        self.step_index = 0

    def step(self, direction=1, delay=0.002):
        self.step_index = (
            self.step_index + direction
        ) % len(self.STEP_SEQUENCE)

        state = self.STEP_SEQUENCE[self.step_index]

        for pin, value in zip(self.pins, state):
            if value:
                pin.on()
            else:
                pin.off()

        time.sleep(delay)

    def stop(self):
        for pin in self.pins:
            pin.off()

    def close(self):
        self.stop()

        for pin in self.pins:
            pin.close()


# ============================================================
# SPICE DISPENSER
# ============================================================

class SpiceDispenser:
    def __init__(
        self,
        motor,
        load_cell,
        max_dispense_grams=100
    ):
        self.motor = motor
        self.load_cell = load_cell
        self.max_dispense_grams = max_dispense_grams

    def current_weight(self):
        return self.load_cell.read_grams()

    def dispense(
        self,
        target_grams,
        step_delay=0.002,
        tolerance=0.5,
        timeout=30
    ):
        if target_grams <= 0:
            raise ValueError("Target weight must be greater than zero")

        if target_grams > self.max_dispense_grams:
            raise ValueError("Target exceeds maximum dispense amount")

        starting_weight = self.current_weight()

        print(f"Starting weight: {starting_weight:.2f} g")
        print(f"Target dispense: {target_grams:.2f} g")

        start_time = time.monotonic()

        try:
            while True:

                # Current container weight
                current_weight = self.current_weight()

                dispensed = starting_weight - current_weight

                print(
                    f"Current: {current_weight:.2f} g | "
                    f"Dispensed: {dispensed:.2f} g"
                )

                # Target reached
                if dispensed >= target_grams - tolerance:
                    break

                # Safety timeout
                if time.monotonic() - start_time > timeout:
                    raise TimeoutError(
                        "Dispensing timed out"
                    )

                # Run motor
                self.motor.step(
                    direction=1,
                    delay=step_delay
                )

        finally:
            self.motor.stop()

        final_weight = self.current_weight()

        actual_dispensed = starting_weight - final_weight

        print(
            f"Dispensing complete: "
            f"{actual_dispensed:.2f} g"
        )

        return actual_dispensed


# ============================================================
# EXAMPLE
# ============================================================

if __name__ == "__main__":

    hx = HX711(
        dt_pin=2,
        sck_pin=3
    )

    load_cell = LoadCell(
        hx711=hx,

        # These MUST eventually come from calibration
        zero_offset=0,
        grams_per_count=0.001
    )

    motor = StepperMotor(
        pins=[6, 13, 19, 26]
    )

    dispenser = SpiceDispenser(
        motor=motor,
        load_cell=load_cell
    )

    try:
        print("Current weight:")
        print(load_cell.read_grams())

        print("\nDispensing 5 grams...")

        dispenser.dispense(
            target_grams=5
        )

    except KeyboardInterrupt:
        print("Stopped by user.")

    finally:
        motor.close()
        hx.close()
