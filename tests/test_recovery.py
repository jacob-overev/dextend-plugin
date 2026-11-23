# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

"""Fault injection through real PTYs/Unix sockets; no dongle or CCU needed."""

import json
import os
import pty
import select
import socket
import struct
import subprocess
import tempfile
import time
import tty
from pathlib import Path
from test_probe import frame, read_frame
from test_live import packet, video

IDR = b"\0\0\0\1\x67sps\0\0\0\1\x68pps\0\0\0\1\x65fresh"
P = b"\0\0\0\1\x41predicted"


def wait_for(predicate, timeout=5):
    until = time.monotonic() + timeout
    while time.monotonic() < until:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("condition timed out")


class Rig:
    def __init__(self, root, markers=False, **overrides):
        self.root = Path(root)
        self.path = self.root / "phone.sock"
        self.device = self.root / "ccu"
        self.log = self.root / "bridge.log"
        self.master = self.slave = None
        self.source = None
        env = dict(
            os.environ,
            YAMAHA_CARPLAY_SOCKET=str(self.path),
            YAMAHA_WAITING_FRAME=os.environ["YAMAHA_WAITING_FRAME"],
        )
        env.pop("YAMAHA_RUNTIME", None)
        if markers:
            env["YAMAHA_RUNTIME"] = str(self.root)
        env.pop("YAMAHA_CCU_STATE", None)
        env.update(overrides)
        log_offset = self.log.stat().st_size if self.log.exists() else 0
        self.process = subprocess.Popen(
            [os.environ["YAMAHA_PROBE_CMD"], str(self.device), "--live", str(self.log), "0"],
            env=env,
        )
        # bind() creates the path before listen() can accept the first phone.
        # The bridge writes this milestone after listen() succeeds.
        try:
            wait_for(lambda: self.log.exists() and
                     b"CARPLAY_IPC_LISTEN path=" in self.log.read_bytes()[log_offset:])
        except AssertionError:
            self.close()
            raise

    def phone(self):
        self.source = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.source.settimeout(3)
        self.source.connect(str(self.path))
        self.source.sendall(packet(0xF1, struct.pack("<I", 3)) + packet(5, struct.pack("<I", 3)))
        return self.source

    def ccu(self):
        self.master, self.slave = pty.openpty()
        tty.setraw(self.slave)
        self.device.unlink(missing_ok=True)
        self.device.symlink_to(os.ttyname(self.slave))

    def rpc(self, function, body, kind=2, correlation=0, version=4):
        data = json.dumps(body).encode()
        os.write(
            self.master,
            frame(
                version,
                1,
                7,
                0,
                1,
                struct.pack(">III", (kind << 28) | function, correlation, len(data)) + data,
            ),
        )

    def until(self, predicate, timeout=5):
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            if select.select([self.master], [], [], 0.1)[0]:
                h, p = read_frame(self.master)
                if h[1:3] == bytes([0, 0]):
                    os.write(self.master, frame(h[0] >> 4, 0, 0, 255, h[3]))
                if predicate(h, p):
                    return p
        raise AssertionError("expected CCU frame missing")

    def start(self, accept=True, video_accept=True, timeout=5, *, version=4, minor=0):
        def start_request(h, p):
            return h[:4] == bytes([0x10, 7, 1, 0])

        self.until(start_request, timeout)
        reply = b"\0\0\0\1"
        if version == 5:
            os.write(self.master, frame(5, 0, 7, 3, 0))
            assert self.until(start_request) == bson(protocolVersion="5.3.0")
            routes = {"videoServiceTransports": [1]} if minor else {}
            reply = bson(protocolVersion=f"5.{minor}.0", hashId=1, mtu=131072, **routes)
        os.write(self.master, frame(version, 0, 7, 2, 1, reply))
        self.until(lambda h, p: h[1] == 7 and len(p) > 12 and struct.unpack_from(">I", p)[0] == 1)
        self.rpc(1, {"success": accept}, kind=1, correlation=1, version=version)
        if accept:
            if version == 5:
                answer_video_capability(self)
            self.rpc(32768, {"hmiLevel": "FULL"}, version=version)
            if video_accept:
                self.video_start(version=version)
            else:
                self.until(lambda h, p: h[1:3] == bytes([11, 1]))

    def video_start(self, timeout=5, *, version=4):
        self.until(lambda h, p: h[:4] == bytes([version << 4, 11, 1, 1]), timeout)
        ack = bson(mtu=131072) if version == 5 else b""
        os.write(self.master, frame(version, 0, 11, 2, 1, ack))

    def assert_next_picture(self, expected, version):
        # The first complete access unit must be decodable. A later matching IDR
        # would hide an old predicted frame sent too early during the handoff.
        def picture(h, p):
            if h[1] != 11:
                return False
            assert h[0] >> 4 == version and h[3] == 1
            if h[0] & 7 == 1:
                assert p == expected
                return True
            assert h[0] & 7 == 2 and h[2] == 0
            size, count = struct.unpack(">II", p)
            assert size == len(expected) and 1 < count <= size
            data = bytearray()
            for i in range(count):
                part, payload = read_frame(self.master)
                sequence = 0 if i == count - 1 else i % 255 + 1
                assert part[:4] == bytes([version << 4 | 3, 11, sequence, 1])
                assert part[8:12] == h[8:12] and payload
                data.extend(payload)
            assert data == expected
            return True

        self.until(picture)

    def keyframe(self):
        got = b""
        while len(got) < 28:
            got += self.source.recv(28 - len(got))
        assert got == packet(6, struct.pack("<III", 4, 12, 12)), got

    def assert_video(self, payload):
        self.until(lambda h, p: h[1] == 11 and (h[0] & 7) == 1 and p == payload)

    def disconnect_ccu(self):
        os.close(self.master)
        os.close(self.slave)
        self.master = self.slave = None
        self.device.unlink(missing_ok=True)

    def text(self):
        return self.log.read_text()

    def close(self):
        if self.source:
            self.source.close()
        self.process.terminate()
        self.process.wait(timeout=3)
        if self.master is not None:
            os.close(self.master)
        if self.slave is not None:
            os.close(self.slave)


