"""Receive real independently decodable waiting pictures, then switch to a phone over SDL."""

import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from test_recovery import Rig, frame, read_frame, video, IDR, P, wait_for
from test_live import packet


def receive(rig, version):
    header = []

    def picture(h, payload):
        if h[1] == 11 and h[0] & 7 in (1, 2):
            header.append(h)
            return True
        return False

    payload = rig.until(picture, timeout=8)
    h = header[0]
    if h[0] & 7 == 2:
        size, count = struct.unpack(">II", payload)
        pieces = []
        for i in range(count):
            part, data = read_frame(rig.master)
            assert part[:4] == bytes(
                [version << 4 | 3, 11, 0 if i + 1 == count else i % 255 + 1, 1]
            )
            assert part[8:12] == h[8:12]
            pieces.append(data)
        payload = b"".join(pieces)
        assert len(payload) == size
    return payload


def run(pair):
    version, minor, aa_picture = pair
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        expected = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
        (path / "waiting.h264").write_bytes(expected)
        # The real CCU supervisor owns this barrier until the accessory exists.
        (path / "ccu-preparing").touch()
        r = Rig(
            root,
            markers=True,
            DEXTEND_CARD_DIR=os.environ["CARD_TEST_ASSETS"],
            YAMAHA_VIDEO_ACK_GUARD="1",
            YAMAHA_SMOOTH_TRANSITIONS="1",
            YAMAHA_INPLACE_TRANSITIONS="0",
            **({"YAMAHA_AA_MODE": "usb"} if aa_picture else {}),
        )
        try:
            r.ccu()
            (path / "ccu-preparing").unlink()
            (path / "ccu-recover").unlink(missing_ok=True)
            boot = int(time.clock_gettime(time.CLOCK_BOOTTIME))
            (path / "card-state").write_text(
                f"{boot} dial IAP2 {boot + 50} 1 2 0\niPhone Łucji\n"
            )
            (path / "waiting-version").write_text("1.10-beta\n")
            r.start(version=version, minor=minor, timeout=8)
            images = []
            for ordinal in range(1, 25):
                payload = receive(r, version)
                if version < 5:
                    os.write(
                        r.master,
                        frame(version, 0, 11, 254, 1, struct.pack(">I", ordinal)),
                    )
                if ordinal == 1:
                    assert payload == expected
                if payload != expected and payload not in images:
                    images.append(payload)
                    if len(images) == 2:
                        break
            assert len(images) == 2, r.text()[-2500:]
            for image in images:
                decoded = subprocess.run(
                    [
                        "ffmpeg",
                        "-v",
                        "error",
                        "-xerror",
                        "-threads",
                        "1",
                        "-f",
                        "h264",
                        "-i",
                        "-",
                        "-frames:v",
                        "1",
                        "-threads",
                        "1",
                        "-pix_fmt",
                        "yuv420p",
                        "-f",
                        "rawvideo",
                        "-",
                    ],
                    input=image,
                    check=True,
                    capture_output=True,
                )
                assert len(decoded.stdout) == 640 * 360 * 3 // 2 and not decoded.stderr
            if aa_picture:
                r.source = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                r.source.settimeout(5)
                r.source.connect(str(r.path))
                r.source.sendall(packet(0xF1, struct.pack("<I", 5)))
                assert len(r.source.recv(60, socket.MSG_WAITALL)) == 60
                aa_packet = packet(
                    9, struct.pack("<II", len(aa_picture), 1) + aa_picture
                )
            else:
                r.phone()

            # 1.9 waits for a settled phone IDR before ending the card service.
            # Drain any queued multipart card and keep issuing credits while the phone settles.
            def offer_picture():
                if aa_picture:
                    r.source.sendall(aa_packet)
                    assert len(r.source.recv(28, socket.MSG_WAITALL)) == 28
                    r.source.sendall(aa_packet)
                else:
                    r.keyframe()
                    r.source.sendall(video(IDR))

            def ended(h, p):
                nonlocal ordinal
                if h[1] == 11 and ((h[0] & 7) == 1 or ((h[0] & 7) == 3 and h[2] == 0)):
                    ordinal += 1
                    if version < 5:
                        os.write(
                            r.master,
                            frame(version, 0, 11, 254, 1, struct.pack(">I", ordinal)),
                        )
                return h[:4] == bytes([version << 4, 11, 4, 1])

            with ThreadPoolExecutor(max_workers=1) as phone:
                offered = phone.submit(offer_picture)
                r.until(ended, timeout=9)
                offered.result()
            os.write(r.master, frame(version, 0, 11, 5, 1))
            r.video_start(version=version)
            if aa_picture:
                assert len(r.source.recv(28, socket.MSG_WAITALL)) == 28
                r.source.sendall(aa_packet)
                phone_frame = receive(r, version)
                assert phone_frame != expected and phone_frame not in images
                dimensions = subprocess.check_output(
                    [
                        "ffprobe",
                        "-v",
                        "error",
                        "-f",
                        "h264",
                        "-show_entries",
                        "stream=width,height",
                        "-of",
                        "csv=p=0",
                        "-",
                    ],
                    input=phone_frame,
                ).strip()
                assert dimensions == b"680,408", dimensions
            else:
                r.keyframe()
                r.source.sendall(video(P) + video(IDR))
                r.assert_next_picture(IDR, version)
            r.source.shutdown(socket.SHUT_RDWR)
            r.until(ended, timeout=6)
            os.write(r.master, frame(version, 0, 11, 5, 1))
            r.video_start(version=version)
            r.assert_next_picture(expected, version)
            platform = "Android Auto" if aa_picture else "CarPlay"
            print(
                f"SDL {version}.{minor}: reference → two dynamic IDRs ({len(images[0])}/{len(images[1])} B) → {platform} IDR → reference",
                flush=True,
            )
        finally:
            r.close()


