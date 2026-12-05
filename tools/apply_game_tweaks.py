#!/usr/bin/env python3
"""Apply server-side gameplay tweaks, VIP scaling, 100% refunds & Specials Store unlock to manifest_400."""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from sfp_server.cdn.game_tweaks import (
    BASE_TWEAK_FILES,
    GAME_TWEAK_PRESETS,
    apply_game_tweaks_to_datapush,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply game tweaks & Specials Store unlock to manifest_400.")
    parser.add_argument("--ipa", type=Path, default=None, help="Path to stock v5.26.1 IPA")
    parser.add_argument("--base-dir", type=Path, default=_REPO_ROOT / "data" / "base_sbins", help="Directory with stock base SBINs")
    parser.add_argument("--output-dir", type=Path, default=_REPO_ROOT / "assets" / "fm-0036")
    parser.add_argument("--preset", choices=sorted(GAME_TWEAK_PRESETS.keys()), default="fast_fun")
    parser.add_argument("--export-base-sbins", action="store_true", help="Copy stock base SBINs into --base-dir for Admin UI live switching")
    args = parser.parse_args()

    base_sbins: dict[str, bytes] = {}
    if args.ipa is not None and args.ipa.is_file():
        with zipfile.ZipFile(args.ipa) as zf:
            for fn in BASE_TWEAK_FILES:
                base_sbins[fn] = zf.read(f"Payload/SIMS3_UNIVERSAL.app/published/data/{fn}")
        if args.export_base_sbins:
            args.base_dir.mkdir(parents=True, exist_ok=True)
            for fn, blob in base_sbins.items():
                (args.base_dir / fn).write_bytes(blob)
            print(f"Exported {len(base_sbins)} stock baseline SBINs to {args.base_dir}")
    else:
        for fn in BASE_TWEAK_FILES:
            p = args.base_dir / fn
            if not p.is_file():
                raise FileNotFoundError(f"Missing baseline SBIN {p}; pass --ipa with --export-base-sbins first")
            base_sbins[fn] = p.read_bytes()

    report = apply_game_tweaks_to_datapush(
        args.output_dir, base_sbins, GAME_TWEAK_PRESETS[args.preset]
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