def main():
    waiting = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
    with tempfile.TemporaryDirectory() as directory:
        r = Rig(directory)
        try:
            # Phone starts before any CCU; drain substantially more than IPC capacity.
            r.phone()
            for _ in range(250):
                r.source.sendall(video(P + b"x" * 16000))
            assert r.process.poll() is None
            r.ccu()
            r.start()
            r.keyframe()
            assert "WAITING_FOR_CARPLAY_FRAME" not in r.text()
            r.source.sendall(video(P) + video(IDR) + video(P))
            r.assert_video(IDR)
            r.assert_video(P)
            os.write(r.master, frame(4, 0, 11, 254, 1, b"\0\0\0\1"))
            print("OK: CarPlay without CCU, bounded draining, direct fresh IDR for ready phone")

            # HMI close must preserve the same phone socket, reopening needs fresh IDR.
            r.rpc(32768, {"hmiLevel": "NONE"})
            time.sleep(0.1)
            r.source.sendall(video(P))
            r.rpc(32768, {"hmiLevel": "FULL"})
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: navigation leave/re-enter keeps phone session and resynchronizes")

            # Physical CCU removal must not close the phone or stop draining video.
            r.disconnect_ccu()
            for _ in range(100):
                r.source.sendall(video(P + b"x" * 16000))
            wait_for(lambda: "CCU reason=" in r.text())
            r.ccu()
            r.start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: CCU unplug/replug retains original phone socket")

            # Phone disappearance displays a card but preserves SDL registration.
            r.source.close()
            r.source = None
            r.until(lambda h, p: h[1:3] == bytes([11, 4]) and p == b"\0\0\0\1")
            os.write(r.master, frame(4, 0, 11, 5, 1))
            r.video_start()
            r.assert_video(waiting)
            r.phone()
            r.until(lambda h, p: h[1:3] == bytes([11, 4]))
            os.write(r.master, frame(4, 0, 11, 5, 1))
            r.video_start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: phone disconnect/reconnect preserves CCU and replaces waiting card")

            # EndService and StartService NAK must retry without a manual navigation toggle.
            os.write(r.master, frame(4, 0, 11, 4, 1))
            r.until(lambda h, p: h[1:3] == bytes([11, 1]))
            os.write(r.master, frame(4, 0, 11, 3, 1))
            r.video_start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: video EndService/NAK automatically recover")

            # Unregistered app and rejected registration recover on the same bridge process.
            r.rpc(32769, {"reason": "PROTOCOL_VIOLATION"})
            r.start(accept=False)
            r.start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: app unregistration/rejected registration retry independently")

            # A corrupt peer cannot kill the bridge or a healthy phone client.
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as bad:
                bad.connect(str(r.path))
                bad.sendall(b"bad header" * 3)
            time.sleep(0.1)
            r.source.sendall(video(P))
            r.assert_video(P)
            print("OK: malformed unrelated IPC client isolated")

            # CCU stops reading while source continues: queue must remain bounded and
            # recover CCU without disconnecting the source. Exceeds kernel + app buffers.
            for _ in range(180):
                r.source.sendall(video(P + b"x" * 64000))
            wait_for(lambda: "CCU_TX_QUEUE_FULL" in r.text() or "CCU_TX_STALLED" in r.text())
            assert r.process.poll() is None
            r.source.sendall(video(P))
            print("OK: blocked CCU cannot block phone ingestion; queue recovery bounded")
        finally:
            r.close()

    # CCU can start with no phone at all, and malformed USB triggers a retry.
    with tempfile.TemporaryDirectory() as directory:
        r = Rig(directory)
        try:
            r.ccu()
            r.start()
            r.assert_video(waiting)
            os.write(r.master, b"\xff" + b"\0" * 11)
            r.start()
            r.assert_video(waiting)
            print("OK: CCU alone serves waiting card and malformed USB recovers")
        finally:
            r.close()

    # Exercise the actual handoff protocol between the bridge and AOA worker.
    with tempfile.TemporaryDirectory() as directory:
        r = Rig(directory, markers=True)
        try:
            r.phone()
            r.ccu()
            (r.root / "ccu-recover").unlink(missing_ok=True)
            r.start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            (r.root / "ccu-preparing").touch()
            wait_for(lambda: (r.root / "ccu-fd").read_text().strip() == "closed")
            assert not (r.root / "ccu-recover").exists(), (
                "bridge must not request a second reset during prepare"
            )
            for _ in range(100):
                r.source.sendall(video(P + b"x" * 16000))
            (r.root / "ccu-preparing").unlink()
            r.start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: AOA worker can reset CCU after fd release without restarting phone")
            r.rpc(32771, {"buttonName": "PRESET_6", "buttonPressMode": "LONG"})
            r.keyframe()
            deadline = time.monotonic() + 12
            while not (r.root / "phone-restart").exists() and time.monotonic() < deadline:
                if select.select([r.master], [], [], 0.1)[0]:
                    h, p = read_frame(r.master)
                    if h[1:3] == bytes([0, 0]):
                        os.write(r.master, frame(4, 0, 0, 255, 1))
            assert (r.root / "phone-restart").read_text() == "keyframe_timeout"
            assert (r.root / "ccu-fd").read_text().strip() == "open"
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            print("OK: Home refresh with missing IDR requests phone recovery, keeps CCU")

        finally:
            r.close()

    with tempfile.TemporaryDirectory() as directory:
        r = Rig(directory)
        try:
            r.phone()
            r.ccu()
            r.until(lambda h, p: h[:4] == bytes([0x10, 7, 1, 0]))
            # Ignore StartService; second handshake must be automatic.
            r.start(video_accept=False, timeout=12)
            # Ignore the first video StartService too; heartbeat replies keep RPC alive.
            r.video_start(timeout=12)
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            assert "RPC_RETRY_WITH_PROTOCOL_VERSION" in r.text() and "VIDEO_ACK_TIMEOUT" in r.text()
            print("OK: lost RPC StartService ACK and video ACK recover after deadlines")
        finally:
            r.close()


