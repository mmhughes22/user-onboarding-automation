#!/usr/bin/env python3
"""
Validate pipeline inputs before any provisioning begins.
Exits non-zero on any validation failure so the pipeline stops early.
"""

import os
import re
import sys


def env(key: str) -> str:
    return os.environ.get(key, "").strip()


def flag(key: str) -> bool:
    return env(key).lower() == "true"


errors: list[str] = []


# ── Required base fields ──────────────────────────────────────────────────────
first_name = env("USER_FIRST_NAME")
last_name = env("USER_LAST_NAME")
email = env("USER_EMAIL")

if not first_name:
    errors.append("USER_FIRST_NAME is required.")
if not last_name:
    errors.append("USER_LAST_NAME is required.")
if not email:
    errors.append("USER_EMAIL is required.")
elif not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
    errors.append(f"USER_EMAIL '{email}' does not look like a valid email address.")

# ── At least one system must be selected ──────────────────────────────────────
create_iam = flag("CREATE_IAM_USER")
create_idc = flag("CREATE_IDC_USER")
create_ad = flag("CREATE_AD_USER")
create_idm = flag("CREATE_IDM_USER")
provision_ws = flag("PROVISION_WORKSPACE")

if not any([create_iam, create_idc, create_ad, create_idm, provision_ws]):
    errors.append(
        "At least one of CREATE_IAM_USER, CREATE_IDC_USER, CREATE_AD_USER, "
        "CREATE_IDM_USER, or PROVISION_WORKSPACE must be set to true."
    )

# ── AD-specific validation ────────────────────────────────────────────────────
if create_ad and not env("AD_USERNAME"):
    errors.append("AD_USERNAME is required when CREATE_AD_USER is true.")

# ── WorkSpaces requires AD ────────────────────────────────────────────────────
if provision_ws and not create_ad:
    errors.append(
        "PROVISION_WORKSPACE requires CREATE_AD_USER to also be true, "
        "as WorkSpaces must be linked to an AD account."
    )

# ── Required CI/CD secret variables ──────────────────────────────────────────
required_secrets: list[tuple[str, str]] = [
    ("AWS_ACCESS_KEY_ID", "AWS credentials"),
    ("AWS_SECRET_ACCESS_KEY", "AWS credentials"),
    ("AWS_DEFAULT_REGION", "AWS region"),
    ("SES_FROM_ADDRESS", "SES sender address"),
    ("ADMIN_EMAIL", "admin notification recipient"),
]
if create_ad or provision_ws:
    required_secrets += [
        ("AD_SERVER_HOST", "AD server hostname"),
        ("AD_BIND_USER", "AD bind user DN"),
        ("AD_BIND_PASSWORD", "AD bind password"),
        ("AD_DOMAIN", "AD domain (e.g. corp.example.com)"),
        ("AD_BASE_DN", "AD base DN (e.g. DC=corp,DC=example,DC=com)"),
    ]
if create_idm:
    required_secrets += [
        ("IDM_SERVER_HOST", "IdM server hostname"),
        ("IDM_ADMIN_USER", "IdM admin username"),
        ("IDM_ADMIN_PASSWORD", "IdM admin password"),
    ]
if create_idc:
    required_secrets += [
        ("IDC_IDENTITY_STORE_ID", "IDC identity store ID"),
        ("IDC_INSTANCE_ARN", "IDC instance ARN"),
    ]

for var, label in required_secrets:
    if not env(var):
        errors.append(f"CI/CD variable '{var}' ({label}) is not set.")

# ── Report ────────────────────────────────────────────────────────────────────
print("=" * 60)
print("ONBOARDING PIPELINE — INPUT VALIDATION")
print("=" * 60)
print(f"  User          : {first_name} {last_name} <{email}>")
print(f"  IAM user      : {create_iam}")
print(f"  IDC user      : {create_idc}")
print(f"  AD user       : {create_ad}  (username: {env('AD_USERNAME') or 'n/a'})")
print(f"  IdM user      : {create_idm}  (username: {email.split('@')[0] if email else 'n/a'})")
print(f"  WorkSpace     : {provision_ws}")

if errors:
    print()
    print("VALIDATION FAILED — the following errors must be resolved:")
    for i, err in enumerate(errors, 1):
        print(f"  {i}. {err}")
    sys.exit(1)

print()
print("Validation passed. Proceeding with provisioning.")