def stall(version):
    """Hold credits or stop reading the real PTY after a dynamic IDR."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        expected = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
        (path / "waiting.h264").write_bytes(expected)
        (path / "ccu-preparing").touch()
        r = Rig(
            tmp,
            markers=True,
            DEXTEND_CARD_DIR=os.environ["CARD_TEST_ASSETS"],
            YAMAHA_VIDEO_ACK_GUARD="1",
            YAMAHA_SMOOTH_TRANSITIONS="1",
            YAMAHA_INPLACE_TRANSITIONS="0",
        )
        try:
            r.ccu()
            (path / "ccu-preparing").unlink()
            now = int(time.clock_gettime(time.CLOCK_BOOTTIME))
            (path / "card-state").write_text(f"{now} empty NONE 0 0 0 0\n\n")
            r.start(version=version, minor=3 if version == 5 else 0)
            for credit in range(1, 24):
                picture = receive(r, version)
                if picture != expected:
                    break
                if version < 5:
                    os.write(
                        r.master,
                        frame(version, 0, 11, 254, 1, struct.pack(">I", credit)),
                    )
            assert picture != expected
            if version < 5:
                r.until(
                    lambda h, p: h[:4] == bytes([version << 4, 11, 4, 1]), timeout=17
                )
                os.write(r.master, frame(version, 0, 11, 5, 1))
                r.video_start(version=version)
                assert "VIDEO_ACK_TIMEOUT restart_count=" in r.text()
            else:
                wait_for(
                    lambda: (
                        (path / "ccu-recover").exists() and "CCU_TX_STALLED" in r.text()
                    ),
                    timeout=17,
                )
                r.disconnect_ccu()
                r.ccu()
                (path / "ccu-recover").unlink()
                r.start(version=5, minor=3)
            assert (
                "WAITING_DYNAMIC_STATIC_FALLBACK"
                in (path / "projection-events").read_text()
            )
            deadline = time.monotonic() + 4
            credit = 0
            while time.monotonic() < deadline:
                assert receive(r, version) == expected
                credit += 1
                if version < 5:
                    os.write(
                        r.master,
                        frame(version, 0, 11, 254, 1, struct.pack(">I", credit)),
                    )
            print(
                f"SDL {version}: stalled dynamic picture → recovered service → stable reference",
                flush=True,
            )
        finally:
            r.close()


if __name__ == "__main__":
    aa_picture = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=s=624x352:r=30,pad=800:480:88:64",
            "-frames:v",
            "1",
            "-threads",
            "1",
            "-c:v",
            "libx264",
            "-profile:v",
            "baseline",
            "-level",
            "3.1",
            "-f",
            "h264",
            "-",
        ]
    )
    versions = [(2, 0), (3, 0), (4, 0)] + [(5, i) for i in range(4)]
    with ThreadPoolExecutor(max_workers=4) as workers:
        list(
            workers.map(
                run,
                [(v, m, image) for image in (None, aa_picture) for v, m in versions],
            )
        )

        list(workers.map(stall, [4, 5]))
