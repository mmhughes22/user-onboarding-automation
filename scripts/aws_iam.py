#!/usr/bin/env python3
"""
AWS IAM — create user with console login profile, add to groups.
Run modes:
  python aws_iam.py                  → create user + login profile
  python aws_iam.py --assign-groups  → add existing user to IAM_GROUPS
"""

import argparse
import json
import os
import sys

import boto3
from botocore.exceptions import ClientError

from _common import dump_result, env, flag, generate_password, require_env


USERNAME = env("USER_EMAIL")
FIRST_NAME = env("USER_FIRST_NAME")
LAST_NAME = env("USER_LAST_NAME")
IAM_GROUPS = [g.strip() for g in env("IAM_GROUPS").split(",") if g.strip()]

ARTIFACT = "artifacts/iam_result.json"


def create_user(client) -> dict:
    try:
        client.create_user(
            UserName=USERNAME,
            Tags=[
                {"Key": "Name", "Value": f"{FIRST_NAME} {LAST_NAME}"},
                {"Key": "Email", "Value": USERNAME},
                {"Key": "CreatedBy", "Value": "onboarding-pipeline"},
            ],
        )
        print(f"  Created IAM user: {USERNAME}")
    except ClientError as e:
        if e.response["Error"]["Code"] == "EntityAlreadyExists":
            print(f"  IAM user '{USERNAME}' already exists — skipping creation.")
        else:
            raise

    password = generate_password()
    client.create_login_profile(
        UserName=USERNAME,
        Password=password,
        PasswordResetRequired=True,
    )
    print(f"  Console login profile created. User must reset password on first login.")

    return {"username": USERNAME, "password": password, "console_access": True}


def assign_groups(client) -> None:
    if not IAM_GROUPS:
        print("  No IAM groups specified — skipping.")
        return

    for group in IAM_GROUPS:
        try:
            client.add_user_to_group(GroupName=group, UserName=USERNAME)
            print(f"  Added to IAM group: {group}")
        except ClientError as e:
            code = e.response["Error"]["Code"]
            if code == "NoSuchEntity":
                print(f"  WARNING: IAM group '{group}' not found — skipping.", file=sys.stderr)
            else:
                raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--assign-groups", action="store_true")
    args = parser.parse_args()

    require_env("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION")
    client = boto3.client("iam")

    os.makedirs("artifacts", exist_ok=True)

    print("=" * 60)
    if args.assign_groups:
        print("AWS IAM — ASSIGN GROUPS")
        print("=" * 60)
        assign_groups(client)
        dump_result(ARTIFACT, {"username": USERNAME, "groups_assigned": IAM_GROUPS})
    else:
        print("AWS IAM — CREATE USER")
        print("=" * 60)
        result = create_user(client)
        assign_groups(client)
        dump_result(ARTIFACT, result)

    print("Done.")


if __name__ == "__main__":
    main()
