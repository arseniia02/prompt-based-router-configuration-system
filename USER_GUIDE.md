*APPENDIX 10*

# USER GUIDE FOR THE ADMINISTRATOR AND NETWORK ENGINEER

## 1. User Roles

| Role | Main Responsibility | Main Pages |
| --- | --- | --- |
| Administrator | Manages accounts, router connection metadata, connection testing, configuration privileges, approval requests, dashboard overview, and audit log review. | Dashboard, User Management, Router Connections, Approval Requests, Audit Logs, Account Settings |
| Network Engineer | Creates natural-language configuration requests, reviews generated commands and validation results, authorizes approved changes, and requests current router state. | Chat Workspace, My Requests, Account Settings, Help |

## 2. General Access Flow

1) Open the application landing page.

2) Choose Login to enter the secure workspace.

3) Enter username or email and password.

4) After successful login, the backend returns the user role.

5) Administrators are directed to the Dashboard. Network Engineers are directed to the Chat Workspace.

> **Initial administrator registration**
>
> The registration page is only for creating the first administrator when no administrator exists. After the first administrator exists, normal users and additional administrators are created only from Administrator -> User Management.

## 3. Administrator Guide

The Administrator controls the operational setup of the system. The most important tasks are creating users, adding router connection metadata, testing SSH connection readiness, and reviewing high-level audit events.

### 3.1. Dashboard

The Dashboard gives a short system overview after backend data is available. It summarizes users, configured routers, connection health, and audit event counts.

Use it as a quick status page after logging in.

If values are empty, the backend has no related records yet or the dashboard endpoint cannot load them.

Connection health shows the latest recorded test result and its timestamp. Run Test Connection from the saved router row to refresh an old result.

### 3.2. User Management

User Management is used to create and maintain authorized accounts. The system does not allow public self-registration for normal users.

1)   Open User Management from the administrator sidebar.

2)   Fill in full name, username, email, role, account status, and a temporary password.

3)   Choose the correct role: ADMIN for administrators or NETWORK_ENGINEER for engineers.

4)   For a Network Engineer, choose the configuration privilege level and create the user. The account becomes available for login when it is active.

5)   Use Reset Password in the user’s row when the account needs a new temporary password.

6)   To change an engineer’s privilege, select the engineer under Configuration Privilege, select a level, and click Save Privilege. Level 1 covers low-risk changes, Level 2 also covers medium-risk changes, and Level 3 also covers high-risk changes. Eligible changes above the assigned level require Administrator approval. Critical-risk changes are blocked.

> **User safety rule**
>
> Create only real authorized project users. Disabled users should not be allowed into protected administrator or engineer pages.

### 3.3. Router Connection Management

Router Connection Management stores the connection metadata that the backend needs before it can collect router state or deploy configuration commands.

| Field | Meaning |
| --- | --- |
| Router Code | Short unique code used to identify the router in the system. |
| Router Name | Human-readable router name. |
| Hostname / Management IP | The hostname identifies the device. The backend uses the Management IP for SSH access. |
| SSH Port | Usually 22 unless the router uses a custom SSH port. |
| SSH Username | Username used for the SSH session. |
| Authentication Method | Use Password for the current SSH implementation. |
| Credential Reference | Name of the backend environment variable containing the SSH password. |
| Password or SSH Key Secret | Enter the SSH password in this field when setting or replacing the credential. The backend stores it in its local .env file and does not return it to the frontend. |
| Administrative Status | Shows whether the router record should be used by the system. |

1) Enter the router connection details.

2) Enter the SSH password when setting or replacing the saved credential.

3) Save the router. The database stores the metadata and credential reference, not the real secret.

4) Under Configured Routers, click Test Connection in the saved router’s row. The test uses that router’s saved settings and credential. The result updates Connection Status and Last Connection Test.

> **Secret handling**
>
> The real router password/private key is never stored in the router_connections table and should never appear in audit logs or frontend responses. For the local prototype, the backend can store the secret in its .env file using the credential reference name.

### 3.4. Audit Logs

Audit Logs display high-level events returned by the backend. They are intended for traceability, not for storing full command outputs or secrets.

