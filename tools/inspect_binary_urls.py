#!/usr/bin/env python3
"""Inspect (and optionally copy-patch) hardcoded server URLs in a user-owned v5.26.1 binary.

Useful for **single-host patched-IPA mode** where you want the game to connect
directly to a single custom server URL without configuring an iOS Wi-Fi proxy.
Never modifies the input binary in place; always writes to a separate `--output` path.
"""

from __future__ import annotations

import argparse
from pathlib import Path

KNOWN_ENDPOINT_STRINGS: tuple[tuple[str, bytes], ...] = (
    ("cloudcell_live", b"0036-connect.cloudcell.com"),
    ("cloudcell_stage", b"0036-connect-stage.cloudcell.com"),
    ("synergy_director_live", b"https://syn-dir.sn.eamobile.com"),
    ("skum_dlc_live", b"http://cdn.skum.eamobile.com/fm-0036"),
    ("skum_gameasset_live", b"http://cdn.skum.eamobile.com/skumasset/gameasset/"),
    ("connectivity_gif", b"http://www.firemonkeys.com.au/_.gif"),
    ("ea_ping", b"https://ping1.tnt-ea.com"),
)


def inspect_binary(binary_path: Path) -> None:
    data = binary_path.read_bytes()
    print(f"Inspecting {binary_path} ({len(data):,} bytes):\n")
    for label, needle in KNOWN_ENDPOINT_STRINGS:
        offsets: list[int] = []
        pos = 0
        while True:
            idx = data.find(needle + b"\x00", pos)
            if idx == -1:
                break
            offsets.append(idx)
            pos = idx + 1
        off_str = ", ".join(f"0x{o:x}" for o in offsets) if offsets else "not found"
        print(f"  {label:24s} max_len={len(needle):2d}  value={needle.decode()!r}")
        print(f"    file offsets: {off_str}")


def patch_binary(binary_path: Path, output_path: Path, host: str, scheme: str) -> None:
    if binary_path.resolve() == output_path.resolve():
        raise SystemExit("Refusing to overwrite input binary in place; pass a distinct --output path.")

    data = bytearray(binary_path.read_bytes())
    base = f"{scheme}://{host}"
    replacements: list[tuple[bytes, bytes]] = [
        (b"0036-connect.cloudcell.com", host.encode("ascii")),
        (b"https://syn-dir.sn.eamobile.com", base.encode("ascii")),
        (b"http://cdn.skum.eamobile.com/fm-0036", f"{base}/fm-0036".encode("ascii")),
        (
            b"http://cdn.skum.eamobile.com/skumasset/gameasset/",
            f"{base}/skumasset/gameasset/".encode("ascii"),
        ),
        (b"http://www.firemonkeys.com.au/_.gif", f"{base}/_.gif".encode("ascii")),
    ]

    for old, new in replacements:
        if len(new) > len(old):
            raise SystemExit(
                f"Replacement {new.decode()!r} ({len(new)} bytes) is longer than "
                f"{old.decode()!r} ({len(old)} bytes). Use a shorter hostname/IP."
            )

    patched_count = 0
    for old, new in replacements:
        padded = new + b"\x00" * (len(old) - len(new))
        pos = 0
        while True:
            idx = data.find(old + b"\x00", pos)
            if idx == -1:
                break
            data[idx : idx + len(old)] = padded
            patched_count += 1
            pos = idx + len(old)

    output_path.write_bytes(bytes(data))
    print(f"Wrote {output_path} ({patched_count} string slots patched for {base}).")
    print("Remember: re-sign the modified IPA before installing on iOS.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect/patch server URLs for single-host mode")
    parser.add_argument("binary", help="Path to decrypted SIMS3_UNIVERSAL Mach-O binary")
    parser.add_argument("--patch-host", default=None, help="Target host[:port] (e.g. 192.168.1.50:8080)")
    parser.add_argument("--scheme", choices=("http", "https"), default="http")
    parser.add_argument("--output", default=None, help="Output path when using --patch-host")
    args = parser.parse_args()

    bin_path = Path(args.binary).resolve()
    if args.patch_host:
        if not args.output:
            raise SystemExit("--output is required when using --patch-host")
        patch_binary(bin_path, Path(args.output).resolve(), args.patch_host, args.scheme)
    else:
        inspect_binary(bin_path)


if __name__ == "__main__":
    main()
