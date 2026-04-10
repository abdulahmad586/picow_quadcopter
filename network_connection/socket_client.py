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
        self._rx_queue = []
        self._pending_disconnect = False
        self._tcp_connected = False
        self._sending = False

    def _process_control_lines(self, text):
        for line in text.split("\r\n"):
            line = line.strip()
            if not line:
                continue
            if line == '0,CLOSED':
                self._pending_disconnect = True  # defer — avoid re-entering connect() from within UART read path
                self._tcp_connected = False
            else:
                print("[ESP RAW]", line)

    MAX_RX_BUF = 2048

    def _on_esp_data_received(self, data):
        # Accumulate data across calls — TCP payload may arrive in fragments
        if isinstance(data, bytes):
            data = data.decode("utf-8", "ignore")
        self._rx_buf += data
        if len(self._rx_buf) > self.MAX_RX_BUF:
            print("[WARN] RX buffer overflow, clearing")
            self._rx_buf = ""
            return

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

            # Queue instead of dispatching inline — on_receive_data may call send(),
            # and we may currently be inside send()'s _read_until, which would trigger
            # the re-entrancy guard and silently drop commands like SUBSCRIBE
            self._rx_queue.append(payload.strip())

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
            self._tcp_connected = True
            self.on_connected()
            return True
        else:
            print("Failed to establish TCP connection")
            return False

    def send(self, message: str):
        # Guard against re-entrant calls — UART data dispatched inline during
        # _read_until can trigger on_receive_data → send() while we're still
        # inside a CIPSEND sequence, corrupting the AT protocol state machine
        if self._sending:
            print(f"[WARN] send() re-entered, dropping: {message.strip()}")
            return False
        self._sending = True
        try:
            length = len(message)
            cmd = f"AT+CIPSEND={self.conn_id},{length}"
            success = self.wifi.esp_send_command(cmd, [">"])
            if not success:
                print("Failed to send data")
                return False
            # Send payload raw — do NOT use esp_send_command/_uart_write, which appends \r\n
            # and would make the actual byte count exceed the length declared above
            success = self.wifi.esp_send_raw(message, ["SEND OK"])
            if success:
                print(f"[SENT] {message}")
            else:
                print("Failed to send message")
            return success
        finally:
            self._sending = False

    def loop(self):
        self.wifi.loop()
        # Drain the receive queue here, outside any send() context, so that
        # callbacks which call send() (e.g. SUBSCRIBE after auth, PONG) never
        # race with an in-progress CIPSEND sequence
        while self._rx_queue:
            payload = self._rx_queue.pop(0)
            if self.on_receive_data:
                self.on_receive_data(payload)
        if self._pending_disconnect:
            self._pending_disconnect = False
            self.on_disconnected()
        elif not self.wifi.connected:
            # Use elif — on_disconnected() may have already reconnected above
            print("WiFi lost, attempting reconnect...")
            if self.wifi.connect():
                time.sleep(2)
                self.connect(reconnect_on_failure=True)
        elif not self._tcp_connected:
            # WiFi is up but TCP socket is down — keep retrying
            print("TCP disconnected, attempting reconnect...")
            self.connect(reconnect_on_failure=True)

    def connect(self, reconnect_on_failure=False):
        max_attempts = 10 if reconnect_on_failure else 1
        for attempt in range(max_attempts):
            if attempt > 0:
                print("Retrying TCP connection in 3 seconds...")
                time.sleep(3)
            if not self.wifi.connected and not self.wifi.connect():
                print("WiFi connection failed")
                continue
            print("Connected to WiFi, attempting socket connection")
            if self._connect_to_socket():
                return True
            print("Failed to establish TCP connection")
        return False

    def disconnect(self):
        self.wifi.disconnect()