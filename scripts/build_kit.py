"""Build a kit profile into src/kit/build.json and optionally rebuild the UI."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Build kit from a profile")
    parser.add_argument(
        "profile",
        help="Profile name (looked up in profiles/<name>.json) or path to a .json file",
    )
    parser.add_argument(
        "--skip-ui",
        action="store_true",
        help="Skip the npm UI build step",
    )
    args = parser.parse_args(argv)

    # Resolve profile path
    if args.profile.endswith(".json"):
        profile_path = Path(args.profile)
        if not profile_path.is_absolute():
            profile_path = ROOT / profile_path
    else:
        profile_path = ROOT / "profiles" / (args.profile + ".json")

    # Load and validate
    try:
        from kit.build_config import load_build_config

        cfg = load_build_config(profile_path)
    except FileNotFoundError as exc:
        print(f"Error: profile not found: {profile_path}", file=sys.stderr)
        print(str(exc), file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Error: invalid profile: {exc}", file=sys.stderr)
        return 2

    # Write build.json
    build_path = ROOT / "src" / "kit" / "build.json"
    build_path.write_text(
        json.dumps(cfg.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Rebuild UI
    if not args.skip_ui:
        subprocess.run(["npm", "run", "build"], cwd=ROOT / "ui", check=True)

    # Print summary
    print('Modules: ' + ', '.join(cfg.enabled_modules()))
    print('Languages: ' + ', '.join(cfg.languages))
    print('Dependencies: uv sync' + ''.join(f' --extra {e}' for e in cfg.extras()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