def ipc_recovery():
    with tempfile.TemporaryDirectory() as directory:
        r = Rig(directory, markers=True, YAMAHA_IAP2_WIFI_ROUTER_TEST="1")
        peers = []

        def client(kind):
            peer = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            peers.append(peer)
            peer.settimeout(4)
            peer.connect(str(r.path))
            peer.sendall(packet(0xF1, struct.pack("<I", kind)))
            return peer

        def receive(peer, size):
            result = bytearray()
            while len(result) < size:
                chunk = peer.recv(size - len(result))
                assert chunk, "IPC peer closed before the message was complete"
                result.extend(chunk)
            return result

        try:
            source = r.phone()
            control = packet(6, struct.pack("<II", 5, 102) + b"hello")
            source.sendall(control)
            time.sleep(0.1)
            assert not (Path(directory) / "phone-restart").exists()
            iap = client(32)
            assert receive(iap, len(control)) == control, (
                "handover must preserve early control bytes"
            )
            iap.sendall(control)
            assert receive(source, len(control)) == control
            # iAP2 phase values must not masquerade as receiver phase changes.
            iap.sendall(packet(5, struct.pack("<I", 1)))
            time.sleep(0.1)
            assert "CARPLAY_PHASE phase=1" not in r.text()
            replacement = client(32)
            assert iap.recv(1) == b"", "new registration must close stale iAP2 owner"
            source.sendall(control)
            assert receive(replacement, len(control)) == control
            (Path(directory) / "iap2-wifi-active").touch()
            replacement.close()
            wait_for(lambda: (Path(directory) / "iap2-wifi-request").exists())
            source.sendall(control)
            wait_for(lambda: (Path(directory) / "phone-restart").exists(), timeout=10)
            assert r.process.poll() is None, "phone recovery must preserve bridge/SDL process"
            assert "peer timeout" in r.text()
            print(
                "OK: exact early handover delivery, bidirectional IPC, sender isolation, client replacement, bounded missing-peer recovery"
            )
        finally:
            for peer in peers:
                peer.close()
            r.close()


