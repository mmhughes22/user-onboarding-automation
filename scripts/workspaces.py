#!/usr/bin/env python3
"""
Amazon WorkSpaces — provision a WorkSpace for the AD user.

Bundle ID is hardcoded below. Update WORKSPACE_BUNDLE_ID when the image changes.
The script fires the create request and exits on a successful API response;
it does not poll for the AVAILABLE state (provisioning takes several minutes).

Network requirement: AWS API reachable from runner (internet or VPC endpoint).
"""

import os
import sys

import boto3
from botocore.exceptions import ClientError

from _common import dump_result, env, require_env


# ── Update this value when the WorkSpace bundle image changes ─────────────────
WORKSPACE_BUNDLE_ID = env("WORKSPACE_BUNDLE_ID", "wsb-CHANGEME")

AD_USERNAME = env("AD_USERNAME")
DIRECTORY_ID = env("WORKSPACE_DIRECTORY_ID")   # AWS Directory Service directory ID

ARTIFACT = "artifacts/workspace_result.json"


def provision(client) -> dict:
    try:
        resp = client.create_workspaces(
            Workspaces=[
                {
                    "DirectoryId": DIRECTORY_ID,
                    "UserName": AD_USERNAME,
                    "BundleId": WORKSPACE_BUNDLE_ID,
                    "WorkspaceProperties": {
                        "RunningMode": "ALWAYS_ON",
                    },
                    "Tags": [
                        {"Key": "CreatedBy", "Value": "onboarding-pipeline"},
                        {"Key": "ADUser", "Value": AD_USERNAME},
                    ],
                }
            ]
        )
    except ClientError as e:
        print(f"ERROR calling create_workspaces: {e}", file=sys.stderr)
        sys.exit(1)

    failed = resp.get("FailedRequests", [])
    pending = resp.get("PendingRequests", [])

    if failed:
        code = failed[0].get("ErrorCode", "Unknown")
        message = failed[0].get("ErrorMessage", "No message")
        print(f"ERROR: WorkSpace creation failed — {code}: {message}", file=sys.stderr)
        sys.exit(1)

    if not pending:
        print("ERROR: WorkSpace API returned neither pending nor failed.", file=sys.stderr)
        sys.exit(1)

    ws = pending[0]
    workspace_id = ws.get("WorkspaceId", "unknown")
    state = ws.get("State", "PENDING")

    print(f"  WorkSpace provisioning initiated.")
    print(f"  WorkSpace ID : {workspace_id}")
    print(f"  State        : {state}")
    print(f"  Directory    : {DIRECTORY_ID}")
    print(f"  Bundle       : {WORKSPACE_BUNDLE_ID}")
    print(f"  User         : {AD_USERNAME}")
    print()
    print("  Note: WorkSpaces typically take 20-40 minutes to reach AVAILABLE state.")

    return {
        "workspace_id": workspace_id,
        "state": state,
        "directory_id": DIRECTORY_ID,
        "bundle_id": WORKSPACE_BUNDLE_ID,
        "ad_username": AD_USERNAME,
    }


def main() -> None:
    require_env(
        "AWS_ACCESS_KEY_ID",
        "AWS_SECRET_ACCESS_KEY",
        "AWS_DEFAULT_REGION",
        "WORKSPACE_DIRECTORY_ID",
        "AD_USERNAME",
    )

    if WORKSPACE_BUNDLE_ID == "wsb-CHANGEME":
        print(
            "ERROR: WORKSPACE_BUNDLE_ID has not been configured. "
            "Set the WORKSPACE_BUNDLE_ID CI/CD variable or update the default in workspaces.py.",
            file=sys.stderr,
        )
        sys.exit(1)

    os.makedirs("artifacts", exist_ok=True)

    print("=" * 60)
    print("AMAZON WORKSPACES — PROVISION")
    print("=" * 60)

    client = boto3.client("workspaces")
    result = provision(client)
    dump_result(ARTIFACT, result)

    print("Done.")


if __name__ == "__main__":
    main()
