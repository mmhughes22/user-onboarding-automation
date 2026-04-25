#!/usr/bin/env python3
"""
Active Directory — create user via LDAPS (port 636).

Password policy applied:
  - Randomly generated (uppercase + lowercase + digits + special)
  - PasswordNeverExpires = true
  - UserMustChangePasswordAtLogon = false
  - Account enabled on creation

Network requirement: runner SG → AD EC2 SG port 636 (LDAPS).
"""

import os
import ssl
import sys

import ldap3
from ldap3 import Connection, Server, Tls, MODIFY_REPLACE, NTLM
from ldap3.core.exceptions import LDAPException

from _common import dump_result, env, generate_password, require_env


AD_HOST = env("AD_SERVER_HOST")
AD_BIND_USER = env("AD_BIND_USER")        # e.g. CORP\svc-onboarding  or  UPN form
AD_BIND_PASSWORD = env("AD_BIND_PASSWORD")
AD_DOMAIN = env("AD_DOMAIN")              # e.g. corp.example.com
AD_BASE_DN = env("AD_BASE_DN")            # e.g. DC=corp,DC=example,DC=com
AD_USERS_OU = env("AD_USERS_OU", f"CN=Users,{env('AD_BASE_DN')}")

USERNAME = env("AD_USERNAME")             # sAMAccountName
FIRST_NAME = env("USER_FIRST_NAME")
LAST_NAME = env("USER_LAST_NAME")
EMAIL = env("USER_EMAIL")

ARTIFACT = "artifacts/ad_result.json"

# userAccountControl flags
UF_NORMAL_ACCOUNT = 0x0200
UF_DONT_EXPIRE_PASSWD = 0x10000
UF_ACCOUNTENABLE = 0x0200   # account enabled (bit NOT set = disabled)
ACCOUNT_FLAGS = UF_NORMAL_ACCOUNT | UF_DONT_EXPIRE_PASSWD


def encode_password(password: str) -> bytes:
    """AD requires passwords as UTF-16-LE wrapped in quotes."""
    return f'"{password}"'.encode("utf-16-le")


def connect() -> Connection:
    tls = Tls(validate=ssl.CERT_REQUIRED)
    server = Server(AD_HOST, port=636, use_ssl=True, tls=tls, get_info=ldap3.ALL)
    conn = Connection(
        server,
        user=AD_BIND_USER,
        password=AD_BIND_PASSWORD,
        authentication=NTLM,
        auto_bind=True,
    )
    return conn


def user_dn() -> str:
    return f"CN={FIRST_NAME} {LAST_NAME},{AD_USERS_OU}"


def create_user(conn: Connection) -> str:
    dn = user_dn()
    upn = f"{USERNAME}@{AD_DOMAIN}"
    password = generate_password()

    attributes = {
        "objectClass": ["top", "person", "organizationalPerson", "user"],
        "sAMAccountName": USERNAME,
        "userPrincipalName": upn,
        "givenName": FIRST_NAME,
        "sn": LAST_NAME,
        "displayName": f"{FIRST_NAME} {LAST_NAME}",
        "mail": EMAIL,
        # Account is initially disabled; password must be set before enabling
        "userAccountControl": str(UF_NORMAL_ACCOUNT | 0x0002),  # disabled
    }

    result = conn.add(dn, attributes=attributes)
    if not result:
        err = conn.result
        if err.get("description") == "entryAlreadyExists":
            print(f"  AD user '{USERNAME}' already exists — skipping creation.")
            return password
        print(f"ERROR creating AD user: {err}", file=sys.stderr)
        sys.exit(1)

    print(f"  Created AD user object: {dn}")

    # Set password (requires LDAPS)
    conn.modify(dn, {"unicodePwd": [(MODIFY_REPLACE, [encode_password(password)])]})
    if not conn.result["result"] == 0:
        print(f"ERROR setting AD password: {conn.result}", file=sys.stderr)
        sys.exit(1)

    # Enable account + set PasswordNeverExpires
    conn.modify(dn, {"userAccountControl": [(MODIFY_REPLACE, [str(ACCOUNT_FLAGS)])]})
    if not conn.result["result"] == 0:
        print(f"ERROR setting AD userAccountControl: {conn.result}", file=sys.stderr)
        sys.exit(1)

    print(f"  Password set. Account enabled with PasswordNeverExpires.")
    return password


# ── AD group assignment placeholder ──────────────────────────────────────────
# Group assignment is not required at this time.
# To implement: iterate over AD_GROUPS env var, resolve group DNs, modify
# the 'member' attribute on each group object.
def assign_groups(conn: Connection) -> None:
    pass


def main() -> None:
    require_env(
        "AD_SERVER_HOST",
        "AD_BIND_USER",
        "AD_BIND_PASSWORD",
        "AD_DOMAIN",
        "AD_BASE_DN",
        "AD_USERNAME",
    )
    os.makedirs("artifacts", exist_ok=True)

    print("=" * 60)
    print("ACTIVE DIRECTORY — CREATE USER")
    print("=" * 60)

    try:
        conn = connect()
    except LDAPException as e:
        print(f"ERROR: Could not connect to AD at {AD_HOST}:636 — {e}", file=sys.stderr)
        sys.exit(1)

    with conn:
        password = create_user(conn)
        assign_groups(conn)

    dump_result(ARTIFACT, {
        "username": USERNAME,
        "upn": f"{USERNAME}@{AD_DOMAIN}",
        "display_name": f"{FIRST_NAME} {LAST_NAME}",
        "password": password,
        "password_never_expires": True,
        "must_change_password": False,
    })

    print("Done.")


if __name__ == "__main__":
    main()
