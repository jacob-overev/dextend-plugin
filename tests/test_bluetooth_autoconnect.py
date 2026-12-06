# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

"""Exercise authentication, framing, asynchronous signals and rejected calls."""

import os
import socket
import struct
import subprocess
import tempfile
import threading
from pathlib import Path


def exact(s, n):
    b = b""
    while len(b) < n:
        r = s.recv(n - len(b))
        assert r
        b += r
    return b


def request(s):
    h = exact(s, 16)
    body, serial, n = struct.unpack_from("<III", h, 4)
    return serial, exact(s, ((n + 7) // 8) * 8 + body)


def response(serial, kind=2):
    fields = b"\x05\x01u\0" + struct.pack("<I", serial)
    return struct.pack("<BBBBIII", 108, kind, 0, 1, 0, 20, len(fields)) + fields


for args, method in [
    ([], b"AutoConnect\0"),
    (["--listen"], b"Listen\0"),
    (["--forget", "02:00:00:00:00:01"], b"ForgetBluetoothAddr\0"),
    (["--connect", "02:00:00:00:00:01", "AAP"], b"Connect\0"),
    (["--connect", "02:00:00:00:00:01", "IAP2"], b"Connect\0"),
    (["--connect", "02:00:00:00:00:01", "AUTO"], b"Connect\0"),
]:
    for outcome in ("ok", "reject", "lost"):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "bus")
            server = socket.socket(socket.AF_UNIX)
            server.bind(path)
            server.listen()
            errors = []

            def serve():
                try:
                    s, _ = server.accept()
                    with s:
                        line = b""
                        while not line.endswith(b"\r\n"):
                            line += exact(s, 1)
                        assert line.startswith(b"\0AUTH EXTERNAL ")
                        s.sendall(b"OK 1234\r\n")
                        assert exact(s, 7) == b"BEGIN\r\n"
                        serial, payload = request(s)
                        assert serial == 1 and b"Hello\0" in payload
                        s.sendall(response(1))
                        serial, payload = request(s)
                        assert (
                            serial == 2
                            and method in payload
                            and b"org.riddle.BluetoothControl\0" in payload
                        )
                        if args and args[0] == "--connect":
                            service = b"" if args[2] == "AUTO" else args[2].encode()
                            assert b"\x08\x01g\0\x02ss\0" in payload
                            address = args[1].encode()
                            body = struct.pack("<I", len(address)) + address + b"\0"
                            body += bytes(-len(body) % 4)
                            body += struct.pack("<I", len(service)) + service + b"\0"
                            assert payload.endswith(body)
                        if args and args[0] == "--forget":
                            assert payload.endswith(struct.pack("<I", 17) + b"02:00:00:00:00:01\0")
                            assert b"\x08\x01g\0\x01s\0" in payload
                        if outcome == "lost":
                            return
                        signal = struct.pack("<BBBBIII", 108, 4, 0, 1, 0, 21, 0)
                        data = signal + response(2, 3 if outcome == "reject" else 2)
                        for i in range(0, len(data), 3):
                            s.sendall(data[i : i + 3])
                except Exception as e:
                    errors.append(e)

            t = threading.Thread(target=serve)
            t.start()
            result = subprocess.run(
                [os.environ["YAMAHA_BT_CONTROL_CMD"]] + args,
                env=dict(os.environ, YAMAHA_DBUS_SOCKET=path),
                capture_output=True,
                timeout=6,
            )
            t.join(2)
            server.close()
            assert not t.is_alive() and not errors, errors
            assert result.returncode == {"ok": 0, "reject": 5, "lost": 6}[outcome], result
            assert (b"accepted=1" in result.stdout) == (outcome == "ok")

with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
    path = str(Path(tmp) / "bus")
    server.bind(path)
    server.listen()
    for peer in ("02:00:00:00:00:0", "02-00:00:00:00:01", "02:00:00:00:00:0g"):
        for args in (["--connect", peer, "AUTO"], ["--forget", peer]):
            result = subprocess.run(
                [os.environ["YAMAHA_BT_CONTROL_CMD"]] + args,
                env=dict(os.environ, YAMAHA_DBUS_SOCKET=path),
                capture_output=True,
                timeout=2,
            )
            assert result.returncode == 2, result
    server.setblocking(False)
    try:
        connection, _ = server.accept()
    except BlockingIOError:
        pass
    else:
        connection.close()
        raise AssertionError("Invalid address reached the Bluetooth bus")

print("OK: valid D-Bus requests handled; malformed addresses rejected before bus access")

# A complete browse response without AA is distinct from an unavailable server.
name = b"Wireless Android Auto Protocol"
attribute = b"\x09\x01\x00\x25" + bytes([len(name)]) + name
service = b"\x35" + bytes([len(attribute)]) + attribute
present = b"\x35" + bytes([len(service)]) + service
for records, continuation, wanted in [
    (present, b"\0", 0),
    (b"\x35\x00", b"\0", 1),
    (present, b"\x01\x01", 2),
]:
    data = struct.pack(">H", len(records)) + records + continuation
    response_bytes = struct.pack(">BHH", 7, 1, len(data)) + data
    with tempfile.TemporaryDirectory() as tmp, socket.socket(socket.AF_UNIX) as server:
        path = str(Path(tmp) / "sdp")
        server.bind(path)
        server.listen()
        client = subprocess.Popen(
            [os.environ["YAMAHA_BT_CONTROL_CMD"], "--aap-sdp"],
            env=dict(os.environ, YAMAHA_SDP_SOCKET=path),
        )
        with server.accept()[0] as connection:
            assert exact(connection, 18) == bytes.fromhex("060001000d35031910020fff350309010000")
            connection.sendall(response_bytes)
        assert client.wait(timeout=2) == wanted
print("OK: local SDP distinguishes ready, missing and incomplete AAP results")
