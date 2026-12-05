#!/usr/bin/env python3
"""Build & jailbreak-sign a standalone modded IPA (`sfp-private-5261.ipa`) from the stock v5.26.1 IPA.

Embeds `@executable_path/Frameworks/SFPPrivate.dylib` directly into `SIMS3_UNIVERSAL`
via `LC_LOAD_DYLIB`, applies verified static `ThumbnailCache` engine constants `(1, 0, 2, 12)`,
strips App Store `SC_Info`/`_CodeSignature`, updates `Info.plist`, and pseudo-signs both binaries
with `ldid` + preserved entitlements for jailbroken iOS 5.1.1, 6.1.6 & iOS 8.4.1 devices (AppSync Unified).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import tempfile
import zipfile

_REPO_ROOT = Path(__file__).resolve().parent.parent
_THEOS_TOOLCHAIN = Path.home() / "theos" / "toolchain" / "linux" / "iphone"
_TOOLCHAIN_BIN = Path(os.environ.get("SFP_TOOLCHAIN_BIN", str(_THEOS_TOOLCHAIN / "bin")))
_TOOLCHAIN_ENV = {
    **os.environ,
    "LD_LIBRARY_PATH": (
        f"{_THEOS_TOOLCHAIN / 'compat_lib'}:{_THEOS_TOOLCHAIN / 'lib'}:"
        + os.environ.get("LD_LIBRARY_PATH", "")
    ).rstrip(":"),
}

MH_MAGIC = 0xFEEDFACE
LC_SEGMENT = 0x1
LC_LOAD_DYLIB = 0xC
LC_CODE_SIGNATURE = 0x1D

DEFAULT_EMBED_NAME = "@executable_path/Frameworks/SFPPrivate.dylib"

_FALLBACK_ENTITLEMENTS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>application-identifier</key>
\t<string>5EZWG7R3SH.com.ea.sims3deluxe.ipad.inc</string>
\t<key>aps-environment</key>
\t<string>production</string>
\t<key>com.apple.developer.team-identifier</key>
\t<string>7TY2SGRF49</string>
\t<key>keychain-access-groups</key>
\t<array>
\t\t<string>5EZWG7R3SH.*</string>
\t</array>
</dict>
</plist>
"""


def _parse_macho32(buf: bytearray) -> dict:
    if len(buf) < 28:
        raise ValueError("Mach-O buffer too small")
    magic, cputype, cpusubtype, filetype, ncmds, sizeofcmds, flags = struct.unpack_from("<7I", buf, 0)
    if magic != MH_MAGIC:
        raise ValueError(f"Expected 32-bit Mach-O MH_MAGIC (0x{MH_MAGIC:x}), got 0x{magic:x}")

    pos = 28
    cmds: list[tuple[int, int, int]] = []
    min_sec_off = len(buf)
    text_vm = None
    text_foff = 0
    linkedit_off = None
    code_sig = None

    for _ in range(ncmds):
        if pos + 8 > len(buf):
            raise ValueError("Truncated Mach-O load command")
        cmd, cmdsize = struct.unpack_from("<2I", buf, pos)
        if cmdsize < 8 or pos + cmdsize > len(buf):
            raise ValueError(f"Invalid load command size {cmdsize} at 0x{pos:x}")
        cmds.append((pos, cmd, cmdsize))
        if cmd == LC_SEGMENT and cmdsize >= 56:
            segname = bytes(buf[pos + 8 : pos + 24]).split(b"\x00", 1)[0]
            vmaddr, vmsize, fileoff, filesize, _mx, _in, nsects, _fl = struct.unpack_from("<8I", buf, pos + 24)
            if segname == b"__TEXT":
                text_vm = vmaddr
                text_foff = fileoff
            elif segname == b"__LINKEDIT":
                linkedit_off = pos
            for s in range(nsects):
                sec_off = pos + 56 + s * 68
                if sec_off + 68 <= pos + cmdsize:
                    sec_fileoff = struct.unpack_from("<I", buf, sec_off + 40)[0]
                    if sec_fileoff > 0:
                        min_sec_off = min(min_sec_off, sec_fileoff)
        elif cmd == LC_CODE_SIGNATURE and cmdsize >= 16:
            dataoff, datasize = struct.unpack_from("<2I", buf, pos + 8)
            code_sig = (pos, cmdsize, dataoff, datasize)
        pos += cmdsize

    return {
        "ncmds": ncmds,
        "sizeofcmds": sizeofcmds,
        "cmds": cmds,
        "min_sec_off": min_sec_off,
        "text_vm": text_vm,
        "text_foff": text_foff,
        "linkedit_off": linkedit_off,
        "code_sig": code_sig,
    }


