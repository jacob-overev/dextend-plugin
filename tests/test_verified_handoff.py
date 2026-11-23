"""Run against a built check-picture (or a qemu-arm wrapper) and the real bridge."""
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

from test_card_codec import upper_slices
from test_card_transport import receive
from test_live import packet, video
from test_recovery import P, Rig, frame, wait_for


def encode(color, aa):
    size = "800x480" if aa else "640x360"
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color={color}:s={size}",
        "-frames:v", "1", "-threads", "1", "-c:v", "libx264", "-profile:v", "high",
        "-level", "3.1", "-f", "h264", "-",
    ])


def scenario(version, aa):
    black, white = (encode(color, aa) for color in ("black", "white"))
    expected = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
    top = upper_slices(expected)
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        (path / "card-top.bin").write_bytes(top)
        (path / "ccu-preparing").touch()
        rig = Rig(root, markers=True, DEXTEND_CARD_DIR=os.environ["CARD_TEST_ASSETS"],
                  YAMAHA_SMOOTH_TRANSITIONS="1", YAMAHA_VIDEO_ACK_GUARD="1",
                  **({"YAMAHA_AA_MODE": "usb"} if aa else {}))
        try:
            rig.ccu()
            (path / "ccu-preparing").unlink()
            (path / "ccu-recover").unlink(missing_ok=True)
            if aa:
                rig.source = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                rig.source.settimeout(4)
                rig.source.connect(str(rig.path))
                rig.source.sendall(packet(0xf1, struct.pack("<I", 5)))
                assert len(rig.source.recv(60, socket.MSG_WAITALL)) == 60
            else:
                rig.phone()  # Ready before the first card.
            rig.start(version=version)
            ordinal = 0

            def credit():
                nonlocal ordinal
                ordinal += 1
                if version < 5:
                    os.write(rig.master, frame(version, 0, 11, 254, 1, struct.pack(">I", ordinal)))

            def send(au):
                rig.source.sendall(packet(9, struct.pack("<II", len(au), 1) + au) if aa else video(au))

            assert receive(rig, version).startswith(top)
            credit()
            send(black)
            events = path / "projection-events"
            wait_for(lambda: "PHONE_PICTURE_BLACK" in events.read_text())
            cards = []
            for _ in range(5):
                cards.append(receive(rig, version))
                assert cards[-1].startswith(top)
                credit()
                if len(set(cards)) >= 2:
                    break
            assert len(set(cards)) >= 2
            send(white)

            def end_service(h, payload):
                if h[1] == 11 and (h[0] & 7 == 1 or (h[0] & 7 == 3 and h[2] == 0)):
                    credit()
                return h[:4] == bytes([version << 4, 11, 4, 1])

            rig.until(end_service)
            assert "PHONE_PICTURE_VERIFIED" in events.read_text()
            if version == 4:
                # A predicted packet lost during the service change makes the
                # captured IDR suitable for display, but breaks motion references.
                send(P)
            os.write(rig.master, frame(version, 0, 11, 5, 1))
            rig.video_start(version=version)
            # No additional source packet. The first payload must decode to white.
            first = receive(rig, version)
            samples = subprocess.check_output([
                "ffmpeg", "-v", "error", "-xerror", "-threads", "1", "-f", "h264", "-i", "-",
                "-frames:v", "1", "-threads", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-",
            ], input=first)
            assert samples and min(samples) > 240
            assert "VERIFIED_PICTURE_QUEUED" in events.read_text()
            credit()
            send(white)
            assert receive(rig, version) == first
            if not aa:
                # Dropping the phone during a later service transition must
                # discard the verified image before the next CCU ACK arrives.
                rig.source.close()
                rig.until(end_service)
                os.write(rig.master, frame(version, 0, 11, 5, 1))
                rig.video_start(version=version)
                assert receive(rig, version).startswith(top)
                credit()
                rig.phone()
                send(white)
                rig.until(end_service)
                rig.source.close()
                wait_for(lambda: (path / "phone-state").read_text().strip() == "waiting")
                os.write(rig.master, frame(version, 0, 11, 5, 1))
                rig.video_start(version=version)
                assert receive(rig, version).startswith(top)
        finally:
            rig.close()


if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = [pool.submit(scenario, version, aa) for version in (4, 5) for aa in (False, True)]
        for run in runs:
            run.result()
    print("PASS: black startup, animated card and verified first picture for CP/AA on SDL 4/5")
