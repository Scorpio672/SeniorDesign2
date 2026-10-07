#sample class for stepper motor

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
