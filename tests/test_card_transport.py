"""Receive real independently decodable waiting pictures, then switch to a phone over SDL."""

import os
from pathlib import Path
import socket
import select
import struct
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from test_recovery import Rig, frame, read_frame, video, IDR, P, wait_for, bson
from test_live import packet
from test_card_codec import upper_slices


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


def assert_dx101_picture(actual, expected):
    # The ring after the second line advances on the dongle clock.
    # Both title and error text decode identically above its first macroblock row.
    from test_card_codec import decode, FRAME, W
    a, b = decode(actual), decode(expected)
    assert len(a) == len(b) == FRAME and a[:288 * W] == b[:288 * W]
    assert sum(abs(x - y) > 12 for x, y in zip(a, b)) < 250


def run(pair):
    version, minor, aa_picture = pair
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        expected = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
        top = upper_slices(expected)
        (path / "card-top.bin").write_bytes(top)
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
            (path / "waiting-version").write_bytes((Path(__file__).resolve().parents[1] / "VERSION").read_bytes())
            r.start(version=version, minor=minor, timeout=8)
            images = []
            for ordinal in range(1, 25):
                payload = receive(r, version)
                if version < 5:
                    os.write(
                        r.master,
                        frame(version, 0, 11, 254, 1, struct.pack(">I", ordinal)),
                    )
                assert payload != expected and payload.startswith(top)
                if payload not in images:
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
            now = int(time.clock_gettime(time.CLOCK_BOOTTIME))
            (path / "card-state").write_text(f"{now} failure NONE 0 0 0 101\n\n")
            assets = Path(os.environ["CARD_TEST_ASSETS"])
            returned = subprocess.check_output([assets/"card-paint", assets, path, "waiting"])
            assert returned != expected and returned not in images
            r.source.shutdown(socket.SHUT_RDWR)
            r.until(ended, timeout=6)
            os.write(r.master, frame(version, 0, 11, 5, 1))
            r.video_start(version=version)
            assert_dx101_picture(receive(r, version), returned)
            platform = "Android Auto" if aa_picture else "CarPlay"
            print(
                f"SDL {version}.{minor}: two dynamic IDRs ({len(images[0])}/{len(images[1])} B) → {platform} IDR → current status",
                flush=True,
            )
        finally:
            r.close()


def reject_incomplete_first_render():
    """A bad first result must never be queued as video or disable the renderer."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        assets = Path(os.environ["CARD_TEST_ASSETS"])
        reference = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
        (path / "card-top.bin").write_bytes(upper_slices(reference))
        (path / "ccu-preparing").touch()
        for name in ("card.yuv", "card.font"):
            (path / name).symlink_to(assets / name)
        program = path / "card-paint"
        program.write_text("#!/bin/sh\ncat \"$2/card-top.bin\"\n")
        program.chmod(0o700)
        boot = int(time.clock_gettime(time.CLOCK_BOOTTIME))
        (path / "card-state").write_text(f"{boot} failure NONE 0 0 0 101\n\n")
        expected = subprocess.check_output([assets / "card-paint", path, path, "waiting"])
        r = Rig(tmp, markers=True, DEXTEND_CARD_DIR=tmp, YAMAHA_SMOOTH_TRANSITIONS="1")
        try:
            r.ccu()
            (path / "ccu-preparing").unlink()
            r.start()
            events = path / "projection-events"
            wait_for(lambda: events.exists() and "WAITING_DYNAMIC_FORMAT_REJECTED" in events.read_text())
            replacement = path / "replacement"
            (path / "encoder").symlink_to(assets / "card-paint")
            replacement.write_text(
                '#!/bin/sh\nif mkdir "$2/render-once" 2>/dev/null; then\n'
                '    exec "$2/encoder" "$@"\nfi\nsleep 2\nexit 1\n'
            )
            replacement.chmod(0o700)
            replacement.replace(program)
            assert_dx101_picture(receive(r, 4), expected)
            deadline = time.monotonic() + 1.3
            while time.monotonic() < deadline:
                if select.select([r.master], [], [], 0.05)[0]:
                    header, _ = read_frame(r.master)
                    assert header[1] != 11 or (header[0] & 7) == 0, "replayed a consumed render"
            assert r.process.poll() is None
            print("Rejected incomplete first render → first SDL picture contains the current status", flush=True)
        finally:
            r.close()


def stall(version):
    """Hold credits or stop reading the real PTY after a dynamic IDR."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        expected = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
        top = upper_slices(expected)
        (path / "card-top.bin").write_bytes(top)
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
            picture = receive(r, version)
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
                "WAITING_DYNAMIC_RECOVERY"
                in (path / "projection-events").read_text()
            )
            deadline = time.monotonic() + 4
            credit = 0
            recovered = set()
            while time.monotonic() < deadline:
                picture = receive(r, version)
                assert picture != expected and picture.startswith(top)
                recovered.add(picture)
                credit += 1
                if version < 5:
                    os.write(
                        r.master,
                        frame(version, 0, 11, 254, 1, struct.pack(">I", credit)),
                    )
            assert len(recovered) > 1
            print(
                f"SDL {version}: stalled dynamic picture → recovered service → changing status",
                flush=True,
            )
        finally:
            r.close()