Typical events include login, user creation, router create/update/test, configuration generation, deployment authorization, deployment result, and verification result.

Use filters to narrow events by user, router code, event type, status, or UTC date.

If the table is empty, no audit events have been recorded yet or the backend cannot load them.

### 3.5. Account Settings

Account Settings lets the administrator review personal account information and security-related settings. Passwords are never displayed after creation.

### 3.6. Administrator Quick Checklist

- Create only authorized accounts.

- Use active/disabled status carefully.

- Configure router metadata before engineers deploy changes.

- Test router SSH connectivity after adding or updating secrets.

- Review audit logs after important operations.

### 3.7. Approval Requests

1) Open Approval Requests from the administrator sidebar and select Pending in the status filter.

2) Open a request assigned to you and review the target router, requested change, generated commands, risk level, and any engineer comment.

3) Enter an optional decision comment and click Approve or Reject. The engineer can review the decision in My Requests.

## 4. Network Engineer Guide

The Network Engineer works mainly in the Chat Workspace. The engineer submits a natural-language request, reviews the generated configuration and validation output, and authorizes deployment only after the backend checks are complete.

### 4.1. Chat Workspace Overview

The center panel shows the active conversation and backend results.

The bottom bar is used to select the AI model and enter a request or refinement.

The device context panel shows the selected router, configuration domain, risk level, validation status, authorization status, and sending result.

The conversation is kept in the open Chat Workspace. Submitted approval requests can be reviewed in My Requests, and requests ready to send can be reopened in the workspace.

### 4.2. Asking What the System Can Do

The engineer can ask a help-style question such as "What can this app do?" The assistant should answer briefly, give examples, and suggest useful next actions such as showing the current router state or generating a configuration request.

### 4.3. Showing Current Router State

Current router state requests are read-only, but they still require authorization because they collect device details.

1) Type a request such as "Show router state" or "Show the current status of the router".

2) The system recognizes this as a state collection request, not a configuration deployment request.

3) Click Authorize to open the password confirmation popup.

4) Enter your account password.

5) Click Show Router State after authorization. The backend connects to the router and runs read-only state commands.

> **State collection examples**
>
> The backend may collect interface, route, NAT, firewall, and version information. These results help the engineer understand the current router before requesting changes.

### 4.4. Generating a Configuration

1) Choose or confirm the active router in the device context panel.

2) Choose the most relevant configuration domain when available.

3) Write a clear natural-language request in the bottom input bar.

4) Click Send.

5) The backend extracts the intent, selects the matching policy and template, collects pre-generation router state, renders the VyOS commands, validates the result, and calculates risk.

> **Example configuration request**
>
> Create VLAN 20 on interface eth1 with IP address 192.168.20.1/24 and description Student_VLAN_20.

### 4.5. Reviewing Backend Results

Before deployment, the engineer should review all generated output carefully.

| Section | What to Check |
| --- | --- |
| Configuration Explanation | What the proposed change will do and which rendered parameters are used. |
| Generated Commands | The VyOS commands that will be sent after authorization and any required Administrator approval. |
| Validation and Risk Summary | Whether required parameters exist, whether pre-generation state is safe, and the risk level. |
| Pre-Generation State Check | Evidence collected before deployment, used to avoid duplicates or conflicts. |
| Device Context | Current risk, validation, authorization, and sending status. |

### 4.6. Validation Failure

If validation fails, the Authorize button is disabled. The engineer must read the short failure message and correct the request or router state before deployment.

- A failure can happen when required parameters are missing.

- A failure can happen when the requested object already exists and the intent is to add it.

- A failure can happen when the requested object is missing and the intent is to delete it.

- A failure can happen when current router state conflicts with the requested configuration.

### 4.7. Refining a Request

Refine Prompt is used when the generated result is incomplete, wrong, or needs clarification. The system should keep the original request and combine it with one or more refinements so the backend can extract the final intended change again.

Use refinement to add missing details such as interface, VLAN ID, subnet, next hop, DNS server, or rule number.

Do not use refinement to approve a risky change. Approval is a separate authorization step.

