"""Bridge to the "GlassDeck Media Bridge" browser extension.

A tiny WebSocket server on 127.0.0.1 (stdlib only).  The extension in each
Chromium-based browser (Chrome, Brave – also the Flatpak build, which has
network access but cannot run native-messaging hosts) connects to it.  When
the Now Playing tile is clicked GlassDeck asks the browsers to activate the
tab that plays that title.

Only connections whose Origin is our extension are accepted, so web pages
cannot talk to it.
"""
import base64
import hashlib
import itertools
import json
import os
import shutil
import socket
import struct
import threading
import time

PORT = 47819
PING_SECONDS = 20
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
HERE = os.path.dirname(os.path.abspath(__file__))

try:
    with open(os.path.join(HERE, "extension_id.txt"), encoding="ascii") as _fh:
        EXTENSION_ID = _fh.read().strip()
except OSError:
    EXTENSION_ID = ""
ALLOWED_ORIGINS = {"chrome-extension://" + EXTENSION_ID} if EXTENSION_ID else set()

# where the unpacked extension is offered to the user ("Load unpacked")
USER_EXT_DIR = os.path.join(
    os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
    "glassdeck-browser-extension")


def bundled_extension_dir():
    for cand in (os.path.join(os.path.dirname(HERE), "browser-extension"),
                 "/usr/share/glassdeck/browser-extension"):
        if os.path.isfile(os.path.join(cand, "manifest.json")):
            return cand
    return None


def sync_user_extension():
    """Copy the extension to a stable per-user folder (refresh on upgrade).
    Returns that folder, or None when the extension is not shipped."""
    src = bundled_extension_dir()
    if src is None:
        return None
    try:
        with open(os.path.join(src, "manifest.json"), "rb") as fh:
            new = fh.read()
        try:
            with open(os.path.join(USER_EXT_DIR, "manifest.json"), "rb") as fh:
                old = fh.read()
        except OSError:
            old = None
        same_js = False
        try:
            with open(os.path.join(src, "background.js"), "rb") as a, \
                    open(os.path.join(USER_EXT_DIR, "background.js"), "rb") as b:
                same_js = a.read() == b.read()
        except OSError:
            pass
        if old != new or not same_js:
            os.makedirs(USER_EXT_DIR, exist_ok=True)
            for name in os.listdir(src):
                path = os.path.join(src, name)
                if os.path.isfile(path):
                    shutil.copy2(path, os.path.join(USER_EXT_DIR, name))
        return USER_EXT_DIR
    except OSError:
        return None


class _Client:
    def __init__(self, sock):
        self.sock = sock
        self.browser = None
        self.lock = threading.Lock()
        self.alive = True

    def send(self, obj):
        data = json.dumps(obj).encode()
        head = bytearray([0x81])                       # FIN + text frame
        n = len(data)
        if n < 126:
            head.append(n)
        elif n < 65536:
            head.append(126)
            head += struct.pack("!H", n)
        else:
            head.append(127)
            head += struct.pack("!Q", n)
        try:
            with self.lock:
                self.sock.sendall(bytes(head) + data)
            return True
        except OSError:
            self.alive = False
            return False


