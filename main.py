from network_connection.socket_client import SocketClient
from quadcopter_control import QuadcopterController
import time
import json

ssid = "MTNHyNetflex 2.4Ghz"
password = "79571067"

CONTROL_TOPIC = "control"
PING_TOPIC = "ping"

DEVICE_NAME = "drone"
SERVER_KEY = "WhatYouSeeIsWhatYouGet"

quadcopterControl = QuadcopterController()
authorized = False
initialized_control = False

def init_control():
    global authorized
    global initialized_control
    # Set flags first — prevents re-entrant calls triggered by PINGs
    # that arrive and are dispatched inline during init_motors()/send()
    initialized_control = True
    authorized = True
    print("Authorized by server")
    quadcopterControl.init_motors()
    print("Sending subscribe command")
    client.send(f"SUBSCRIBE {CONTROL_TOPIC}\r\n")

def on_data(raw):
    """
    raw may be:
    - a dict (already parsed)
    - a string line: 'MESSAGE {...}'
    """
    print(f"received data {raw}")
    global authorized

    # ---- Case 1: already parsed payload ----
    if isinstance(raw, dict):
        if initialized_control:
            handle_payload(raw)
        return

    # ---- Case 2: raw text line ----
    try:
        if " " not in raw:
            return

        topic, payload = raw.split(" ", 1)
        payload = json.loads(payload)

        if topic == "CONNECTION" and payload.get("status") == "authorized":
            if not initialized_control:
                init_control()
            return

        if topic == "MESSAGE":
            if initialized_control:
                handle_payload(payload)

        if topic == "PING":
            client.send("PING {}\r\n")
            if not initialized_control:
                init_control()

    except Exception as e:
        print("Malformed message ignored:", raw)


def handle_payload(payload):
    if payload.get("topic") != CONTROL_TOPIC:
        return  # ignore unrelated topics

    command = payload.get("payload")
    if not command:
        return

    print("Control command:", command)

    # === Apply quadcopter logic here ===
    if command == "idle":
        quadcopterControl.idle()
    elif command == "take-off":
        quadcopterControl.takeoff()
    elif command == "descend":
        quadcopterControl.descend()
    elif command == "increase-motor-speed":
        quadcopterControl.increase_speed()
    elif command == "decrease-motor-speed":
        quadcopterControl.decrease_speed()
    elif command == "move-top":
        quadcopterControl.move_forward()
    elif command == "move-center":
        quadcopterControl.stabilize()
    elif command == "move-bottom":
        quadcopterControl.move_backward()
    elif command == "move-left":
        quadcopterControl.move_left()
    elif command == "move-right":
        quadcopterControl.move_right()
    
    # extend with throttle/yaw/etc

def _on_disconnected():
    global initialized_control, authorized
    initialized_control = False
    authorized = False
    quadcopterControl.set_all(0)  # kill motors before attempting reconnect
    setup()

def on_socket_connected():
    print("Client connected, waiting for authorization...")
    client.send(f"AUTHORIZE {DEVICE_NAME} {SERVER_KEY}\r\n")

client = SocketClient(
    ssid,
    password,
    "192.168.0.100",
    "3000",
    conn_id=0,
    on_receive_data=on_data,
    on_disconnected=_on_disconnected,
    on_connected = on_socket_connected
)

def setup():
    if not client.connect(reconnect_on_failure=True):
        print("Client connection failed")
        return

def loop():
    client.loop()
    time.sleep(0.05)

if __name__ == "__main__":
    setup()
    while True:
        loop()