def inject_load_dylib_and_patch_macho32(
    raw: bytes,
    dylib_path: str = DEFAULT_EMBED_NAME,
    *,
    patch_thumb_constants: bool = True,
) -> tuple[bytes, dict]:
    """Strip existing `LC_CODE_SIGNATURE`, inject `LC_LOAD_DYLIB`, and apply static patches."""
    buf = bytearray(raw)
    info = _parse_macho32(buf)

    # Check if dylib already present
    for off, cmd, cmdsize in info["cmds"]:
        if cmd == LC_LOAD_DYLIB and cmdsize >= 24:
            str_off = struct.unpack_from("<I", buf, off + 8)[0]
            existing = bytes(buf[off + str_off : off + cmdsize]).split(b"\x00", 1)[0].decode("utf-8", "ignore")
            if existing == dylib_path:
                raise ValueError(f"Binary already links {dylib_path}")

    # 1. Strip LC_CODE_SIGNATURE if present so ldid -S can write a clean signature
    sig_stripped = False
    if info["code_sig"] is not None:
        sig_off, sig_cmdsz, sig_dataoff, _sig_datasize = info["code_sig"]
        cmd_end = 28 + info["sizeofcmds"]
        tail_len = cmd_end - (sig_off + sig_cmdsz)
        if tail_len > 0:
            buf[sig_off : sig_off + tail_len] = buf[sig_off + sig_cmdsz : cmd_end]
        buf[cmd_end - sig_cmdsz : cmd_end] = b"\x00" * sig_cmdsz
        info["ncmds"] -= 1
        info["sizeofcmds"] -= sig_cmdsz
        struct.pack_into("<2I", buf, 16, info["ncmds"], info["sizeofcmds"])

        if info["linkedit_off"] is not None:
            le_vm, le_vmsz, le_foff, le_fsz = struct.unpack_from("<4I", buf, info["linkedit_off"] + 24)
            if le_foff < sig_dataoff <= le_foff + le_fsz:
                new_fsz = sig_dataoff - le_foff
                new_vmsz = max(0x1000, (new_fsz + 0xFFF) & ~0xFFF)
                struct.pack_into("<I", buf, info["linkedit_off"] + 28, new_vmsz)
                struct.pack_into("<I", buf, info["linkedit_off"] + 36, new_fsz)
        if sig_dataoff > 28 + info["sizeofcmds"] and sig_dataoff <= len(buf):
            del buf[sig_dataoff:]
        sig_stripped = True

    # 2. Append LC_LOAD_DYLIB command in header zero-padding
    name_bytes = dylib_path.encode("utf-8") + b"\x00"
    padded_name_len = (len(name_bytes) + 3) & ~3
    lc_cmdsize = 24 + padded_name_len
    insert_off = 28 + info["sizeofcmds"]
    if insert_off + lc_cmdsize > info["min_sec_off"]:
        raise ValueError(
            f"Not enough Mach-O header headroom: need {insert_off + lc_cmdsize}, min_sec_off={info['min_sec_off']}"
        )

    lc_bytes = struct.pack(
        "<6I",
        LC_LOAD_DYLIB,
        lc_cmdsize,
        24,          # name offset
        2,           # timestamp
        0x00010700,  # current_version 1.7.0
        0x00000000,  # compat_version 0.0.0 (accepts any dylib build)
    ) + name_bytes.ljust(padded_name_len, b"\x00")
    buf[insert_off : insert_off + lc_cmdsize] = lc_bytes
    info["ncmds"] += 1
    info["sizeofcmds"] += lc_cmdsize
    struct.pack_into("<2I", buf, 16, info["ncmds"], info["sizeofcmds"])

    # 3. Static ThumbnailCache engine budget patch (VM 0x00762150: maxRender 1->2, maxEvict 4->12)
    thumb_patched = False
    if patch_thumb_constants and info["text_vm"] is not None:
        foff = info["text_foff"] + (0x00762150 - info["text_vm"])
        if 0 <= foff and foff + 16 <= len(buf):
            vals = struct.unpack_from("<4I", buf, foff)
            if vals == (1, 0, 1, 4):
                struct.pack_into("<4I", buf, foff, 1, 0, 2, 12)
                thumb_patched = True

    return bytes(buf), {
        "sig_stripped": sig_stripped,
        "thumb_consts_patched": thumb_patched,
        "ncmds": info["ncmds"],
        "sizeofcmds": info["sizeofcmds"],
    }


def _find_tool(name: str) -> str:
    cand = _TOOLCHAIN_BIN / name
    if cand.is_file():
        return str(cand)
    found = shutil.which(name)
    if found:
        return found
    raise FileNotFoundError(f"Required signing tool not found: {name}")