def calibration(version):
    """A fresh decoder session per geometry, including expiration and phone handoff."""
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        assets = path / "assets"
        assets.mkdir()
        for name in ("card-paint", "card.font", "card.yuv"):
            (assets / name).symlink_to(Path(os.environ["CARD_TEST_ASSETS"]) / name)
        examples = {}
        for variant in "abd":
            name = f"aa-test-{variant}.h264"
            source = Path(__file__).resolve().parents[1] / "src" / "assets" / name
            (assets / name).symlink_to(source)
            examples[variant] = source.read_bytes()
        top = upper_slices(Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes())
        (path / "card-top.bin").write_bytes(top)
        (path / "ccu-preparing").touch()
        request = path / "aa-test-request"
        def select_test(variant, lifetime=120):
            temp = request.with_suffix(".new")
            temp.write_text(f"{variant} {int(time.monotonic()) + lifetime}\n")
            temp.replace(request)

        r = Rig(root, markers=True, DEXTEND_CARD_DIR=str(assets),
                YAMAHA_VIDEO_ACK_GUARD="1", YAMAHA_INPLACE_TRANSITIONS="1")
        def restart_video():
            r.until(lambda h, p: h[:4] == bytes([version << 4, 11, 4, 1]))
            os.write(r.master, frame(version, 0, 11, 5, 1))
            offer = r.until(lambda h, p: h[:4] == bytes([version << 4, 11, 1, 1]))
            if version == 5:
                assert offer == bson(width=640, height=360, videoCodec="H264", videoProtocol="RAW")
            else:
                assert not offer
            ack = bson(width=640, height=360, mtu=16384) if version == 5 else b""
            os.write(r.master, frame(version, 0, 11, 2, 1, ack))

        def next_picture():
            image = receive(r, version)
            if version < 5:
                os.write(r.master, frame(version, 0, 11, 254, 1, struct.pack(">I", 1)))
            return image

        try:
            r.ccu()
            (path / "ccu-preparing").unlink()
            (path / "ccu-recover").unlink(missing_ok=True)
            r.start(version=version, minor=3 if version == 5 else 0)
            assert next_picture().startswith(top)
            for variant in "ab":
                select_test(variant)
                restart_video()
                assert next_picture() == examples[variant]
            r.rpc(32768, {"hmiLevel": "NONE"}, version=version)
            wait_for(lambda: "HMI_STATUS full=0 video_allowed=0" in r.text())
            select_test("d")
            # Also let the normal poll and a retry interval pass while HMI is hidden.
            time.sleep(0.35)
            assert "AA_DISPLAY_TEST_QUEUED variant=d" not in r.text()
            r.rpc(32768, {"hmiLevel": "FULL"}, version=version)
            restart_video()
            assert next_picture() == examples["d"]

            request.unlink()
            restart_video()
            assert next_picture().startswith(top)
            select_test("a", 3)
            restart_video()
            assert next_picture() == examples["a"]
            restart_video()  # deadline elapsed while the test was active
            assert next_picture().startswith(top)

            (assets / "aa-test-b.h264").unlink()
            select_test("b")
            wait_for(lambda: "AA_DISPLAY_TEST_UNAVAILABLE variant=b" in r.text())
            assert next_picture().startswith(top)
            select_test("d")
            restart_video()
            assert next_picture() == examples["d"]
            r.phone().sendall(video(IDR))
            restart_video()
            wait_for(lambda: not request.exists())
            r.keyframe()
            r.source.sendall(video(IDR))
            assert next_picture() == IDR
            select_test("a")
            wait_for(lambda: not request.exists())
            r.source.shutdown(socket.SHUT_RDWR)
            restart_video()
            assert next_picture().startswith(top)
            print(f"SDL {version}: calibration A/B/D, HMI, expiry, stop, missing asset and phone priority", flush=True)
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
        list(workers.map(calibration, [4, 5]))
    reject_incomplete_first_render()
