from machine import Pin, PWM
import time

# ===== ESC CONFIGURATION =====
DEFAULT_PWM_FREQ = 50
US_IDLE = 1000     # your ESC's minimum throttle (idle)
US_MIN = 1040
US_MAX = 2000    # your ESC's maximum throttle
US_RANGE = US_MAX - US_MIN

# ===== MOTOR PINS =====
MOTORS = {
    "A1": 2,   # UP
    "B2": 5,   # RIGHT (anticlockwise)
    "A2": 4,   # DOWN
    "B1": 3,   # LEFT
}

MOTOR_FREQS = {
    "A1": DEFAULT_PWM_FREQ,   # UP
    "B2": DEFAULT_PWM_FREQ,   # RIGHT (anticlockwise)
    "A2": DEFAULT_PWM_FREQ,   # DOWN
    "B1": DEFAULT_PWM_FREQ,   # LEFT
}

class QuadcopterController:

    # ===== INITIALIZE PWM OBJECTS =====
    motor_pwm = {}

    def init_motors(self):
        print("Initializing ESCs...")
        for name, pin in MOTORS.items():
            pwm = PWM(Pin(pin))
            pwm_freq = MOTOR_FREQS.get(name, DEFAULT_PWM_FREQ)
            print(f"Setting motor {name} on pin {pin} to {pwm_freq}Hz")
            pwm.freq(pwm_freq)
            self.motor_pwm[name] = pwm

            # Reset ESC
            self.set_us(name, US_IDLE)
        time.sleep(1)

        # Begin beep cycle
        for name in MOTORS:
            self.set_us(name, US_IDLE)
        time.sleep(5)

    # ===== LOW LEVEL SETTERS =====
    def set_us(self, motor, us):
        """Set exact microsecond value for a given motor."""
        duty = int((us / 20000) * 65535)
        self.motor_pwm[motor].duty_u16(duty)

    def set_percent(self, motor, percent):
        """0–100% throttle mapped to ESC range."""
        percent = max(0, min(100, percent))
        us = US_MIN + (percent / 100) * US_RANGE
        self.set_us(motor, us)

    def set_all(self, percent):
        """Set throttle for all motors."""
        for m in MOTORS:
            self.set_percent(m, percent)

    # ===== HIGH-LEVEL FLIGHT CONTROL =====

    # Your baseline speed (hover throttle)
    BASE_SPEED = 30     # tune this later

    current_speed = BASE_SPEED

    def idle(self):
        """Low speed with no takeoff."""
        self.set_all(10)

    def takeoff(self):
        """Low takeoff thrust."""
        global current_speed
        current_speed = self.BASE_SPEED
        self.set_all(self.BASE_SPEED)

    def increase_speed(self, step=5):
        """Increase throttle for all motors."""
        global current_speed
        current_speed = min(100, current_speed + step)
        self.set_all(current_speed)

    def decrease_speed(self, step=5):
        """Decrease throttle for all motors."""
        global current_speed
        current_speed = max(0, current_speed - step)
        self.set_all(current_speed)

    def descend(self):
        """Reduce throttle to land."""
        for s in range(current_speed, 5, -2):
            self.set_all(s)
            time.sleep(0.1)
        self.set_all(0)

    # ===== DIRECTIONAL CONTROL =====

    MOVE_STEP = 10  # % difference to apply

    def move_right(self):
        """
        Drone moves right by increasing left motors
        and decreasing right motors.
        """
        self.set_percent("B1", current_speed + self.MOVE_STEP)  # LEFT ↑
        self.set_percent("B2", current_speed - self.MOVE_STEP)  # RIGHT ↓
        self.set_percent("A1", current_speed)
        self.set_percent("A2", current_speed)

    def move_left(self):
        self.set_percent("B1", current_speed - self.MOVE_STEP)
        self.set_percent("B2", current_speed + self.MOVE_STEP)
        self.set_percent("A1", current_speed)
        self.set_percent("A2", current_speed)

    def move_forward(self):
        self.set_percent("A1", current_speed + self.MOVE_STEP)  # FRONT ↑
        self.set_percent("A2", current_speed - self.MOVE_STEP)  # BACK ↓
        self.set_percent("B1", current_speed)
        self.set_percent("B2", current_speed)

    def move_backward(self):
        self.set_percent("A1", current_speed - self.MOVE_STEP)
        self.set_percent("A2", current_speed + self.MOVE_STEP)
        self.set_percent("B1", current_speed)
        self.set_percent("B2", current_speed)

    # ===== RETURN to HOVER =====
    def stabilize(self):
        self.set_all(current_speed)


    def run_test(self):
        """Simple test sequence for motors."""
        self.init_motors()
        time.sleep(2)
        print("Taking off...")
        self.set_all(1)
        # set_percent("A2", 0.05)

        time.sleep(5)
        # print("Stopping...")

        # idle()
        # time.sleep(3)

        # takeoff()
        # time.sleep(2)

        # move_forward()
        # time.sleep(1)

        # stabilize()
        # time.sleep(1)

        # move_right()
        # time.sleep(1)

        # stabilize()
        # time.sleep(1)

        # descend()
        
        # init_motors()
        # takeoff()
        # time.sleep(2)

        # print("Increasing speed...")
        # for _ in range(5):
        #     increase_speed(10)
        #     time.sleep(1)

        # print("Decreasing speed...")
        # for _ in range(5):
        #     decrease_speed(10)
        #     time.sleep(1)

        # print("Moving right...")
        # move_right()
        # time.sleep(2)
        # stabilize()

        # print("Moving left...")
        # move_left()
        # time.sleep(2)
        # stabilize()

        # print("Moving forward...")
        # move_forward()
        # time.sleep(2)
        # stabilize()

        # print("Moving backward...")
        # move_backward()
        # time.sleep(2)
        # stabilize()

        # print("Descending...")
        # descend()
        # print("Test complete.")

if __name__ == "__main__":
    controller = QuadcopterController()
    controller.run_test()