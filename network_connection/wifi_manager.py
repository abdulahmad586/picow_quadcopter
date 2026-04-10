from machine import UART
import time
import utime

def _handle_data(data):
    """Default handler just prints (decodes bytes if needed)."""
    if isinstance(data, bytes):
        try:
            print(data.decode(errors="ignore"))
        except Exception:
            print(repr(data))
    else:
        print(data)

class WifiManager:
    def __init__(self, ssid, passkey, uart_id=0, baudrate=115200, data_handler=None):
        """
        WifiManager for ESP8266/ESP8285 in AT mode.
        - ssid, passkey: WiFi credentials
        - data_handler: function taking either bytes or str
        """
        self.ssid = ssid
        self.passkey = passkey
        self.esp_uart = UART(uart_id, baudrate)
        
        self.user_handler = data_handler or _handle_data
        self.data_handler = self._internal_data_handler

        self.connected = False

    def reconfigure_wifi(self, ssid, passkey):
        self.ssid = ssid
        self.passkey = passkey

    def set_data_handler(self, handler):
        """Set or change the data handler function."""
        self.user_handler = handler or _handle_data


    def _uart_write(self, cmd):
        """Write string or bytes to UART, always ending with CRLF if non-empty."""
        if not cmd:
            return
        if isinstance(cmd, str):
            self.esp_uart.write(cmd.encode() + b"\r\n")
        else:  # assume bytes
            self.esp_uart.write(cmd + b"\r\n")

    def _read_available(self):
        """Read raw bytes from UART. Returns b'' if nothing."""
        try:
            if self.esp_uart.any():
                raw = self.esp_uart.read()
                return raw if raw else b""
        except Exception:
            return b""
        return b""

    def _match_any(self, buf, acks):
        if not acks or not buf:
            return False

        if isinstance(acks, (list, tuple)):
            patterns = [a.encode() if isinstance(a, str) else a for a in acks]
        else:
            patterns = [acks.encode() if isinstance(acks, str) else acks]

        for p in patterns:
            if p in buf:
                return True
        return False

    def _read_until(self, acks=None, timeout_ms=5000):
        """
        Read until any ack appears or timeout.
        Returns (matched, buffer as bytes).
        """
        start = utime.ticks_ms()
        buf = b""
        while utime.ticks_diff(utime.ticks_ms(), start) < timeout_ms:
            chunk = self._read_available()
            if chunk:
                buf += chunk
                self.data_handler(chunk)  # pass raw chunk to handler
                if self._match_any(buf, acks):
                    return True, buf
            utime.sleep_ms(5)
        return False, buf

    def _flush_input(self):
        """Drain all pending UART data."""
        for _ in range(32):  # cap iterations — ESP shouldn't spam indefinitely
            if not self.esp_uart.any():
                break
            drained_data = self.esp_uart.read()
            if drained_data:
                self.data_handler(drained_data)

    def _internal_data_handler(self, data):
        if isinstance(data, bytes):
            text = data.decode("utf-8", "ignore")
        else:
            text = str(data)

        if "WIFI DISCONNECT" in text:
            print("⚠ WiFi disconnected!")
            self.connected = False

        elif "WIFI GOT IP" in text:
            print("✅ WiFi connected!")
            self.connected = True

        # Forward everything to user handler (NOT self.data_handler!)
        self.user_handler(data)



    def loop(self):
        """Call in main loop to process unsolicited messages."""
        buf = self._read_available()
        if buf:
            self.data_handler(buf)

    def check_wifi_status(self):
        self._uart_write("AT+CIPSTATUS")

        matched, buf = self._read_until(
            acks=["STATUS:2", "STATUS:3", "STATUS:4"],
            timeout_ms=2000
        )

        if b"STATUS:2" in buf:
            self.connected = True
        elif b"STATUS:4" in buf:
            self.connected = False

        return self.connected



    def esp_send_command(self, cmd, acks, timeout=5000):
        """Send AT command and wait for any of the expected ack(s)."""
        self._uart_write(cmd)
        matched, buf = self._read_until(acks=acks, timeout_ms=timeout)
        if buf:
            try:
                print("ESP Response:", buf.decode("utf-8", "ignore"))
            except Exception:
                print("ESP Response (raw):", repr(buf))
        return matched

    def esp_send_raw(self, data, acks, timeout=5000):
        """Send raw bytes (no CRLF appended) and wait for any of the expected ack(s)."""
        if isinstance(data, str):
            self.esp_uart.write(data.encode())
        else:
            self.esp_uart.write(data)
        matched, buf = self._read_until(acks=acks, timeout_ms=timeout)
        if buf:
            try:
                print("ESP Response:", buf.decode("utf-8", "ignore"))
            except Exception:
                print("ESP Response (raw):", repr(buf))
        return matched

    def connect(self):
        self.connected = False

        # Transparent mode exit sequence
        time.sleep(1)
        self.esp_uart.write(b"+++") 
        time.sleep(1)
        self._flush_input()

        # Reset
        if not self.esp_send_command("AT+RST", ["ready", "OK"], 10000):
            print("WARN: ESP reset may have failed or timed out")
        time.sleep(4)  
        self._flush_input()

        # AT check
        if not self.esp_send_command("AT", "OK", 2000):
            print("ESP not responding to AT")
            return False

        # Station mode
        if not self.esp_send_command("AT+CWMODE=1", "OK", 3000):
            print("Failed to set WiFi station mode")
            return False

        # Multiple connections
        self.esp_send_command("AT+CIPMUX=1", "OK", 2000)

        # WiFi connect
        print("Connecting to WiFi...")
        if not self.ssid or not self.passkey:
            print("SSID/password not set")
            return False

        wifi_success_tokens = ["WIFI GOT IP"]
        
        joined = self.esp_send_command(
            f'AT+CWJAP="{self.ssid}","{self.passkey}"',
            wifi_success_tokens,
            30000,
        )
        if not joined:
            print("Failed to connect to WiFi")
            return False

        # Confirm IP
        time.sleep(.5)
        self.esp_send_command("AT+CIFSR", ["OK", "+CIFSR:"], 3000)

        self.connected = True
        print("WiFi connected successfully")
        return True

    def disconnect(self):
        """Disconnect from the current WiFi network."""
        if not self.connected:
            print("Not connected to WiFi")
            return False

        if not self.esp_send_command("AT+CWQAP", "OK", 5000):
            print("Failed to disconnect from WiFi")
            return False

        self.connected = False
        print("WiFi disconnected")
        return True