class Bridge:
    def __init__(self):
        self.clients = []
        self.lock = threading.Lock()
        self.pending = {}            # request id -> [Event, result]
        self.ids = itertools.count(1)
        self.server = None
        self.error = None

    # ----------------------------------------------------------- lifecycle
    def start(self):
        if not ALLOWED_ORIGINS:
            self.error = "extension id missing"
            return False
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", PORT))
            srv.listen(8)
        except OSError as exc:
            self.error = str(exc)
            return False
        self.server = srv
        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._ping_loop, daemon=True).start()
        return True

    def connected_browsers(self):
        with self.lock:
            return sorted({c.browser for c in self.clients if c.alive and c.browser})

    # ------------------------------------------------------------- server
    def _accept_loop(self):
        while True:
            try:
                sock, _addr = self.server.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(sock,), daemon=True).start()

    def _ping_loop(self):
        while True:
            time.sleep(PING_SECONDS)
            with self.lock:
                clients = list(self.clients)
            for c in clients:
                c.send({"type": "ping"})

    def _handshake(self, sock):
        sock.settimeout(5)
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk or len(buf) > 16384:
                return False
            buf += chunk
        lines = buf.split(b"\r\n\r\n", 1)[0].decode("latin-1").split("\r\n")
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()
        key = headers.get("sec-websocket-key")
        if (not lines[0].startswith("GET ") or not key or
                headers.get("upgrade", "").lower() != "websocket" or
                headers.get("origin") not in ALLOWED_ORIGINS):
            sock.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
            return False
        accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      "Connection: Upgrade\r\nSec-WebSocket-Accept: %s\r\n\r\n"
                      % accept).encode())
        sock.settimeout(None)
        return True

    @staticmethod
    def _recv_exact(sock, n):
        data = b""
        while len(data) < n:
            chunk = sock.recv(n - len(data))
            if not chunk:
                raise ConnectionError
            data += chunk
        return data

    def _read_frame(self, sock):
        b1, b2 = self._recv_exact(sock, 2)
        opcode = b1 & 0x0F
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self._recv_exact(sock, 2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self._recv_exact(sock, 8))[0]
        if n > 1 << 20:
            raise ConnectionError
        mask = self._recv_exact(sock, 4) if b2 & 0x80 else None
        payload = bytearray(self._recv_exact(sock, n))
        if mask:
            for i in range(n):
                payload[i] ^= mask[i % 4]
        return opcode, bytes(payload)

    def _serve(self, sock):
        try:
            if not self._handshake(sock):
                sock.close()
                return
        except OSError:
            sock.close()
            return
        client = _Client(sock)
        with self.lock:
            self.clients.append(client)
        try:
            while client.alive:
                opcode, payload = self._read_frame(sock)
                if opcode == 0x8:                       # close
                    break
                if opcode == 0x9:                       # ping -> pong
                    with client.lock:
                        sock.sendall(bytes([0x8A, len(payload)]) + payload[:125])
                    continue
                if opcode != 0x1:
                    continue
                try:
                    msg = json.loads(payload.decode("utf-8"))
                except ValueError:
                    continue
                self._handle(client, msg)
        except (OSError, ConnectionError, ValueError):
            pass
        finally:
            client.alive = False
            with self.lock:
                if client in self.clients:
                    self.clients.remove(client)
            try:
                sock.close()
            except OSError:
                pass

    def _handle(self, client, msg):
        kind = msg.get("type")
        if kind == "hello":
            client.browser = str(msg.get("browser", "chromium"))[:20]
        elif kind == "result":
            slot = self.pending.get(msg.get("id"))
            if slot is not None:
                if msg.get("found") and slot[1] is None:
                    slot[1] = {"browser": client.browser,
                               "tabTitle": msg.get("tabTitle", "")}
                slot[2] -= 1
                if slot[1] is not None or slot[2] <= 0:
                    slot[0].set()

    # ---------------------------------------------------------------- API
    def focus_tab(self, title, browsers=None, timeout=1.2):
        """Ask the connected browsers (optionally only those named) to show
        the tab playing `title`.  Blocks up to `timeout` s.
        Returns {"browser", "tabTitle"} or None."""
        with self.lock:
            targets = [c for c in self.clients if c.alive and c.browser and
                       (not browsers or c.browser in browsers)]
        if not targets:
            return None
        rid = next(self.ids)
        slot = [threading.Event(), None, len(targets)]
        self.pending[rid] = slot
        try:
            sent = sum(1 for c in targets if c.send({"type": "focus", "id": rid,
                                                     "title": title}))
            if not sent:
                return None
            slot[2] = sent
            slot[0].wait(timeout)
            return slot[1]
        finally:
            self.pending.pop(rid, None)


# MPRIS bus names (org.mpris.MediaPlayer2.<app>.instanceN) -> extension names
BUS_TO_BROWSERS = {
    "chromium": ("chrome", "chromium"),     # Google Chrome registers as chromium
    "chrome": ("chrome",),
    "brave": ("brave",),
    "vivaldi": ("vivaldi",),
    "opera": ("opera",),
    "msedge": ("edge",),
    "edge": ("edge",),
}