def video_ack_guard():
    with tempfile.TemporaryDirectory() as root:
        r = Rig(root, YAMAHA_VIDEO_ACK_GUARD="1")
        try:
            r.ccu()
            r.phone()
            r.start()
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            for _ in range(3):
                r.source.sendall(video(P))
                r.assert_video(P)
            r.source.sendall(video(P))
            time.sleep(0.2)
            assert "VIDEO_GUARD_PAUSED sent=4 acked=0" in r.text(), r.text()
            # Partial ACKs must not resume video; RPC stays available while paused.
            os.write(r.master, frame(4, 0, 11, 254, 1))
            r.source.sendall(video(P))
            time.sleep(0.2)
            assert "VIDEO_GUARD_RESUME" not in r.text()
            os.write(r.master, frame(4, 0, 0, 0, 1))

            def heartbeat(h, p):
                assert not (h[1] == 11 and (h[0] & 7) == 1), "video resumed before backlog drained"
                return h[1:3] == bytes([0, 255])

            r.until(heartbeat)
            for _ in range(3):
                os.write(r.master, frame(4, 0, 11, 254, 1))
            r.keyframe()
            r.source.sendall(video(P) + video(IDR))
            r.assert_video(IDR)
            assert "VIDEO_GUARD_RESUME" in r.text()
            assert "RECOVERY CCU" not in r.text().split("VIDEO_GUARD_PAUSED", 1)[1]
            assert r.process.poll() is None and r.source.fileno() >= 0
        finally:
            r.close()
    print(
        "OK: four outstanding frames pause video; backlog drains before fresh IDR resume; RPC/phone preserved"
    )


def bson(**fields):
    data = bytearray()
    for key, value in fields.items():
        if isinstance(value, str):
            encoded = value.encode() + b"\0"
            kind, raw = 2, struct.pack("<I", len(encoded)) + encoded
        elif isinstance(value, list):
            kind, raw = 4, bson(**{str(i): item for i, item in enumerate(value)})
        elif key == "mtu":
            kind, raw = 18, struct.pack("<q", value)
        else:
            kind, raw = 16, struct.pack("<i", value)
        data.extend(bytes([kind]) + key.encode() + b"\0" + raw)
    return struct.pack("<I", len(data) + 5) + data + b"\0"


def answer_video_capability(rig, formats=None):
    request = rig.until(lambda h, p: h[1] == 7 and p[:4] == struct.pack(">I", 48))
    assert json.loads(request[12:]) == {"systemCapabilityType": "VIDEO_STREAMING"}
    rig.rpc(48, {"success": True, "systemCapability": {
        "systemCapabilityType": "VIDEO_STREAMING",
        "videoStreamingCapability": {"supportedFormats": formats if formats is not None else
                                     [{"protocol": "RAW", "codec": "H264"}], "maxBitrate": 512000}
    }}, kind=1, correlation=48, version=5)


