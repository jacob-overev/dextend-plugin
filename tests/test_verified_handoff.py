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
    source = (f"color=black:s={size},geq=lum='16+2*between(X,300,390)*between(Y,180,220)':cb=128:cr=128"
              if color == "night" else f"color={color}:s={size}")
    return subprocess.check_output([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", source,
        "-frames:v", "1", "-threads", "1", "-c:v", "libx264", "-profile:v", "baseline" if aa else "high",
        "-x264-params", "slices=4", "-qp", "1", "-level", "3.1", "-f", "h264", "-",
    ])


def check_levels():
    for name, luma, cb, expected in (
        ("black", "16", "128", 1),
        ("near-black noise", "16+mod(X+Y,2)", "128", 1),
        ("isolated pixel", "16+32*eq(X,101)*eq(Y,95)", "128", 1),
        ("night detail", "16+2*between(X,150,200)*between(Y,150,202)", "128", 0),
        ("chroma detail", "16", "128+3*between(X,60,80)", 0),
        ("outside crop", "16", "128+70*lt(X,40)", 1),
    ):
        source = f"color=black:s=800x480,geq=lum='{luma}':cb='{cb}':cr=128"
        picture = subprocess.check_output([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", source, "-frames:v", "1",
            "-threads", "1", "-c:v", "libx264", "-profile:v", "high", "-qp", "1",
            "-bsf:v", "h264_metadata=crop_left=88:crop_right=88:crop_top=40:crop_bottom=40",
            "-f", "h264", "-",
        ])
        result = subprocess.run([os.environ["DEXTEND_PICTURE_CHECK"]], input=picture)
        assert result.returncode == expected, (name, result.returncode)


def scenario(version, aa):
    black, visible = (encode(color, aa) for color in ("black", "night"))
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
            for _ in range(16):
                cards.append(receive(rig, version))
                assert cards[-1].startswith(top)
                credit()
                if len(set(cards)) >= 2:
                    break
            assert len(set(cards)) >= 2
            send(visible)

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
            # No additional source packet. The first payload must contain the near-black pattern.
            first = receive(rig, version)
            samples = subprocess.check_output([
                "ffmpeg", "-v", "error", "-xerror", "-threads", "1", "-f", "h264", "-i", "-",
                "-frames:v", "1", "-threads", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-",
            ], input=first)
            assert samples and min(samples) == 0 and 1 <= max(samples) <= 4
            assert "VERIFIED_PICTURE_QUEUED" in events.read_text()
            credit()
            send(visible)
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
                send(visible)
                rig.until(end_service)
                rig.source.close()
                wait_for(lambda: (path / "phone-state").read_text().strip() == "waiting")
                os.write(rig.master, frame(version, 0, 11, 5, 1))
                rig.video_start(version=version)
                assert receive(rig, version).startswith(top)
        finally:
            rig.close()


if __name__ == "__main__":
    check_levels()
    with ThreadPoolExecutor(max_workers=4) as pool:
        runs = [pool.submit(scenario, version, aa) for version in (4, 5) for aa in (False, True)]
        for run in runs:
            run.result()
    print("PASS: black startup, animated card and verified first picture for CP/AA on SDL 4/5")
