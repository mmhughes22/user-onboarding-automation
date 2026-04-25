#!/usr/bin/env python3
"""Shared utilities for all onboarding scripts."""

import json
import os
import random
import secrets
import string
import sys


def env(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def flag(key: str) -> bool:
    return env(key).lower() == "true"


def require_env(*keys: str) -> None:
    missing = [k for k in keys if not env(k)]
    if missing:
        print(f"ERROR: Required environment variable(s) not set: {', '.join(missing)}", file=sys.stderr)
        sys.exit(1)


def generate_password(length: int = 20) -> str:
    """
    Generate a random password satisfying:
      - Uppercase, lowercase, digits, special characters
      - At least 2 of each character class
      - Total length = `length`
    """
    special = "!@#$%^&*()-_=+[]{}|;:,.<>?"
    alphabet = string.ascii_uppercase + string.ascii_lowercase + string.digits + special

    while True:
        pwd = [
            secrets.choice(string.ascii_uppercase),
            secrets.choice(string.ascii_uppercase),
            secrets.choice(string.ascii_lowercase),
            secrets.choice(string.ascii_lowercase),
            secrets.choice(string.digits),
            secrets.choice(string.digits),
            secrets.choice(special),
            secrets.choice(special),
        ]
        pwd += [secrets.choice(alphabet) for _ in range(length - len(pwd))]
        random.shuffle(pwd)
        return "".join(pwd)


def dump_result(path: str, data: dict) -> None:
    """Write a JSON artifact for the notify stage to consume."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def load_result(path: str) -> dict:
    """Load a JSON artifact; return empty dict if file does not exist."""
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)