def display_session(version, minor=0):
    """Drive the real bridge over a PTY, including multipart RAI and media."""
    with tempfile.TemporaryDirectory() as root:
        r = Rig(root, YAMAHA_VIDEO_ACK_GUARD="1")
        try:
            r.phone()
            r.ccu()

            def tx(kind, service, info, payload=b"", session=1):
                os.write(r.master, frame(version, kind, service, info, session, payload))

            def notification(**fields):
                body = json.dumps(fields).encode()
                tx(1, 7, 0, struct.pack(">III", 0x20008000, 0, len(body)) + body)

            def barrier(forbid_video=False, forbid_controls=False):
                tx(0, 0, 0)

                def heartbeat(h, p):
                    if forbid_video:
                        assert h[1] != 11, (h, p[:30])
                    if forbid_controls:
                        assert h[1] != 7, (h, p[:30])
                    return h[1:3] == bytes([0, 255])

                r.until(heartbeat)

            r.until(lambda h, p: h[:4] == bytes([0x10, 7, 1, 0]))
            if version == 5:
                tx(0, 7, 3, session=0)
                offer = r.until(lambda h, p: h[:4] == bytes([0x10, 7, 1, 0]))
                assert offer == bson(protocolVersion="5.3.0")
            routes = {"videoServiceTransports": [2, 1]} if minor else {}
            ack = bson(protocolVersion=f"5.{minor}.0", hashId=42, mtu=1024, **routes) if version == 5 else b"hash"
            tx(0, 7, 2, ack)
            r.until(lambda h, p: h[1] == 7 and p[:4] == struct.pack(">I", 1))
            body = json.dumps({"success": True, "displayCapabilities": {"screenParams": {
                "resolution": {"resolutionWidth": 800, "resolutionHeight": 480}}}}).encode()
            msg = struct.pack(">III", 0x10000001, 1, len(body)) + body
            tx(2, 7, 0, struct.pack(">II", len(msg), 2))
            tx(3, 7, 1, msg[:50])
            barrier(forbid_video=True)
            tx(3, 7, 0, msg[50:])
            if version == 5:
                answer_video_capability(r)
            notification(hmiLevel="FULL", videoStreamingState="NOT_STREAMABLE")
            barrier(forbid_video=True)
            notification(hmiLevel="LIMITED", videoStreamingState="STREAMABLE", windowID=0)
            offer = r.until(lambda h, p: h[1:3] == bytes([11, 1]))
            if version == 5:
                assert offer == bson(width=640, height=360, videoCodec="H264", videoProtocol="RAW")
            else:
                assert offer == b""
            tx(0, 11, 2, bson(mtu=256, width=640, height=360) if version == 5 else b"")
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            notification(hmiLevel="BACKGROUND", windowID=1)
            if version < 5:
                tx(0, 11, 254)
            r.source.sendall(video(P))
            r.assert_video(P)
            notification(hmiLevel="LIMITED", videoStreamingState="NOT_STREAMABLE")
            barrier(forbid_video=True)
            r.source.sendall(video(P))
            barrier(forbid_video=True)
            notification(hmiLevel="FULL", videoStreamingState=None, windowID=None)
            r.keyframe()
            if version < 5:
                tx(0, 11, 254)
            r.source.sendall(video(P) + video(IDR))
            r.assert_video(IDR)
            if version == 5:
                for _ in range(8):
                    r.source.sendall(video(P))
                    r.assert_video(P)
            if version in (2, 5):
                unit = P + b"x" * 3000
                r.source.sendall(video(unit))
                first = r.until(lambda h, p: h[1] == 11 and h[0] & 7 == 2)
                size, count = struct.unpack(">II", first)
                mtu = 256 if version == 5 else 1488
                assert size == len(unit) and count == (size + mtu - 1) // mtu
                restored = bytearray()
                for i in range(count):
                    seq = 0 if i == count - 1 else i + 1
                    part = r.until(lambda h, p: h[:3] == bytes([version << 4 | 3, 11, seq]))
                    assert 0 < len(part) <= mtu
                    restored.extend(part)
                assert restored == unit
            assert "DISPLAY_RESOLUTION width=800 height=480" in r.text()
            assert "VIDEO_GUARD_PAUSED" not in r.text()
        finally:
            r.close()