def build_modded_ipa(
    stock_ipa: Path,
    dylib_path: Path,
    output_ipa: Path,
) -> dict:
    """Create a ready-to-install jailbreak-signed modded IPA from `stock_ipa` + `dylib_path`."""
    if not stock_ipa.is_file():
        raise FileNotFoundError(f"Stock IPA not found: {stock_ipa}")
    if not dylib_path.is_file():
        raise FileNotFoundError(f"Dylib not found: {dylib_path}")

    ldid_bin = _find_tool("ldid")
    install_name_bin = _find_tool("install_name_tool")

    with tempfile.TemporaryDirectory(prefix="sfp_ipa_") as tmp_str:
        tmp = Path(tmp_str)
        stock_bin_path = tmp / "SIMS3_UNIVERSAL.orig"
        mod_bin_path = tmp / "SIMS3_UNIVERSAL"
        mod_dylib_path = tmp / "SFPPrivate.dylib"
        ent_path = tmp / "entitlements.xml"

        with zipfile.ZipFile(stock_ipa, "r") as zin:
            stock_bin_raw = zin.read("Payload/SIMS3_UNIVERSAL.app/SIMS3_UNIVERSAL")
            stock_plist_raw = zin.read("Payload/SIMS3_UNIVERSAL.app/Info.plist")

        stock_bin_path.write_bytes(stock_bin_raw)

        # Extract original entitlements via ldid -e (fall back to stock XML if needed)
        ent_res = subprocess.run([ldid_bin, "-e", str(stock_bin_path)], env=_TOOLCHAIN_ENV, capture_output=True)
        ent_xml = ent_res.stdout.decode("utf-8", "ignore").strip()
        if "<plist" not in ent_xml:
            ent_xml = _FALLBACK_ENTITLEMENTS_XML
        ent_path.write_text(ent_xml + "\n", encoding="utf-8")

        # Prepare embedded dylib with @executable_path/Frameworks/SFPPrivate.dylib install ID & ldid signature
        shutil.copy2(dylib_path, mod_dylib_path)
        subprocess.run(
            [install_name_bin, "-id", DEFAULT_EMBED_NAME, str(mod_dylib_path)],
            env=_TOOLCHAIN_ENV,
            check=True,
        )
        subprocess.run([ldid_bin, "-S", str(mod_dylib_path)], env=_TOOLCHAIN_ENV, check=True)

        # Inject LC_LOAD_DYLIB + static engine patches, then re-sign with entitlements
        patched_bin_raw, macho_meta = inject_load_dylib_and_patch_macho32(stock_bin_raw, DEFAULT_EMBED_NAME)
        mod_bin_path.write_bytes(patched_bin_raw)
        subprocess.run([ldid_bin, f"-S{ent_path}", str(mod_bin_path)], env=_TOOLCHAIN_ENV, check=True)

        # Verify Info.plist updates
        pl = plistlib.loads(stock_plist_raw)
        pl["EnableDLC"] = "YES"
        pl["CFBundleDisplayName"] = "Sims Private"
        pl["SFPPrivateEdition"] = True
        mod_plist_raw = plistlib.dumps(pl, fmt=plistlib.FMT_XML)

        output_ipa.parent.mkdir(parents=True, exist_ok=True)
        tmp_ipa = tmp / "out.ipa"
        skipped = 0
        copied = 0
        with zipfile.ZipFile(stock_ipa, "r") as zin, zipfile.ZipFile(
            tmp_ipa, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as zout:
            for item in zin.infolist():
                fn = item.filename
                if "/_CodeSignature/" in fn or "/SC_Info/" in fn or fn.endswith("/CodeResources"):
                    skipped += 1
                    continue
                if fn in (
                    "Payload/SIMS3_UNIVERSAL.app/SIMS3_UNIVERSAL",
                    "Payload/SIMS3_UNIVERSAL.app/Info.plist",
                    "Payload/SIMS3_UNIVERSAL.app/Frameworks/SFPPrivate.dylib",
                ):
                    continue
                zi = zipfile.ZipInfo(fn, date_time=item.date_time)
                zi.external_attr = item.external_attr
                zi.compress_type = zipfile.ZIP_STORED if item.compress_type == zipfile.ZIP_STORED else zipfile.ZIP_DEFLATED
                zout.writestr(zi, zin.read(fn))
                copied += 1

            zout.writestr("Payload/SIMS3_UNIVERSAL.app/Info.plist", mod_plist_raw)

            zi_bin = zipfile.ZipInfo("Payload/SIMS3_UNIVERSAL.app/SIMS3_UNIVERSAL")
            zi_bin.external_attr = 0o100755 << 16
            zout.writestr(zi_bin, mod_bin_path.read_bytes())

            zi_dy = zipfile.ZipInfo("Payload/SIMS3_UNIVERSAL.app/Frameworks/SFPPrivate.dylib")
            zi_dy.external_attr = 0o100755 << 16
            zout.writestr(zi_dy, mod_dylib_path.read_bytes())

        shutil.move(str(tmp_ipa), str(output_ipa))
        return {
            "output_ipa": str(output_ipa),
            "size_bytes": output_ipa.stat().st_size,
            "copied_entries": copied,
            "stripped_sig_entries": skipped,
            "macho": macho_meta,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build standalone modded & ldid-signed v5.26.1 Private Edition IPA.")
    parser.add_argument("--ipa", type=Path, required=True, help="Path to stock decrypted v5.26.1 IPA")
    parser.add_argument("--dylib", type=Path, default=_REPO_ROOT / "data" / "tweak" / "SFPPrivate.dylib")
    parser.add_argument("--output", type=Path, default=_REPO_ROOT / "data" / "tweak" / "sfp-private-5261.ipa")
    args = parser.parse_args()

    res = build_modded_ipa(args.ipa, args.dylib, args.output)
    print(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
