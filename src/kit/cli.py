"""CLI entry point for the local AI kit."""
import argparse
from typing import List, Tuple

from kit.server import HOST, PORT
from kit.doctor import run_offline_checks, readiness_checks
from kit.prefetch import run_prefetch


def _print_checks(checks: List[Tuple[str, bool]]) -> None:
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'} {name}")


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Local AI Kit CLI')
    sub = parser.add_subparsers(dest='cmd', required=False)

    serve = sub.add_parser('serve', help='Run the server')
    serve.add_argument('--host', default=HOST, help='Server host')
    serve.add_argument('--port', type=int, default=PORT, help='Server port')

    doctor = sub.add_parser('doctor', help='Run offline checks')
    doctor.add_argument('--offline', action='store_true', help='Run offline checks')

    prefetch_parser = sub.add_parser('prefetch', help='Download models and OCR data for offline use')

    ns = parser.parse_args(argv)
    if ns.cmd == 'serve':
        import uvicorn
        uvicorn.run('kit.server:app', host=ns.host, port=ns.port)
        return 0
    elif ns.cmd == 'doctor':
        from kit.build_config import load_build_config

        if ns.offline:
            checks = run_offline_checks()
            _print_checks(checks)
            ready = readiness_checks(load_build_config())
            _print_checks(ready)
            return 0 if all(r for _, r in checks) and all(r for _, r in ready) else 1
        else:
            checks = readiness_checks(load_build_config())
            _print_checks(checks)
            return 0 if all(r for _, r in checks) else 1
    elif ns.cmd == 'prefetch':
        from kit.build_config import load_build_config

        results = run_prefetch(load_build_config())
        for name, ok, detail in results:
            print(f"{'PASS' if ok else 'FAIL'} {name} {detail}")
        return 0 if all(ok for _, ok, _ in results) else 1
    else:
        parser.print_help()
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