def declined_video_capabilities():
    for denial in ("secondary-only", "unsupported-format", "hmi-denial"):
        with tempfile.TemporaryDirectory() as root:
            r = Rig(root)
            try:
                r.ccu()
                r.until(lambda h, p: h[:4] == bytes([0x10, 7, 1, 0]))
                routes = [2] if denial == "secondary-only" else [1]
                tags = bson(protocolVersion="5.3.0", hashId=11, videoServiceTransports=routes)
                os.write(r.master, frame(5, 0, 7, 2, 1, tags))
                r.until(lambda h, p: h[1] == 7 and p[:4] == struct.pack(">I", 1))
                registration = {"success": True}
                if denial == "hmi-denial":
                    registration["hmiCapabilities"] = {"videoStreaming": False}
                r.rpc(1, registration, kind=1, correlation=1, version=5)
                if denial == "unsupported-format":
                    answer_video_capability(r, [{"protocol": "RTP", "codec": "H265"}])
                r.rpc(32768, {"hmiLevel": "FULL", "videoStreamingState": "STREAMABLE"}, version=5)
                os.write(r.master, frame(5, 0, 0, 0, 1))
                def heartbeat(h, payload):
                    assert h[1] != 11, (denial, h)
                    return h[1:3] == bytes([0, 255])
                r.until(heartbeat)
                assert r.process.poll() is None
            finally:
                r.close()


def unsupported_video_profile():
    with tempfile.TemporaryDirectory() as root:
        r = Rig(root)
        try:
            r.ccu()
            r.until(lambda h, p: h[:4] == bytes([0x10, 7, 1, 0]))
            os.write(r.master, frame(5, 0, 7, 2, 1, bson(hashId=11)))
            r.until(lambda h, p: h[1] == 7 and p[:4] == struct.pack(">I", 1))
            r.rpc(1, {"success": True}, kind=1, correlation=1, version=5)
            answer_video_capability(r)
            r.rpc(32768, {"hmiLevel": "FULL"}, version=5)
            r.until(lambda h, p: h[1:3] == bytes([11, 1]))
            os.write(r.master, frame(5, 0, 11, 2, 1, bson(width=1280, height=720)))
            assert r.until(lambda h, p: h[1:3] == bytes([11, 4])) == b""
            os.write(r.master, frame(5, 0, 11, 5, 1) + frame(5, 0, 0, 0, 1))
            r.until(lambda h, p: h[1:3] == bytes([0, 255]))
            assert "INCOMPATIBLE_VIDEO_PROFILE" in r.text()
            assert "WAITING_FOR_CARPLAY_FRAME" not in r.text()
        finally:
            r.close()


def recover_video_only(version):
    with tempfile.TemporaryDirectory() as root:
        r = Rig(root, YAMAHA_VIDEO_ACK_GUARD="1")
        try:
            r.ccu()
            r.phone()
            r.start(version=version)
            r.keyframe()
            r.source.sendall(video(IDR) + video(P) * 4)
            wait_for(lambda: "VIDEO_GUARD_PAUSED" in r.text())
            for _ in range(3):
                os.write(r.master, frame(version, 0, 11, 254, 1))
            # One missing credit must not leave the stream paused indefinitely.
            assert r.until(lambda h, p: h[1:3] == bytes([11, 4]), timeout=12) == b"\0\0\0\1"
            os.write(r.master, frame(version, 0, 11, 5, 1))
            r.video_start(version=version)
            r.keyframe()
            r.source.sendall(video(P) + video(IDR))
            r.assert_next_picture(IDR, version)
            assert "VIDEO_ACK_TIMEOUT restart_count=1" in r.text()
            assert r.text().count("RPC_SERVICE_ACK:") == 1
        finally:
            r.close()


def recover_waiting_card(version, minor=0):
    with tempfile.TemporaryDirectory() as root:
        r = Rig(root, markers=True, YAMAHA_WIRELESS_VIDEO_WATCHDOG="1")
        try:
            (Path(root) / "phone-mode").write_text("wireless\n")
            r.ccu()
            (Path(root) / "ccu-recover").unlink(missing_ok=True)
            r.phone()
            r.start(version=version, minor=minor)
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_video(IDR)
            wait_for(lambda: "WIRELESS_VIDEO_PROBE" in r.text())
            r.source.sendall(video(P))
            r.assert_video(P)
            assert "RECOVERY_source_timeout" not in r.text()
            r.until(lambda h, p: h[1:3] == bytes([11, 4]), timeout=8)
            os.write(r.master, frame(version, 0, 11, 5, 1))
            r.video_start(version=version)
            r.assert_next_picture(Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes(), version)
            r.source.sendall(packet(5, struct.pack("<I", 3)))
            r.until(lambda h, p: h[1:3] == bytes([11, 4]))
            os.write(r.master, frame(version, 0, 11, 5, 1))
            r.video_start(version=version)
            r.keyframe()
            r.source.sendall(video(P) + video(IDR))
            r.assert_next_picture(IDR, version)
            assert r.text().count("RPC_SERVICE_ACK:") == 1
            assert "RECOVERY_source_timeout" in r.text()
            assert "WAITING_CARD_QUEUED" in (Path(root) / "projection-events").read_text()
        finally:
            r.close()


