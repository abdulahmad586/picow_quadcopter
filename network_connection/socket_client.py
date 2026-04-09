from network_connection.wifi_manager import WifiManager
import time 


def _default_disconnect():
    print("Socket server closed connection, attach your own disconnection handler")

def _default_connect():
    print("Socket server connected, attactch your own connection handler")


class SocketClient:
    
    def __init__(self, wifiSSID, wifiPasskey, remote_ip, remote_port, conn_id=0, on_receive_data=None, on_disconnected=_default_disconnect, on_connected=_default_connect):
        self.wifi = WifiManager(wifiSSID, wifiPasskey, data_handler=self._on_esp_data_received)
        self.remote_ip = remote_ip
        self.remote_port = remote_port
        self.conn_id = conn_id
        self.on_receive_data = on_receive_data
        self.on_disconnected = on_disconnected
        self.on_connected = on_connected
        self._rx_buf = ""
        self._pending_disconnect = False

    def _process_control_lines(self, text):
        for line in text.split("\r\n"):
            line = line.strip()
            if not line:
                continue
            if line == '0,CLOSED':
                self._pending_disconnect = True  # defer — avoid re-entering connect() from within UART read path
            else:
                print("[ESP RAW]", line)

    def _on_esp_data_received(self, data):
        # Accumulate data across calls — TCP payload may arrive in fragments
        if isinstance(data, bytes):
            data = data.decode("utf-8", "ignore")
        self._rx_buf += data

        while True:
            ipd_idx = self._rx_buf.find("+IPD")

            if ipd_idx == -1:
                # No pending IPD — treat everything as control/status lines
                self._process_control_lines(self._rx_buf)
                self._rx_buf = ""
                break

            # Process any control lines that arrived before the +IPD marker
            if ipd_idx > 0:
                self._process_control_lines(self._rx_buf[:ipd_idx])
                self._rx_buf = self._rx_buf[ipd_idx:]

            # Buffer now starts with "+IPD" — need full header up to ":"
            colon_idx = self._rx_buf.find(":")
            if colon_idx == -1:
                break  # Header incomplete, wait for more data

            # Parse expected payload length from "+IPD,<conn>,<len>"
            header = self._rx_buf[:colon_idx]
            parts = header.split(",")
            try:
                expected_len = int(parts[-1])
            except (ValueError, IndexError):
                print("[TCP RAW]", self._rx_buf[:colon_idx + 1])
                self._rx_buf = self._rx_buf[colon_idx + 1:]
                continue

            payload_start = colon_idx + 1
            if len(self._rx_buf) < payload_start + expected_len:
                break  # Payload incomplete, wait for more data

            payload = self._rx_buf[payload_start:payload_start + expected_len]
            self._rx_buf = self._rx_buf[payload_start + expected_len:]

            if self.on_receive_data:
                self.on_receive_data(payload.strip())

    def _connect_to_socket(self):
        if not self.wifi.connected:
            print("Wifi is not connected")
            return False

        # Build AT command properly
        cmd = f'AT+CIPSTART={self.conn_id},"TCP","{self.remote_ip}",{self.remote_port}'
        
        # Attempt connection with expected responses
        success = self.wifi.esp_send_command(cmd, ["OK", "ALREADY CONNECTED", "CONNECT"], 10000)
        
        if success:
            print(f"TCP connection to {self.remote_ip}:{self.remote_port} established")
            self.on_connected()
            return True
        else:
            print("Failed to establish TCP connection")
            return False

    def send(self, message: str):
        # Send message to the TCP server
        length = len(message)
        cmd = f"AT+CIPSEND={self.conn_id},{length}"
        success = self.wifi.esp_send_command(cmd, [">"])
        if not success:
            print("Failed to send data")
            return False
        # Now send actual data
        success = self.wifi.esp_send_command(message, ["SEND OK"])
        if success:
            print(f"[SENT] {message}")
        else:
            print("Failed to send message")
        return success

    def loop(self):
        self.wifi.loop()
        if self._pending_disconnect:
            self._pending_disconnect = False
            self.on_disconnected()
        if not self.wifi.connected:
            print("WiFi lost, attempting reconnect...")
            if self.wifi.connect():
                time.sleep(2)
                self.connect(reconnect_on_failure=True)

    def connect(self, reconnect_on_failure=False):
        if self.wifi.connected or self.wifi.connect():
            print("Connected to wifi, attempting socket connection")
            socket_connected = self._connect_to_socket()
            if not socket_connected and reconnect_on_failure:
                print("Failed to establish TCP connection, retrying in 3 seconds")
                time.sleep(3)
                return self.connect(reconnect_on_failure=True)
            else:
                if not socket_connected:
                    print("Failed to establish TCP connection")
                return socket_connected 

    def disconnect(self):
        self.wifi.disconnect()