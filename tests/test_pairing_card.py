"""Decode the first SDL picture following a new Bluetooth pairing attempt."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time

from test_card_codec import decode, upper_slices
from test_card_transport import receive
from test_recovery import Rig, frame


def comparison_row(stream):
    y = decode(stream)
    return b"".join(y[row * 640 + 16:row * 640 + 250] for row in range(241, 273))


def session(root, version):
    assets = Path(os.environ["CARD_TEST_ASSETS"])
    (root / "card-top.bin").write_bytes(upper_slices(Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()))
    now = int(time.clock_gettime(time.CLOCK_BOOTTIME))
    (root / "card-state").write_text(f"{now} pair NONE {now + 120} 0 0 0\n\n")
    expected = {}
    for code in ("", "000042", "000007"):
        picture = subprocess.check_output([assets / "card-paint", assets, root, "waiting"],
                                         env=dict(os.environ, DEXTEND_PAIR_DIGITS=code))
        expected[code] = comparison_row(picture)
    assert len(set(expected.values())) == len(expected)

    path = str(root / "radio")
    rig = Rig(root, markers=True, TEST_RADIO_SOCKET=path, DEXTEND_CARD_DIR=str(assets))
    try:
        rig.ccu()
        (root / "ccu-recover").unlink(missing_ok=True)
        rig.start(version=version, minor=3 if version == 5 else 0)
        ordinal = 0

        def next_row(code):
            nonlocal ordinal
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                stream = receive(rig, version)
                ordinal += 1
                if version == 4:
                    os.write(rig.master, frame(4, 0, 11, 254, 1, struct.pack(">I", ordinal)))
                pixels = comparison_row(stream)
                if pixels == expected[code]:
                    return
                # During the one-second qualification only a neutral frame is valid.
                assert code and pixels == expected[""], (version, ordinal, code)
            raise AssertionError((version, ordinal, code))


        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as radio:
            def event(kind, payload):
                radio.sendto(bytes([4, kind, len(payload)]) + payload, path)

            def local(peer, auth=5):
                radio.sendto(bytes([1, 0x2b, 4, 9]) + peer + bytes([1, 0, auth]), path)

            def compare(peer, value):
                event(51, peer + struct.pack("<I", value))

            a, b = bytes(range(6)), bytes(range(1, 7))
            next_row("")
            for peer, code in [(a, 42), (a, 7), (b, 42)]:
                # Omit completion on purpose. The very first replacement must be neutral.
                event(49, peer)
                next_row("")
                event(50, peer + bytes([1, 0, 5]))
                local(peer)
                if peer == b:
                    compare(a, 7)  # late request for the previous phone
                compare(peer, code)
                next_row(f"{code:06d}")
            # Multiple transitions in one read cycle, with the SAME six digits.
            event(50, b + bytes([1, 0, 5]))
            event(49, b)
            local(b)
            compare(b, 42)
            next_row("000042")
            # An outgoing reconnect can finish using an existing bond (no new code).
            radio.sendto(bytes([1, 5, 4, 13]) + a + bytes(7), path)
            next_row("")
            event(49, b)
            event(50, b + bytes([1, 0, 5]))
            local(b)
            compare(b, 7)
            next_row("000007")
            event(54, bytes([5]) + b)
            next_row("")
            # Just Works, including the HCI confirmation event, stays neutral.
            event(50, a + bytes([1, 0, 4]))
            event(49, a)
            local(a, 4)
            compare(a, 7)
            next_row("")
    finally:
        rig.close()


if __name__ == "__main__":
    for protocol in (4, 5):
        with tempfile.TemporaryDirectory() as folder:
            session(Path(folder), protocol)
        print(f"SDL {protocol}: first replacement frame, same/other peer, retry, cancellation and Just Works passed.")
