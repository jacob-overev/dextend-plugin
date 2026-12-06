"""Decode the actual renderer output for every message, including Unicode and long metadata."""

import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

START_CODE = re.compile(rb"\x00\x00(?:\x00)?\x01")
W, H = 640, 360
FRAME = W * H * 3 // 2


def decode(stream):
    return subprocess.run(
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
            "-threads",
            "1",
            "-vsync",
            "0",
            "-pix_fmt",
            "yuv420p",
            "-f",
            "rawvideo",
            "-",
        ],
        input=stream,
        capture_output=True,
        check=True,
    ).stdout


def units(stream):
    return START_CODE.split(stream)[1:]


def upper_slices(frame):
    offsets = list(START_CODE.finditer(frame))
    assert [frame[m.end()] & 31 for m in offsets] == [9, 7, 8, 6, 5, 5, 5, 5]
    return frame[:offsets[6].start()]


def verify():
    assets = Path(os.environ["CARD_TEST_ASSETS"])
    fixture = Path(os.environ["YAMAHA_WAITING_FRAME"]).read_bytes()
    top = upper_slices(fixture)
    reference_units = units(fixture)
    reference = decode(fixture)
    pictures, rasters = [], []
    cases = [
        (s, 0, "waiting", 0)
        for s in (
            "empty",
            "idle",
            "start",
            "first",
            "dial",
            "incoming",
            "channel",
            "negotiate",
            "wifi",
            "wifi_retry",
            "image",
            "usb",
            "wired",
            "pair",
            "silent",
            "geometry",
            "receiver",
        )
    ]
    codes = [
        101,
        102,
        103,
        104,
        105,
        110,
        111,
        112,
        113,
        200,
        201,
        202,
        210,
        211,
        212,
        301,
        302,
        303,
        401,
        402,
        403,
        501,
        502,
        503,
        504,
        505,
        506,
        900,
        999,
    ]
    cases += [("failure", code, "waiting", 0) for code in codes]
    cases += [("image", 0, focus, 0) for focus in ("image", "background", "resume")]
    cases += [("dial", 0, "waiting", 90)]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "card-top.bin").write_bytes(top)
        (work / "waiting-version").write_bytes((Path(__file__).resolve().parents[1] / "VERSION").read_bytes())
        (work / "card-revision").write_text("CPC200-0123456789012")
        start = int(time.clock_gettime(time.CLOCK_BOOTTIME))
        for i, (state, code, focus, age) in enumerate(cases):
            deadline = start + 200 if i % 3 else start - 1
            name = ("WŁączony 📱 " * 12) if i % 2 else "Łucja"
            platform = ("IAP2", "AAP", "AUTO")[i % 3]
            (work / "card-state").write_text(
                f"{start - age} {state} {platform} {deadline} 2 8 {code}\n{name}\n"
            )
            args = [assets / "card-paint", assets, work, focus]
            au = subprocess.check_output(args)
            nal = units(au)
            assert [v[0] & 31 for v in nal] == [9, 7, 8, 6, 5, 5, 5, 5]
            assert nal[:6] == reference_units[:6]
            assert len(au) <= 40000, (state, code, len(au))
            pictures.append(au)
            rasters.append(subprocess.check_output(args + ["--yuv"]))
        (work / "card-state").unlink()
        first = subprocess.check_output(args)
        assert first != fixture and len(decode(first)) == FRAME
        time.sleep(1.05)
        second = subprocess.check_output(args)
        assert first != second and second != fixture and len(decode(second)) == FRAME
        # Changing one value must preserve all other rows, even when it needs an ellipsis.
        (work / "card-revision").unlink()
        (work / "card-state").write_text(f"{start} failure NONE 0 0 0 101\n\n")
        plain = subprocess.check_output(args + ["--yuv"])
        (work / "card-revision").write_text("YMA0-WN16-0003-PREPRODUCTION-LONG")
        expanded = subprocess.check_output(args + ["--yuv"])
        delta = [i for i, (a, b) in enumerate(zip(plain, expanded)) if a != b]
        panel_delta = [i for i in delta if i < W * H and i % W >= 474]
        assert panel_delta and all(i % W < 624 and 207 <= i // W < 222 for i in panel_delta)
        assert all(i % W >= 474 or (16 <= i % W < 432 and 340 <= i // W < 344)
                   for i in delta if i < W * H)
        background = (assets / "card.yuv").read_bytes()
        for raster in (plain, expanded):
            panel = [
                (x, y)
                for y in range(192, H)
                for x in range(448, W)
                if raster[y * W + x] != background[(y - 192) * W + x]
            ]
            xs, ys = zip(*panel)
            assert (min(xs), min(ys), max(xs)) == (474, 192, 623)
            assert 340 <= max(ys) < 360
            for separator in (192, 222, 252, 282, 312):
                for begin, end in ((2, 15), (15, 30)):
                    assert min(x for x, y in panel if separator + begin <= y < separator + end) == 474
        assert len(decode(subprocess.check_output(args))) == FRAME
        for broken in (
            f"{start + 3600} dial AAP 0 1 1 0\nTelefon\n".encode(),
            b"missing fields\n",
            b"0 dial AAP 1 2 3 0\ntruncated",
            b"0 idle NONE 0 0 0 0\n\nextra",
        ):
            (work / "card-state").write_bytes(broken)
            proc = subprocess.run(args, capture_output=True)
            assert proc.returncode == 0 and len(decode(proc.stdout)) == FRAME and proc.stdout != fixture
        # A newly rendered card reads the current adapter preference on each run.
        if (assets / "card-locales").is_dir():
            setting = work / "ui-language"
            env = dict(os.environ, DEXTEND_CARD_LANGUAGE=str(setting))
            (work / "card-state").write_text(f"{start} idle NONE 0 0 0 0\n\n")
            pictures_by_language = {}
            tops_by_language = {}
            for code in ("pl", "en", "de", "fr", "es", "pt-BR", "it", "cs", "unsupported"):
                setting.write_text(code)
                raster = subprocess.check_output(args + ["--yuv"], env=env)
                pictures_by_language[code] = raster[W * 192 : W * 332]
                encoded = subprocess.check_output(args, env=env)
                heading = assets / "card-headings" / f"{code}.bin"
                assert upper_slices(encoded) == (heading.read_bytes() if heading.is_file() else top)
                frame = decode(encoded)
                assert len(frame) == FRAME and len(encoded) <= 40000
                tops_by_language[code] = frame[:W * 192]
            assert pictures_by_language.pop("unsupported") == pictures_by_language["pl"]
            assert len(set(pictures_by_language.values())) == 8
            assert tops_by_language.pop("unsupported") == tops_by_language["pl"]
            assert len(set(tops_by_language.values())) == 8
        (work / "card-state").unlink()
        for payload in (b"", top[:-1], fixture):
            (work / "card-top.bin").write_bytes(payload)
            proc = subprocess.run(args, capture_output=True)
            assert proc.returncode and not proc.stdout
    actual = decode(b"".join(pictures))
    assert len(actual) == FRAME * len(pictures)
    for i, expected in enumerate(rasters):
        y = actual[i * FRAME : i * FRAME + W * H]
        assert y[: W * 192] == reference[: W * 192], cases[i]
        # Lettering and countdown must survive the codec, including the fine antialiasing.
        # A one-second transition between the two independent renders may change a digit.
        # The independently rendered frame can cross a 500 ms activity-bar tick.
        start, end = 340 * W, 344 * W
        actual_text = y[W * 192 : start] + y[end:]
        expected_text = expected[W * 192 : start] + expected[end : W * H]
        errors = [abs(a - b) for a, b in zip(actual_text, expected_text)]
        assert sum(errors) < len(errors) * 3 and sum(e > 35 for e in errors) < 450, (
            cases[i]
        )
    print(
        f"{len(cases)} decoded cards, {min(map(len, pictures))}–{max(map(len, pictures))} bytes; reference header, upper pixels and lower luma checked."
    )


if __name__ == "__main__":
    verify()
