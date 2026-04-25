#!/usr/bin/env python3
"""
Notify — send admin summary and user welcome emails via AWS SES.

Loads JSON artifacts written by prior stages to build email content.
Always runs (even if prior stages failed) so admins are notified of failures.
"""

import json
import os
import sys
from pathlib import Path
from string import Template

import boto3
from botocore.exceptions import ClientError

from _common import env, load_result, require_env


FROM_ADDRESS = env("SES_FROM_ADDRESS")
ADMIN_EMAIL = env("ADMIN_EMAIL")
USER_EMAIL = env("USER_EMAIL")
FIRST_NAME = env("USER_FIRST_NAME")
LAST_NAME = env("USER_LAST_NAME")
AD_USERNAME = env("AD_USERNAME")
CI_PIPELINE_URL = env("CI_PIPELINE_URL", "N/A")
CI_PIPELINE_ID = env("CI_PIPELINE_ID", "N/A")

TEMPLATE_DIR = Path("email_templates")


def load_template(filename: str) -> Template:
    path = TEMPLATE_DIR / filename
    if not path.exists():
        print(f"WARNING: Email template '{path}' not found.", file=sys.stderr)
        return Template("")
    return Template(path.read_text())


def build_results_summary() -> dict:
    """Aggregate all artifact results into one dict for templating."""
    return {
        "iam": load_result("artifacts/iam_result.json"),
        "idc": load_result("artifacts/idc_result.json"),
        "ad": load_result("artifacts/ad_result.json"),
        "idm": load_result("artifacts/idm_result.json"),
        "workspace": load_result("artifacts/workspace_result.json"),
    }


def send_email(ses, to: str, subject: str, body_html: str, body_text: str) -> bool:
    try:
        ses.send_email(
            Source=FROM_ADDRESS,
            Destination={"ToAddresses": [to]},
            Message={
                "Subject": {"Data": subject},
                "Body": {
                    "Html": {"Data": body_html},
                    "Text": {"Data": body_text},
                },
            },
        )
        print(f"  Email sent to: {to}")
        return True
    except ClientError as e:
        print(f"  WARNING: Failed to send email to {to}: {e}", file=sys.stderr)
        return False


def format_section(label: str, data: dict, keys: list[tuple[str, str]]) -> str:
    """Build a plain-text section for the log summary."""
    if not data:
        return ""
    lines = [f"\n{label}"]
    for key, display in keys:
        val = data.get(key)
        if val is not None:
            lines.append(f"  {display}: {val}")
    return "\n".join(lines)


def print_log_summary(results: dict) -> None:
    print()
    print("=" * 60)
    print("ONBOARDING SUMMARY")
    print("=" * 60)
    print(f"  User     : {FIRST_NAME} {LAST_NAME} <{USER_EMAIL}>")
    print(f"  Pipeline : {CI_PIPELINE_URL}")

    if results["iam"]:
        print(format_section("AWS IAM", results["iam"], [
            ("username", "Username"),
            ("console_access", "Console access"),
        ]))

    if results["idc"]:
        print(format_section("AWS Identity Center", results["idc"], [
            ("username", "Username"),
            ("user_id", "User ID"),
            ("permission_sets", "Permission sets"),
        ]))

    if results["ad"]:
        print(format_section("Active Directory", results["ad"], [
            ("username", "sAMAccountName"),
            ("upn", "UPN"),
            ("password_never_expires", "Password never expires"),
        ]))

    if results["idm"]:
        print(format_section("RedHat IdM", results["idm"], [
            ("username", "Username"),
            ("must_change_password", "Must change password"),
            ("groups_assigned", "Groups"),
        ]))

    if results["workspace"]:
        print(format_section("Amazon WorkSpace", results["workspace"], [
            ("workspace_id", "Workspace ID"),
            ("state", "State"),
            ("bundle_id", "Bundle ID"),
        ]))

    print()


def render_admin_html(results: dict) -> str:
    tpl = load_template("admin_summary.html")
    ws = results["workspace"]
    return tpl.safe_substitute(
        FIRST_NAME=FIRST_NAME,
        LAST_NAME=LAST_NAME,
        USER_EMAIL=USER_EMAIL,
        AD_USERNAME=AD_USERNAME or "n/a",
        CI_PIPELINE_URL=CI_PIPELINE_URL,
        CI_PIPELINE_ID=CI_PIPELINE_ID,
        IAM_USERNAME=results["iam"].get("username", "not created"),
        IDC_USERNAME=results["idc"].get("username", "not created"),
        IDC_USER_ID=results["idc"].get("user_id", "n/a"),
        IDM_USERNAME=results["idm"].get("username", "not created"),
        IDM_GROUPS=", ".join(results["idm"].get("groups_assigned", [])) or "none",
        WORKSPACE_ID=ws.get("workspace_id", "not provisioned"),
        WORKSPACE_STATE=ws.get("state", "n/a"),
    )


def render_welcome_html(results: dict) -> str:
    tpl = load_template("welcome_user.html")

    iam = results["iam"]
    idc = results["idc"]
    ad = results["ad"]
    idm = results["idm"]
    ws = results["workspace"]

    return tpl.safe_substitute(
        FIRST_NAME=FIRST_NAME,
        LAST_NAME=LAST_NAME,
        IAM_USERNAME=iam.get("username", ""),
        IAM_PASSWORD=iam.get("password", ""),
        IAM_ENABLED="true" if iam else "false",
        IDC_USERNAME=idc.get("username", ""),
        IDC_ENABLED="true" if idc else "false",
        AD_USERNAME=ad.get("username", ""),
        AD_UPN=ad.get("upn", ""),
        AD_PASSWORD=ad.get("password", ""),
        AD_ENABLED="true" if ad else "false",
        IDM_USERNAME=idm.get("username", ""),
        IDM_PASSWORD=idm.get("password", ""),
        IDM_ENABLED="true" if idm else "false",
        WORKSPACE_ID=ws.get("workspace_id", ""),
        WORKSPACE_ENABLED="true" if ws else "false",
    )


def main() -> None:
    require_env("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_DEFAULT_REGION",
                "SES_FROM_ADDRESS", "ADMIN_EMAIL")

    results = build_results_summary()
    print_log_summary(results)

    ses = boto3.client("ses")

    # Admin notification
    admin_html = render_admin_html(results)
    admin_text = f"Onboarding complete for {FIRST_NAME} {LAST_NAME} <{USER_EMAIL}>. See pipeline: {CI_PIPELINE_URL}"
    send_email(
        ses,
        to=ADMIN_EMAIL,
        subject=f"[Onboarding] {FIRST_NAME} {LAST_NAME} — provisioning complete",
        body_html=admin_html,
        body_text=admin_text,
    )

    # User welcome email (only if we have their email and created at least one account)
    if USER_EMAIL and any(results.values()):
        welcome_html = render_welcome_html(results)
        welcome_text = (
            f"Welcome, {FIRST_NAME}!\n\n"
            "Your accounts have been created. Please see the HTML version of this email "
            "for your login credentials and instructions."
        )
        send_email(
            ses,
            to=USER_EMAIL,
            subject="Welcome — your team accounts are ready",
            body_html=welcome_html,
            body_text=welcome_text,
        )

    print("Notification stage complete.")


if __name__ == "__main__":
    main()
