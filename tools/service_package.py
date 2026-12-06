#!/usr/bin/env python3
# Dextend | Developed by Overev
# Copyright (c) 2026 Overev | https://overev.com/

"""Bounded, independently checksummed diagnostic payload. No device access."""

import argparse
import hashlib
import io
import json
import lzma
from pathlib import Path
import re
import tarfile

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 4 * 1024 * 1024
BINS = (
    "ath.ko",
    "ath9k_hw.ko",
    "ath9k_common.ko",
    "ath9k_htc.ko",
    "htc_9271.fw",
    "wpa_supplicant",
    "dropbearmulti",
)
CARD_FILES = {"card-paint", "card.yuv", "card.font"}
LOCALES = ("pl", "en", "de", "fr", "es", "pt-BR", "it", "cs")
CARD_LOCALES = {f"card-locales/{code}.tsv" for code in LOCALES}
CARD_HEADINGS = {f"card-headings/{code}.bin" for code in LOCALES if code != "pl"}
WEB_LOCALES = {f"web/locales/{code}.json" for code in LOCALES}
REQUIRED = set(BINS) | {
    "debug-api",
    "authorized_keys",
    "service.sh",
    "dhcp.sh",
    "keys.sh",
    "borrow-key.sh",
    "service-key",
    "restore-cgi.sh",
    "start-updater.sh",
    "updater-http",
    "updater-api.sh",
    "updater-worker.sh",
    "updater-events.sh",
    "usb-log-recorder.sh",
    "diagnostics.sh",
    "waiting-version",
    "web/index.html",
    "web/update/index.html",
    "restore/transaction.sh",
    "restore/profile.sh",
    "restore/OEM.sha256",
    "restore/LEGACY.sha256",
    "restore/format",
    "restore/update-protocol",
    "restore/service-key-restore.sh",
    "SHA256SUMS",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def render_panel_version(html, version, cache_key):
    """Stamp both panel copies from the release parameter, without an API dependency."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", version):
        raise ValueError("Invalid panel version")
    placeholder = "data-plugin-version>—".encode()
    if html.count(placeholder) != 2:
        raise ValueError("Expected both panel version fields")
    # Keep the readable template on disk and omit indentation before tags in the IMG.
    html = re.sub(rb"(?m)^ +(?=<)", b"", html)
    return html.replace(placeholder, b"data-plugin-version>" + version.encode()).replace(
        b"?v=build", b"?v=" + version.encode() + b"-" + cache_key.encode()
    )


def stamp_web_assets(files, version):
    # Locale requests inherit the query string of i18n.js.
    digest = hashlib.sha256()
    for name in sorted(files):
        if name.startswith("web/"):
            digest.update(name.encode() + b"\0" + hashlib.sha256(files[name]).digest())
    key = digest.hexdigest()[:16]
    files["web/index.html"] = render_panel_version(files["web/index.html"], version, key)
    bridge = "web/update/index.html"
    files[bridge] = files[bridge].replace(b"?v=build-language", b"?v=" + key.encode())


def validate_catalogs(files):
    card_reference = None
    web_reference = None
    formats = re.compile(r"%0?\d*[uds]")
    args = re.compile(r"{\w+}")
    for code in LOCALES:
        card = files[f"card-locales/{code}.tsv"].decode("utf-8")
        entries = [line.split("\t") for line in card.splitlines()]
        if not card.endswith("\n") or len(entries) > 96 or any(
            len(row) != 2 or not all(row) or len("\t".join(row).encode()) > 510
            for row in entries
        ):
            raise ValueError(f"Malformed card catalog: {code}")
        keys = [row[0] for row in entries]
        if card_reference is None:
            card_reference = keys
        if not keys or len(set(keys)) != len(keys) or keys != card_reference:
            raise ValueError(f"Card catalog key mismatch: {code}")
        for key, text in entries:
            # printf placeholders must keep their type, count and order.
            if formats.findall(key) != formats.findall(text) or "%" in formats.sub("", text):
                raise ValueError(f"Invalid card format: {code}: {key}")
        web = json.loads(files[f"web/locales/{code}.json"])
        if web_reference is None:
            web_reference = set(web)
        if set(web) != web_reference:
            raise ValueError(f"Web catalog key mismatch: {code}")
        for key, text in web.items():
            if not isinstance(text, str) or not text or sorted(args.findall(key)) != sorted(args.findall(text)):
                raise ValueError(f"Invalid web translation: {code}: {key}")


def verify_service(payload, version=None):
    dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE, memlimit=8 * 1024 * 1024)
    raw = dec.decompress(payload, max_length=LIMIT + 1)
    if len(raw) > LIMIT or not dec.eof or dec.unused_data:
        raise ValueError("Service archive bounds/trailing data")
    files = {}
    with tarfile.open(fileobj=io.BytesIO(raw)) as t:
        for entry in t:
            if (
                not entry.isfile()
                or entry.name in files
                or entry.name.startswith("/")
                or ".." in Path(entry.name).parts
                or not re.fullmatch(r"[A-Za-z0-9_.\-/]+", entry.name)
            ):
                raise ValueError("Unsafe service member")
            files[entry.name] = t.extractfile(entry).read()
    if not REQUIRED <= files.keys() or any(
        n not in REQUIRED | CARD_FILES | CARD_LOCALES | CARD_HEADINGS | {"phone-policy", "recovery.sh"}
        and not n.startswith(("licenses/", "web/", "restore/"))
        for n in files
    ):
        raise ValueError("Service inventory mismatch")
    if files.keys() & (CARD_LOCALES | WEB_LOCALES | CARD_HEADINGS):
        if not (CARD_LOCALES | WEB_LOCALES | CARD_HEADINGS) <= files.keys():
            raise ValueError("Incomplete language catalogs")
        validate_catalogs(files)
        reference = (ROOT / "src/assets/waiting.h264").read_bytes()
        start = re.compile(rb"\x00\x00(?:\x00)?\x01")
        cuts = list(start.finditer(reference))
        prefix = reference[:cuts[4].start()]
        for name in CARD_HEADINGS:
            top = files[name]
            nals = list(start.finditer(top))
            if not top.startswith(prefix) or len(nals) != 6 or len(top) > cuts[6].start() or any(
                top[nals[i].end()] != 0x65 for i in (4, 5)
            ):
                raise ValueError(f"Invalid card heading: {name}")
    checks = "".join(
        f"{sha(v)}  {n}\n" for n, v in sorted(files.items()) if n != "SHA256SUMS"
    ).encode()
    if files["SHA256SUMS"] != checks:
        raise ValueError("Service checksums incomplete or damaged")
    if not re.fullmatch(
        rb"ssh-ed25519 [A-Za-z0-9+/]{68} dextend-service\n", files["authorized_keys"]
    ):
        raise ValueError("Expected only one public Ed25519 client key")
    for n in (
        "debug-api",
        "wpa_supplicant",
        "dropbearmulti",
        "service-key",
        "updater-http",
        "ath.ko",
        "ath9k_hw.ko",
        "ath9k_common.ko",
        "ath9k_htc.ko",
    ):
        data = files[n]
        if data[:6] != b"\x7fELF\x01\x01" or data[18:20] != b"\x28\x00":
            raise ValueError("Service executable must be ARM little-endian")
    if CARD_FILES & files.keys():
        if (
            not CARD_FILES <= files.keys()
            or len(files["card.yuv"]) != 640 * 168 * 3 // 2
            or len(files["card.font"]) % (3 * 513)
            or not 115 <= len(files["card.font"]) // (3 * 513) <= 255
        ):
            raise ValueError("Incomplete card renderer")
        data = files["card-paint"]
        if data[:6] != b"\x7fELF\x01\x01" or data[18:20] != b"\x28\x00":
            raise ValueError("Card executable must be ARM little-endian")
    if "phone-policy" in files:
        data = files["phone-policy"]
        if data[:6] != b"\x7fELF\x01\x01" or data[18:20] != b"\x28\x00":
            raise ValueError("Phone policy must be ARM little-endian")
    if version is not None:
        if "recovery.sh" not in files:
            raise ValueError("New service package must include the recovery guard")
        if "phone-policy" not in files:
            raise ValueError("Service must publish phone policy independently of native startup")
        from build_usb import restore_inputs

        if (
            re.findall(rb"data-plugin-version>([^<]+)<", files["web/index.html"])
            != [version.encode()] * 2
        ):
            raise ValueError("Panel version differs from the IMG")
        if files["waiting-version"] != (version + "\n").encode():
            raise ValueError("Service version differs from the IMG")
        if {n: v for n, v in files.items() if n.startswith("restore/")} != {
            "restore/" + n: v for n, v in restore_inputs(version).items()
        }:
            raise ValueError("Service restore procedure differs from this release")
    return len(raw)


def package(dependencies, api, output, userspace):
    files = {n: (dependencies / "bin" / n).read_bytes() for n in BINS}
    files.update(
        {
            "licenses/" + p.name: p.read_bytes()
            for p in (dependencies / "licenses").iterdir()
            if p.is_file()
        }
    )
    files.update(
        {
            p.name: p.read_bytes()
            for p in (ROOT / "src/diagnostics/runtime").iterdir()
            if p.is_file()
        }
    )
    files["licenses/Barlow-OFL.txt"] = (ROOT / "licenses/Barlow-OFL.txt").read_bytes()
    files["card-paint"] = (userspace / "card-paint").read_bytes()
    for asset in ("card.yuv", "card.font"):
        files[asset] = (ROOT / "src/assets" / asset).read_bytes()
    for code in LOCALES:
        files[f"card-locales/{code}.tsv"] = (
            ROOT / "src/assets/locales" / f"{code}.tsv"
        ).read_bytes()
    for name in CARD_HEADINGS:
        files[name] = (ROOT / "src/assets/headings" / Path(name).name).read_bytes()
    renderer = (ROOT / "src/native/card-paint.c").read_text()
    extra = re.search(r'static const char \*extra = "([^"]+)";', renderer)[1]
    glyphs = set(extra) | set(map(chr, range(32, 127)))
    if len(files["card.font"]) != 3 * len(glyphs) * 513:
        raise ValueError("Regenerate card.font for the renderer glyph set")
    for name in sorted(CARD_LOCALES):
        for row in files[name].decode("utf-8").splitlines():
            _, text = row.split("\t")
            if set(text) - glyphs:
                raise ValueError(f"Missing card glyphs: {name}: {sorted(set(text) - glyphs)}")
    files["debug-api"] = api.read_bytes()
    files["service-key"] = (userspace / "service-key").read_bytes()
    files["phone-policy"] = (userspace / "phone-policy").read_bytes()
    files["restore-cgi.sh"] = (ROOT / "src/runtime/restore-cgi.sh").read_bytes()
    files["updater-http"] = (userspace / "updater-http").read_bytes()
    for n in (
        "start-updater.sh",
        "updater-api.sh",
        "updater-worker.sh",
        "updater-events.sh",
        "usb-log-recorder.sh",
        "diagnostics.sh",
    ):
        files[n] = (ROOT / "src/runtime" / n).read_bytes()
    files.update(
        {
            "web/" + p.relative_to(ROOT / "src/web").as_posix(): p.read_bytes()
            for p in (ROOT / "src/web").rglob("*")
            if p.is_file()
        }
    )
    from build_usb import restore_inputs

    version = (ROOT / "VERSION").read_text().strip()
    files["waiting-version"] = (version + "\n").encode()
    stamp_web_assets(files, version)
    files.update({"restore/" + n: data for n, data in restore_inputs(version).items()})
    for n in (
        "musl-COPYRIGHT.txt",
        "GCC-copyright.txt",
        "GPL-3.txt",
        "build-provenance.txt",
        "musl-ARM-memcpy-BSD-2-Clause.txt",
    ):
        files["licenses/" + n] = (userspace / "third-party" / n).read_bytes()
    files["licenses/monocypher-LICENSE.txt"] = (
        ROOT / "src/native/third-party/monocypher/LICENSE"
    ).read_bytes()
    files["licenses/Dextend-LICENSE"] = (ROOT / "LICENSE").read_bytes()
    files["licenses/Dextend-NOTICE"] = (ROOT / "NOTICE").read_bytes()
    files["SHA256SUMS"] = "".join(f"{sha(v)}  {n}\n" for n, v in sorted(files.items())).encode()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.USTAR_FORMAT) as t:
        # Keep shared ARM code within the decoder's one-MiB dictionary.
        for n in sorted(files, key=lambda name: (not files[name].startswith(b"\x7fELF"), name)):
            v = files[n]
            e = tarfile.TarInfo(n)
            e.size = len(v)
            e.mode = (
                0o700
                if n.endswith(".sh")
                or n
                in (
                    "card-paint",
                    "debug-api",
                    "wpa_supplicant",
                    "dropbearmulti",
                    "service-key",
                    "updater-http",
                    "phone-policy",
                )
                else 0o600
            )
            t.addfile(e, io.BytesIO(v))
    payload = lzma.compress(
        buf.getvalue(),
        format=lzma.FORMAT_ALONE,
        filters=[{"id": lzma.FILTER_LZMA1, "dict_size": 1024 * 1024}],
    )
    verify_service(payload, version)
    with output.open("xb") as f:
        f.write(payload)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dependencies", type=Path)
    p.add_argument("api", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("userspace", type=Path)
    a = p.parse_args()
    package(a.dependencies, a.api, a.output, a.userspace)
