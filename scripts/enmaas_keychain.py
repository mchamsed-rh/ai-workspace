#!/usr/bin/env python3
"""Manage one EnMaaS entry in macOS Keychain without printing the key."""
import argparse
import getpass
import os
import shlex
import subprocess
import sys

ACCOUNT = "enmaas"
SERVICE = "ENMAAS_API_KEY"
SECURITY = "/usr/bin/security"


def read_key():
    result = subprocess.run(
        [SECURITY, "find-generic-password", "-a", ACCOUNT, "-s", SERVICE, "-w"],
        capture_output=True, text=True,
    )
    if result.returncode != 0 or not result.stdout.rstrip("\r\n"):
        raise RuntimeError("The EnMaaS entry is unavailable. Unlock Keychain or run the set command.")
    return result.stdout.rstrip("\r\n")


def store_key(key):
    if not key or any(char in key for char in "\r\n\x00"):
        raise ValueError("The key must be a non-empty, single-line value.")
    # security -i accepts commands on stdin. The key stays out of argv and temporary files.
    # Never add -A, which grants access to all applications.
    args = ["add-generic-password", "-U", "-a", ACCOUNT, "-s", SERVICE,
            "-l", "EnMaaS API key", "-w", key]
    command = " ".join(shlex.quote(arg) for arg in args) + "\n"
    subprocess.run([SECURITY, "-i"], input=command, capture_output=True, text=True)
    # Interactive security may echo input on failure. Its output is not displayed.
    if read_key() != key:
        raise RuntimeError("Keychain write verification failed.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("set", help="Read a key securely from the terminal and create or update the entry.")
    sub.add_parser("check", help="Check availability without printing the key.")
    run = sub.add_parser("run", help="Run a command with the key in its process environment.")
    run.add_argument("command", nargs=argparse.REMAINDER)
    sub.add_parser("load-env", help="Expose the key to the GUI session using launchctl.")
    args = parser.parse_args(argv)
    if sys.platform != "darwin":
        parser.error("This helper requires macOS.")
    if args.action == "set":
        # Do not accept the key as a command-line argument or save it to .env.
        if not sys.stdin.isatty():
            parser.error("The set command requires an interactive terminal.")
        store_key(getpass.getpass("EnMaaS API key (input is hidden): "))
        print("The ENMAAS_API_KEY / enmaas entry has been saved and verified.")
        return
    if args.action == "run" and (not args.command or args.command == ["--"]):
        parser.error("Provide a command after run, for example: run -- opencode.")
    key = read_key()
    if args.action == "check":
        print("The key is available in macOS Keychain.")
    elif args.action == "load-env":
        # launchctl has no stdin interface for the setenv value. See docs/security.md.
        result = subprocess.run(
            ["/bin/launchctl", "setenv", SERVICE, key], capture_output=True, text=True,
        )
        if result.returncode:
            raise RuntimeError("Failed to update the GUI session environment.")
        print("ENMAAS_API_KEY is available to newly started applications in the GUI session.")
    elif args.action == "run":
        command = args.command[1:] if args.command[0] == "--" else args.command
        environment = os.environ.copy()
        environment[SERVICE] = key
        os.execvpe(command[0], command, environment)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        # Custom error messages contain neither the key nor security output.
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
