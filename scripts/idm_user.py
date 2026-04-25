#!/usr/bin/env python3
"""
RedHat IdM (FreeIPA) — create user and assign groups via JSON-RPC API.
Run modes:
  python idm_user.py                → create user
  python idm_user.py --assign-groups → add existing user to IDM_GROUPS

Username is derived from the local part of USER_EMAIL (before '@').

Password policy:
  - Randomly generated
  - User must change password at first login (krbPasswordExpiration set to now)

Network requirement: runner SG → IdM EC2 SG port 443 (HTTPS).
"""

import argparse
import os
import sys

from python_freeipa import ClientMeta
from python_freeipa.exceptions import DuplicateEntry, FreeIPAError

from _common import dump_result, env, generate_password, require_env


IDM_HOST = env("IDM_SERVER_HOST")
IDM_ADMIN_USER = env("IDM_ADMIN_USER")
IDM_ADMIN_PASSWORD = env("IDM_ADMIN_PASSWORD")

EMAIL = env("USER_EMAIL")
USERNAME = EMAIL.split("@")[0] if EMAIL else ""
FIRST_NAME = env("USER_FIRST_NAME")
LAST_NAME = env("USER_LAST_NAME")
IDM_GROUPS = [g.strip() for g in env("IDM_GROUPS").split(",") if g.strip()]

ARTIFACT = "artifacts/idm_result.json"


def connect() -> ClientMeta:
    client = ClientMeta(IDM_HOST, verify_ssl=True)
    client.login(IDM_ADMIN_USER, IDM_ADMIN_PASSWORD)
    return client


def create_user(client: ClientMeta) -> str:
    password = generate_password()
    try:
        client.user_add(
            a_uid=USERNAME,
            o_givenname=FIRST_NAME,
            o_sn=LAST_NAME,
            o_cn=f"{FIRST_NAME} {LAST_NAME}",
            o_mail=EMAIL,
            o_userpassword=password,
            # krbpasswordexpiration not set here — FreeIPA marks
            # the password as expired when set by an admin, forcing
            # the user to change it on first login automatically.
        )
        print(f"  Created IdM user: {USERNAME}")
    except DuplicateEntry:
        print(f"  IdM user '{USERNAME}' already exists — skipping creation.")

    return password


def assign_groups(client: ClientMeta) -> list[str]:
    if not IDM_GROUPS:
        print("  No IdM groups specified — skipping.")
        return []

    assigned = []
    for group in IDM_GROUPS:
        try:
            client.group_add_member(a_cn=group, o_user=[USERNAME])
            print(f"  Added to IdM group: {group}")
            assigned.append(group)
        except FreeIPAError as e:
            print(f"  WARNING: Could not add to group '{group}': {e}", file=sys.stderr)

    return assigned


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--assign-groups", action="store_true")
    args = parser.parse_args()

    require_env("IDM_SERVER_HOST", "IDM_ADMIN_USER", "IDM_ADMIN_PASSWORD")
    os.makedirs("artifacts", exist_ok=True)

    print("=" * 60)

    try:
        client = connect()
    except Exception as e:
        print(f"ERROR: Could not connect to IdM at {IDM_HOST} — {e}", file=sys.stderr)
        sys.exit(1)

    if args.assign_groups:
        print("REDHAT IDM — ASSIGN GROUPS")
        print("=" * 60)
        assigned = assign_groups(client)
        dump_result(ARTIFACT, {"username": USERNAME, "groups_assigned": assigned})
    else:
        print("REDHAT IDM — CREATE USER")
        print("=" * 60)
        password = create_user(client)
        assigned = assign_groups(client)
        dump_result(ARTIFACT, {
            "username": USERNAME,
            "password": password,
            "must_change_password": True,
            "groups_assigned": assigned,
        })

    print("Done.")


if __name__ == "__main__":
    main()