If several refinements are added, the system should use the original request plus all refinements to decide the final intent.

### 4.8. Approval and Deployment

1) Review the generated commands, validation result, and risk summary.

2) If validation passed and the request is eligible, click Authorize and enter your account password.

3) If the risk exceeds your privilege, select an Administrator in the approval dialog and submit the request. Follow the decision in My Requests.

4) If the Administrator approves the request, reopen it from the ready requests list in the Chat Workspace and confirm your password again. If approval is not required, you can continue after the first password confirmation.

5) Click Send Configuration to deploy the saved commands. If the password confirmation has expired, authorize again before sending.

> **Deployment safety rule**
>
> Generated commands are never deployed directly from the text area. Deployment starts only after authorization, any required Administrator approval, and an explicit Send Configuration action.

### 4.9. Post-Deployment Verification

After deployment, the backend collects verification-specific router state and checks whether the intended change is present or absent, depending on the intent.

For add/update requests, verification usually expects the configured object to exist after deployment.

For delete/remove requests, verification usually expects the configured object to be absent after deployment.

The result should show deployment status, verification status, checked sections, and a short explanation of the collected state.

High-level completion events may appear in Audit Logs.

### 4.10. Network Engineer Quick Checklist

- Select the correct router and domain before sending a request.

- Write requests with exact interface, VLAN, subnet, rule, or route details when possible.

- Read validation and risk messages before approval.

- Do not approve if validation failed or the generated commands do not match the requested change.

Use Show router state when you need to inspect current router data before configuring.

### 4.11. Useful Example Prompts

| Goal | Example Prompt |
| --- | --- |
| Show current state | Show the current router state. |
| Create VLAN | Create VLAN 20 on interface eth1 with IP address 192.168.20.1/24 and description Student_VLAN_20. |
| Delete VLAN | Delete VLAN 10 from interface eth1. |
| Set DNS | Set the router DNS server to 8.8.8.8. Do not change interface IP addresses. |
| Configure source NAT | Configure source NAT for VLAN 10 so devices in 192.168.10.0/24 can access the Internet through eth2. |
| Ask app help | What can this application do? |

### 4.12. Common Messages and Meaning

| Message | Meaning | Recommended Action |
| --- | --- | --- |
| Backend unavailable | The frontend cannot reach the FastAPI backend. | Start or restart the backend and try again. |
| No active router selected | The request needs a router context first. | Select or configure a router. |
| Validation failed | The backend found missing parameters or a router-state conflict. | Read the failure reason and refine the request or fix the router state. |
| Authorization required | The action needs password confirmation before device details are collected or commands are sent. | Enter your account password when prompted. |
| Connection status unknown | No connection test result is recorded yet. | Use Test Connection in the saved router’s row. |
| Secret is missing | The backend cannot resolve the SSH password from the credential reference. | Enter the secret in the router form or set the backend .env variable. |

### 4.13. Security and Safety Notes

Only the first administrator can be created through the setup page. All later users are created by an administrator.

Router passwords and private keys are not stored in PostgreSQL.

The frontend must not display real router secrets after saving.

Audit Logs store high-level events, not full secrets or unnecessary sensitive details.

Router state collection and deployment require backend authorization logic.

Engineers should not approve generated commands unless they match the requested change and validation has passed.

### 4.14. Short Troubleshooting Guide

| Problem | Likely Cause | What to Do |
| --- | --- | --- |
| Cannot log in | Backend is stopped, credentials are wrong, or account is disabled. | Start backend, check credentials, or ask an administrator to verify account status. |
| Router test fails | Wrong IP, port, username, password, or router is unreachable. | Check reachability and the saved router settings. Replace the password only if it is missing or incorrect, then test the saved router again. |
| Generated commands are incomplete | The prompt did not include enough required parameters or the wrong intent was selected. | Use Refine Prompt with exact missing details. |
| Authorize button is disabled | Validation failed, the request is blocked, or it is no longer available for authorization. | Review the validation message or start a new corrected request. |
| Audit logs are empty | No events have been recorded or backend cannot load logs. | Perform a login, router test, or configuration action, then refresh Audit Logs. |
