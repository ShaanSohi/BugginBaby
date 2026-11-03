"""CLI: python -m bugginbaby govern <target>   (exit 0 = LAB, 2 = REFUSE)"""
import argparse
import sys

from bugginbaby.governor import Mode, govern


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bugginbaby")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("govern", help="ask the governor how a target would be treated").add_argument("target")
    args = parser.parse_args(argv)

    d = govern(args.target)
    print(f"{d.mode.value.upper():<7} {str(d.ip or '-'):<15} {d.reason}")
    return 0 if d.mode is Mode.LAB else 2


if __name__ == "__main__":
    sys.exit(main())