def recover_blocked_v5_usb(minor):
    with tempfile.TemporaryDirectory() as root:
        r = Rig(root, markers=True, YAMAHA_VIDEO_ACK_GUARD="1")
        recovery = Path(root) / "ccu-recover"
        try:
            r.ccu()
            recovery.unlink(missing_ok=True)
            r.phone()
            r.start(version=5, minor=minor)
            r.keyframe()
            r.source.sendall(video(IDR))
            r.assert_next_picture(IDR, 5)
            # A healthy v5 link must keep delivering with zero legacy ACKs.
            for _ in range(12):
                r.source.sendall(video(P))
                r.assert_next_picture(P, 5)
            # Stop consuming from USB. One picture exceeds the PTY output buffer.
            r.source.sendall(video(P + b"x" * 64000))
            wait_for(lambda: recovery.exists() and "CCU_TX_STALLED" in r.text())
            assert "VIDEO_GUARD_PAUSED" not in r.text()
            r.disconnect_ccu()
            r.ccu()
            recovery.unlink()
            r.start(version=5, minor=minor)
            r.keyframe()
            r.source.sendall(video(P) + video(IDR))
            r.assert_next_picture(IDR, 5)
            assert r.text().count("RPC_SERVICE_ACK:") == 2
        finally:
            r.close()


def display_geometry_order(phone_first, saved_legacy=False):
    with tempfile.TemporaryDirectory() as root:
        if saved_legacy:
            (Path(root) / "aa-video-session").write_text("[624,352,44,76,32,40,130]")
        r = Rig(root, markers=True, YAMAHA_AA_MODE="usb")
        def connect_aa():
            peer = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            peer.settimeout(3)
            peer.connect(str(r.path))
            peer.sendall(packet(0xf1, struct.pack("<I", 5)))
            data = bytearray()
            while len(data) < 60:
                part = peer.recv(60 - len(data))
                assert part, "AA connection closed before LinkParam"
                data.extend(part)
            return peer, struct.unpack_from("<II", data, 28)
        peer = None
        try:
            if phone_first:
                peer, view = connect_aa()
                assert view == (624, 400)
            r.ccu()
            (Path(root) / "ccu-recover").unlink(missing_ok=True)
            r.until(lambda h, p: h[:4] == bytes([0x10, 7, 1, 0]))
            os.write(r.master, frame(4, 0, 7, 2, 1, b"hash"))
            r.until(lambda h, p: h[1] == 7 and p[:4] == struct.pack(">I", 1))
            r.rpc(1, {"success": True, "displayCapabilities": {"screenParams": {
                "resolution": {"resolutionWidth": 800, "resolutionHeight": 480}}}},
                  kind=1, correlation=1)
            wait_for(lambda: "DISPLAY_RESOLUTION width=800 height=480" in r.text())
            if phone_first:
                wait_for(lambda: (Path(root) / "phone-restart").is_file())
                assert (Path(root) / "phone-restart").read_text() == "display_geometry_changed"
                peer.close()
                peer = None
            peer, view = connect_aa()
            assert view == (800, 480)
        finally:
            if peer is not None:
                peer.close()
            r.close()


if __name__ == "__main__":
    main()
    ipc_recovery()
    video_ack_guard()
    for negotiated_version in (2, 3, 4, 5):
        display_session(negotiated_version)
    for minor in (1, 2, 3):
        display_session(5, minor)
    declined_video_capabilities()
    unsupported_video_profile()
    print("OK: SDL 2/3/4/5, fragmented RPC and H.264, main-window permission and profile refusal")
    for version in (2, 3, 4):
        recover_video_only(version)
        recover_waiting_card(version)
        print(f"OK: SDL {version} missing credit, waiting card and fresh phone picture")
    for minor in range(4):
        recover_blocked_v5_usb(minor)
        recover_waiting_card(5, minor)
        print(f"OK: SDL 5.{minor} blocked USB, waiting card and fresh phone picture")
    display_geometry_order(False)
    display_geometry_order(True)
    display_geometry_order(False, saved_legacy=True)
