# user-onboarding-automation

A GitLab CI/CD pipeline that automates new team member account provisioning across AWS IAM, AWS Identity Center, Microsoft Active Directory, RedHat IdM, and Amazon WorkSpaces.

---

## Overview

The pipeline is triggered manually via the GitLab UI. An admin fills in the pipeline variables for the new user, selects which systems to provision, and the pipeline handles the rest — creating accounts, assigning groups/permissions, optionally provisioning a WorkSpace, and emailing both the admin and the new user when complete.

---

## Pipeline Stages

```
validate → provision-identity → assign-groups → provision-workspace → notify
```

| Stage | Jobs | Description |
|---|---|---|
| `validate` | `validate-inputs` | Checks all required variables are present and consistent before touching any system |
| `provision-identity` | `create-iam-user`, `create-idc-user`, `create-ad-user`, `create-idm-user` | Creates accounts in parallel across selected systems |
| `assign-groups` | `assign-iam-groups`, `assign-idc-permission-sets`, `assign-idm-groups` | Assigns groups/permission sets in parallel after accounts exist |
| `provision-workspace` | `provision-workspace` | Provisions an Amazon WorkSpace linked to the new AD account |
| `notify` | `send-notifications` | Sends an admin summary and a user welcome email via AWS SES |

---

## Systems Supported

| System | Notes |
|---|---|
| **AWS IAM** | Console-only user; username = `USER_EMAIL`; user must reset password at first login |
| **AWS Identity Center** | Username = `USER_EMAIL`; permission sets assigned by name |
| **Active Directory** | EC2-hosted Windows DC connected via LDAPS (port 636); sAMAccountName supplied as `AD_USERNAME`; password never expires, no change required at logon (account is a PIV backup) |
| **RedHat IdM (FreeIPA)** | EC2-hosted; accessed via FreeIPA JSON-RPC API (port 443); username = local part of `USER_EMAIL`; user must change password at first login |
| **Amazon WorkSpaces** | Linked to AD account; fixed bundle configured via `WORKSPACE_BUNDLE_ID`; provisioning is fire-and-forget |

---

## Repository Structure

```
.
├── .gitlab-ci.yml                  # Pipeline definition
├── scripts/
│   ├── _common.py                  # Shared helpers (env, password generation, artifact I/O)
│   ├── validate.py                 # Input validation (stage 1)
│   ├── aws_iam.py                  # IAM user creation and group assignment
│   ├── aws_idc.py                  # Identity Center user creation and permission set assignment
│   ├── ad_user.py                  # Active Directory user creation via LDAPS
│   ├── idm_user.py                 # RedHat IdM user creation and group assignment
│   ├── workspaces.py               # Amazon WorkSpace provisioning
│   └── notify.py                   # SES email notifications (admin + user welcome)
└── email_templates/
    ├── welcome_user.html           # Welcome email sent to the new user with credentials
    └── admin_summary.html          # Summary email sent to the admin after provisioning
```

---

## Pipeline Inputs

Set these as variables when running the pipeline manually (CI/CD → Pipelines → Run pipeline).

| Variable | Required | Description |
|---|---|---|
| `USER_FIRST_NAME` | Yes | User's first name |
| `USER_LAST_NAME` | Yes | User's last name |
| `USER_EMAIL` | Yes | User's email — used as IAM/IDC username; IdM username is derived from the local part |
| `AD_USERNAME` | If AD enabled | Active Directory sAMAccountName (e.g. `j.smith`) |
| `CREATE_IAM_USER` | No | `true` to create an IAM user (default: `false`) |
| `CREATE_IDC_USER` | No | `true` to create an Identity Center user (default: `false`) |
| `CREATE_AD_USER` | No | `true` to create an AD user (default: `false`) |
| `CREATE_IDM_USER` | No | `true` to create an IdM user (default: `false`) |
| `PROVISION_WORKSPACE` | No | `true` to provision a WorkSpace — requires `CREATE_AD_USER=true` (default: `false`) |
| `IAM_GROUPS` | No | Comma-separated IAM group names |
| `IDC_PERMISSION_SETS` | No | Comma-separated IDC permission set names |
| `IDM_GROUPS` | No | Comma-separated IdM group names |

---

## Required CI/CD Variables (Secrets)

Configure these in **Settings → CI/CD → Variables** in GitLab. Mark sensitive values as masked/protected.

### AWS (all jobs)
| Variable | Description |
|---|---|
| `AWS_ACCESS_KEY_ID` | AWS access key |
| `AWS_SECRET_ACCESS_KEY` | AWS secret key |
| `AWS_DEFAULT_REGION` | AWS region (e.g. `us-east-1`) |
| `AWS_ACCOUNT_ID` | AWS account ID — required for IDC permission set assignment |

### Active Directory
| Variable | Description |
|---|---|
| `AD_SERVER_HOST` | Hostname or IP of the AD domain controller |
| `AD_BIND_USER` | Bind account in `DOMAIN\username` or UPN format |
| `AD_BIND_PASSWORD` | Bind account password |
| `AD_DOMAIN` | AD domain name (e.g. `corp.example.com`) |
| `AD_BASE_DN` | Base DN (e.g. `DC=corp,DC=example,DC=com`) |
| `AD_USERS_OU` | OU for new user objects — defaults to `CN=Users,<AD_BASE_DN>` if not set |

### RedHat IdM
| Variable | Description |
|---|---|
| `IDM_SERVER_HOST` | Hostname of the IdM server |
| `IDM_ADMIN_USER` | IdM admin username |
| `IDM_ADMIN_PASSWORD` | IdM admin password |

### AWS Identity Center
| Variable | Description |
|---|---|
| `IDC_IDENTITY_STORE_ID` | Identity store ID (e.g. `d-1234567890`) |
| `IDC_INSTANCE_ARN` | SSO instance ARN |

### Amazon WorkSpaces
| Variable | Description |
|---|---|
| `WORKSPACE_DIRECTORY_ID` | AWS Directory Service directory ID linked to the WorkSpaces deployment |
| `WORKSPACE_BUNDLE_ID` | WorkSpace bundle ID — update this when the image changes |

### Notifications
| Variable | Description |
|---|---|
| `SES_FROM_ADDRESS` | Verified SES sender address |
| `ADMIN_EMAIL` | Admin email address for the provisioning summary |

---

## Network Requirements

The GitLab runner must be able to reach the following:

| Destination | Port | Protocol | Used by |
|---|---|---|---|
| AD domain controller | 636 | LDAPS | `ad_user.py` |
| IdM server | 443 | HTTPS | `idm_user.py` |
| AWS APIs | 443 | HTTPS | All AWS scripts |

Ensure the runner's security group allows outbound traffic on these ports to the respective EC2 instances.

---

## Notes

- **WorkSpace bundle ID** — The bundle ID is read from the `WORKSPACE_BUNDLE_ID` CI/CD variable. Update it in GitLab when the WorkSpace image is rebuilt.
- **AD group assignment** — The `assign_groups` function in `ad_user.py` exists as a placeholder and is currently a no-op. Group assignment logic can be added there when needed.
- **API/webhook trigger** — The pipeline accepts both `web` (manual UI) and `api` trigger sources, making it straightforward to integrate with an external system (e.g. HR platform, Jira) in the future.
- **SES sender verification** — The address in `SES_FROM_ADDRESS` must be verified in AWS SES before emails will send.
