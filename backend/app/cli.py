"""Server-side commands. Run from the backend folder:

    python -m app.cli pair             make a one-time pairing code for a new device
    python -m app.cli devices          list paired devices
    python -m app.cli revoke <id>      sign a device out (for example a lost phone)

A command is used instead of printing a code at startup, because a Windows service has no console.
"""

import argparse
import sys

from app import auth, config
from app.database.migrations import assert_schema_current
from app.store import NotFound


def cmd_pair(args) -> int:
    made = auth.create_pairing_code(args.minutes)
    print()
    print(f"  Pairing code:  {made['code']}")
    print(f"  Valid until:   {made['expires_at']} (UTC), one use only")
    print()
    print("  Open Archon on the new device and enter this code.")
    return 0


def cmd_devices(_args) -> int:
    devices = auth.list_devices()
    if not devices:
        print("No paired devices.")
        return 0
    for d in devices:
        print(f"{d['id']}  {d['name']:<24} last seen {d['last_seen_at'] or 'never':<26} expires {d['expires_at']}")
    return 0


def cmd_revoke(args) -> int:
    try:
        d = auth.revoke_device(args.device_id)
    except NotFound:
        print(f"No device with id {args.device_id}. Run 'python -m app.cli devices' to see the ids.")
        return 1
    print(f"Revoked '{d['name']}'. Its next request will be rejected.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description="Archon server commands")
    sub = parser.add_subparsers(dest="command", required=True)
    pair = sub.add_parser("pair", help="make a one-time pairing code")
    pair.add_argument("--minutes", type=int, default=config.PAIRING_CODE_MINUTES, help="how long the code stays valid")
    pair.set_defaults(func=cmd_pair)
    sub.add_parser("devices", help="list paired devices").set_defaults(func=cmd_devices)
    revoke = sub.add_parser("revoke", help="sign a device out")
    revoke.add_argument("device_id")
    revoke.set_defaults(func=cmd_revoke)

    args = parser.parse_args(argv)
    try:
        assert_schema_current()
    except RuntimeError as exc:
        print(exc)
        return 1
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
