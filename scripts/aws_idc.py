#!/usr/bin/env python3
"""
AWS Identity Center (SSO) — create user, assign permission sets.
Run modes:
  python aws_idc.py                         → create user
  python aws_idc.py --assign-permission-sets → assign permission sets to existing user
"""

import argparse
import os
import sys

import boto3
from botocore.exceptions import ClientError

from _common import dump_result, env, generate_password, require_env


EMAIL = env("USER_EMAIL")
FIRST_NAME = env("USER_FIRST_NAME")
LAST_NAME = env("USER_LAST_NAME")
IDENTITY_STORE_ID = env("IDC_IDENTITY_STORE_ID")
INSTANCE_ARN = env("IDC_INSTANCE_ARN")
PERMISSION_SETS = [p.strip() for p in env("IDC_PERMISSION_SETS").split(",") if p.strip()]
AWS_ACCOUNT_ID = env("AWS_ACCOUNT_ID")

ARTIFACT = "artifacts/idc_result.json"


def get_or_create_user(idc_client) -> str:
    """Create the IDC user; return the user ID."""
    try:
        resp = idc_client.create_user(
            IdentityStoreId=IDENTITY_STORE_ID,
            UserName=EMAIL,
            Name={"GivenName": FIRST_NAME, "FamilyName": LAST_NAME},
            DisplayName=f"{FIRST_NAME} {LAST_NAME}",
            Emails=[{"Value": EMAIL, "Type": "work", "Primary": True}],
        )
        user_id = resp["UserId"]
        print(f"  Created IDC user: {EMAIL} (ID: {user_id})")
        return user_id
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConflictException":
            # User already exists — look up the ID
            print(f"  IDC user '{EMAIL}' already exists — fetching ID.")
            resp = idc_client.list_users(
                IdentityStoreId=IDENTITY_STORE_ID,
                Filters=[{"AttributePath": "UserName", "AttributeValue": EMAIL}],
            )
            users = resp.get("Users", [])
            if not users:
                print("ERROR: Could not find existing IDC user.", file=sys.stderr)
                sys.exit(1)
            return users[0]["UserId"]
        raise


def resolve_permission_set_arn(sso_client, name: str) -> str | None:
    paginator = sso_client.get_paginator("list_permission_sets")
    for page in paginator.paginate(InstanceArn=INSTANCE_ARN):
        for arn in page["PermissionSets"]:
            desc = sso_client.describe_permission_set(
                InstanceArn=INSTANCE_ARN, PermissionSetArn=arn
            )
            if desc["PermissionSet"]["Name"] == name:
                return arn
    return None


def assign_permission_sets(sso_client, user_id: str) -> list[str]:
    if not PERMISSION_SETS:
        print("  No permission sets specified — skipping.")
        return []

    if not AWS_ACCOUNT_ID:
        print(
            "  WARNING: AWS_ACCOUNT_ID not set — cannot assign permission sets.",
            file=sys.stderr,
        )
        return []

    assigned = []
    for ps_name in PERMISSION_SETS:
        arn = resolve_permission_set_arn(sso_client, ps_name)
        if not arn:
            print(f"  WARNING: Permission set '{ps_name}' not found — skipping.", file=sys.stderr)
            continue
        try:
            sso_client.create_account_assignment(
                InstanceArn=INSTANCE_ARN,
                TargetId=AWS_ACCOUNT_ID,
                TargetType="AWS_ACCOUNT",
                PermissionSetArn=arn,
                PrincipalType="USER",
                PrincipalId=user_id,
            )
            print(f"  Assigned permission set: {ps_name}")
            assigned.append(ps_name)
        except ClientError as e:
            if e.response["Error"]["Code"] == "ConflictException":
                print(f"  Permission set '{ps_name}' already assigned — skipping.")
                assigned.append(ps_name)
            else:
                raise

    return assigned


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--assign-permission-sets", action="store_true")
    args = parser.parse_args()

    require_env(
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_DEFAULT_REGION",
        "IDC_IDENTITY_STORE_ID",
        "IDC_INSTANCE_ARN",
    )

    idc_client = boto3.client("identitystore")
    sso_client = boto3.client("sso-admin")
    os.makedirs("artifacts", exist_ok=True)

    print("=" * 60)
    if args.assign_permission_sets:
        print("AWS IDC — ASSIGN PERMISSION SETS")
        print("=" * 60)
        # Need user ID — look it up
        user_id = get_or_create_user(idc_client)
        assigned = assign_permission_sets(sso_client, user_id)
        dump_result(ARTIFACT, {"username": EMAIL, "user_id": user_id, "permission_sets": assigned})
    else:
        print("AWS IDC — CREATE USER")
        print("=" * 60)
        user_id = get_or_create_user(idc_client)
        assigned = assign_permission_sets(sso_client, user_id)
        dump_result(ARTIFACT, {"username": EMAIL, "user_id": user_id, "permission_sets": assigned})

    print("Done.")


if __name__ == "__main__":
    main()
