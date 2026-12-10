#!/usr/bin/env python3
"""Utility to inspect local 5.26.1 asset lists and build/verify `<md5>.bin` DLC packs.

This tool never ships copyrighted assets; point it at your own local extracted
`asset_list_*.txt` files and/or cached DLC files.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sfp_server.cdn.pack import (
    build_pack_from_files,
    parse_asset_list_bytes,
    parse_asset_list_file,
    verify_pack_file,
)


def cmd_inspect(args: argparse.Namespace) -> None:
    lists_dir = Path(args.lists_dir).resolve()
    files = sorted(lists_dir.glob("asset_list_*.txt"))
    if not files:
        print(f"No asset_list_*.txt files found in {lists_dir}")
        sys.exit(1)

    total_bytes = 0
    print(f"Found {len(files)} asset lists in {lists_dir}:\n")
    for lf in files:
        manifest = parse_asset_list_file(lf)
        total_bytes += manifest.total_pack_bytes
        print(f"  {lf.name}")
        print(f"    Expected CDN URL : http://cdn.skum.eamobile.com/fm-0036/{manifest.pack_filename}")
        print(f"    Entries          : {len(manifest.entries)}")
        print(f"    Pack Size        : {manifest.total_pack_bytes:,} bytes ({manifest.total_pack_bytes / (1024*1024):.2f} MiB)")
        if manifest.entries:
            sample = manifest.entries[0]
            print(
                f"    Sample Entry[0]  : {sample.path} (hash=0x{sample.path_hash:08x}, "
                f"comp={sample.compressed_size}, uncomp={sample.uncompressed_size})"
            )
    print(f"\nTotal DLC pack footprint: {total_bytes / (1024*1024):.2f} MiB")


def cmd_build(args: argparse.Namespace) -> None:
    source_dir = Path(args.source_dir).resolve()
    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    entries: list[tuple[str, bytes]] = []
    for p in sorted(source_dir.rglob("*")):
        if p.is_file():
            rel = "/" + p.relative_to(source_dir).as_posix().lstrip("/")
            entries.append((rel, p.read_bytes()))

    list_bytes, pack_bytes = build_pack_from_files(entries)
    manifest = parse_asset_list_bytes(list_bytes, name=args.list_name)
    list_path = out_dir / args.list_name
    pack_path = out_dir / manifest.pack_filename
    list_path.write_bytes(list_bytes)
    pack_path.write_bytes(pack_bytes)

    errors = verify_pack_file(manifest, pack_path)
    if errors:
        print("Verification failed:", errors)
        sys.exit(1)

    print(f"Built {len(entries)} assets:")
    print(f"  Asset list : {list_path}")
    print(f"  Pack file  : {pack_path} ({len(pack_bytes):,} bytes)")


def cmd_repack(args: argparse.Namespace) -> None:
    """Repack local extracted/cached assets matching v5.26.1 `asset_list_*.txt` entries.

    Produces uncompressed `<new_md5>.bin` packs in `--packs-dir` (e.g. `assets/fm-0036`)
    and matching updated `asset_list_*.txt` files in `--out-lists-dir` (which can replace
    `SIMS3_UNIVERSAL.app/dist/assets/asset_list_*.txt` on a jailbroken device).
    """
    lists_dir = Path(args.lists_dir).resolve()
    source_dir = Path(args.source_dir).resolve()
    packs_dir = Path(args.packs_dir).resolve()
    out_lists_dir = Path(args.out_lists_dir).resolve()
    packs_dir.mkdir(parents=True, exist_ok=True)
    out_lists_dir.mkdir(parents=True, exist_ok=True)

    list_files = sorted(lists_dir.glob("asset_list_*.txt"))
    if not list_files:
        print(f"No asset_list_*.txt files found in {lists_dir}")
        sys.exit(1)

    # Index available source files by normalized relative path and basename-under-published
    source_index: dict[str, Path] = {}
    for p in source_dir.rglob("*"):
        if not p.is_file():
            continue
        rel_posix = "/" + p.relative_to(source_dir).as_posix().lstrip("/")
        source_index[rel_posix.lower()] = p
        # Also index from /published or /published.texture_pvrtc if nested inside a backup folder
        lower = rel_posix.lower()
        for anchor in ("/published.texture_pvrtc/", "/published/"):
            idx = lower.find(anchor)
            if idx != -1:
                source_index[lower[idx:]] = p

    for lf in list_files:
        orig_manifest = parse_asset_list_file(lf)
        matched: list[tuple[str, bytes]] = []
        missing = 0
        for entry in orig_manifest.entries:
            norm = "/" + entry.path.lstrip("/")
            cand = source_index.get(norm.lower())
            if cand is not None:
                matched.append((entry.path, cand.read_bytes()))
            else:
                missing += 1

        list_bytes, pack_bytes = build_pack_from_files(matched)
        new_manifest = parse_asset_list_bytes(list_bytes, name=lf.name)
        out_list_path = out_lists_dir / lf.name
        out_list_path.write_bytes(list_bytes)
        if matched:
            pack_path = packs_dir / new_manifest.pack_filename
            pack_path.write_bytes(pack_bytes)
            errs = verify_pack_file(new_manifest, pack_path)
            if errs:
                print(f"ERROR verifying {pack_path.name}: {errs[:3]}")
                sys.exit(1)
            print(
                f"{lf.name:50s}: matched {len(matched):4d}/{len(orig_manifest.entries):4d} "
                f"(missing {missing:4d}) -> {new_manifest.pack_filename} "
                f"({len(pack_bytes) / (1024*1024):.2f} MiB)"
            )
        else:
            print(
                f"{lf.name:50s}: matched    0/{len(orig_manifest.entries):4d} "
                f"(wrote empty list -> {out_list_path.name})"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect/build Firemonkeys 5.26.1 DLC packs")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_in = sub.add_parser("inspect", help="Show expected <md5>.bin CDN URLs for asset_list_*.txt files")
    p_in.add_argument("lists_dir", help="Path to directory containing asset_list_*.txt files")

    p_b = sub.add_parser("build", help="Build a valid uncompressed <md5>.bin pack + matching asset list from a folder")
    p_b.add_argument("source_dir", help="Directory containing raw asset files")
    p_b.add_argument("output_dir", help="Destination directory (e.g. assets/fm-0036)")
    p_b.add_argument("--list-name", default="asset_list_custom.txt")

    p_r = sub.add_parser(
        "repack",
        help="Match raw/extracted game files against v5.26.1 asset lists and emit valid .bin packs + updated lists",
    )
    p_r.add_argument("--lists-dir", required=True, help="Directory with original v5.26.1 asset_list_*.txt files")
    p_r.add_argument("--source-dir", required=True, help="Directory containing unpacked/cached game files")
    p_r.add_argument("--packs-dir", required=True, help="Output directory for <md5>.bin packs (e.g. assets/fm-0036)")
    p_r.add_argument("--out-lists-dir", required=True, help="Output directory for updated asset_list_*.txt files")

    args = parser.parse_args()
    if args.cmd == "inspect":
        cmd_inspect(args)
    elif args.cmd == "build":
        cmd_build(args)
    elif args.cmd == "repack":
        cmd_repack(args)


if __name__ == "__main__":
    main()
