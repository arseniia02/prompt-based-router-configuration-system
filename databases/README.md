# Database: Router Automation System

This folder contains PostgreSQL database files for the database-only part of the project. The files define reference tables, support tables, router state storage, and post-deployment verification metadata.

No backend logic, API endpoints, frontend UI, SSH connection logic, AI extraction logic, or deployment logic is implemented here.

## Execution Order

Run the SQL files in this order:

1. `001_create_policy_template_tables.sql`
2. `002_seed_configuration_templates.sql`
3. `003_seed_network_policies.sql`
4. `004_create_router_state_tables.sql`
5. `005_seed_state_collection_commands.sql`
6. `006_seed_intent_verification_requirements.sql`
7. `007_create_core_support_tables.sql`
8. `008_seed_roles.sql`
9. `009_seed_validation_rules.sql`
10. `010_create_configuration_request_workflow.sql`

All final SQL files should be placed together in `D:\router-automation-system\databases` for import.

For an existing database, review the [privilege and approval migration](010_create_configuration_request_workflow.sql). Do not rerun the original seed scripts just to install the approval workflow.

## Main Tables

## Router State Collection Purposes

The database separates router state logic into three purposes without creating duplicate runtime state tables.

1. Baseline collection requires a successful SSH connection first. After connection validation, the backend sends general `show` commands, confirms reachability, and collects a current-state snapshot. Store the output in `router_network_states` with `collection_phase = 'baseline'` and no related intent, policy, or template.

2. Pre-generation state checking requires a successful SSH connection first. After intent extraction and policy selection, but before rendering final VyOS commands, the backend sends policy-specific `precheck_command_codes`. `network_policies` stores the required state sections, `precheck_command_codes`, `precheck_extract_targets`, `validation_rule_codes`, `conflict_check_type`, and risk metadata needed for this step. Store the output in `router_network_states` with `collection_phase = 'pre_generation'`.

3. Post-deployment verification requires a successful SSH connection first. After user approval and command deployment, the backend sends verification-specific commands from `intent_verification_requirements.verification_command_codes`. Store the actual post-deployment raw command outputs and AI-extracted state in `router_network_states` with `collection_phase = 'post_deployment'` and the related intent, policy, and template codes.

All actual gathered and AI-extracted router state snapshots belong only in `router_network_states`. Do not create separate runtime state tables for routing, firewall, VLANs, NAT, services, or verification results.

## Important Relationships

`router_network_states.router_id` references `router_connections.router_id`. State snapshots must use an existing router ID from `router_connections`; they must not generate a new router ID.

`router_network_states.related_policy_code` and `router_network_states.related_template_code` connect a collected snapshot to the policy and template used in the flow. These fields are nullable because baseline state is collected before a specific policy/template may be selected.

`intent_verification_requirements.template_code` references `configuration_templates.template_code`. `intent_verification_requirements` also connects to `network_policies` by `(configuration_domain, intent_type)`, using the unique policy relationship for that pair.

Some logical mappings are stored as JSONB code lists, so they are not shown as ERD foreign-key lines. This is intentional in the simplified design for command codes and validation rule codes, including `network_policies.precheck_command_codes`, `network_policies.validation_rule_codes`, and `intent_verification_requirements.verification_command_codes`.

Reusable reference tables do not have `router_id`: `configuration_templates`, `network_policies`, `router_state_collection_commands`, `intent_verification_requirements`, and `validation_rules`. Runtime/action tables such as `router_network_states` and `audit_logs` carry router-specific relationships.

## Identifier Types

The main business object identifiers use UUID primary keys with `gen_random_uuid()` defaults: `network_policies.policy_id`, `configuration_templates.template_id`, `users.user_id`, `router_connections.router_id`, `validation_rules.validation_rule_id`, and `audit_logs.audit_log_id`.

Seeded templates, roles, and validation rules use stable fixed UUID values so repeated imports preserve the same identifiers.

Internal/support identifiers may stay `BIGSERIAL`: `router_network_states.state_id`, `router_state_collection_commands.command_id`, and `intent_verification_requirements.verification_id`. These are internal row identifiers and current relationships use stable business codes such as `policy_code`, `template_code`, `command_code`, and `rule_code`.

### network_policies

Reference table for policy logic. Policies describe what the system intends to do, including required intent fields, needed router state sections, pre-generation command codes, precheck extract targets, validation rule codes, conflict check type, recommended template, and base risk.

Policies should reference validation rule codes instead of duplicating full validation logic. The reusable rule definitions belong in `validation_rules`.

Risk metadata belongs in `network_policies.risk_factors`. It uses normalized groups for `connectivity`, `network_segmentation`, `access_control`, and `critical_management_access`.

### configuration_templates

Reference table for VyOS command patterns. Templates store command placeholders and repeatable command blocks only. They do not store SSH login metadata, real environment values, passwords, private keys, or secrets.

Configuration templates start only after the SSH session is already established. They contain generated VyOS configuration commands such as `configure`, `set interfaces ethernet eth1 address ...`, `commit`, `save`, and `exit`. SSH login is connection setup, not template rendering.

### router_network_states

Runtime table for actual gathered and extracted router state snapshots. This is the only table intended to store collected router state, including raw command outputs, extracted `interfaces_data`, `routing_data`, `vlans_data`, `access_control_data`, `nat_data`, `services_data`, `management_access_data`, `system_info`, and `parsed_network_objects`.

This table must stay empty after migration. It should only be filled later when the backend connects to VyOS and collects real state.

### router_state_collection_commands

Reference table for VyOS `show` commands used to collect router state. These commands are seeded now because they are static command definitions.

The same command catalog is used for baseline collection, pre-generation checks, and post-deployment verification. Runtime command output is stored in `router_network_states.raw_command_outputs`.

### intent_verification_requirements

Reference table describing what to check after deployment for each intent/template. `006_seed_intent_verification_requirements.sql` contains post-deployment verification metadata for all deployable configuration templates/policies. It maps templates to required state sections, verification command codes, rendered-parameter fields to compare, and success/failure conditions.

This table stores post-deployment verification requirements only. It does not store runtime verification results. Actual post-deployment raw outputs and AI-extracted state are stored in `router_network_states` with `collection_phase = 'post_deployment'`. Verification results will later be calculated by backend logic and may be logged only as high-level events in `audit_logs`.

### deletion/remove intent coverage

The seed files include the original 50 deployable configuration intents plus 50 supplemental object-level deletion counterparts. After importing `002_seed_configuration_templates.sql`, `003_seed_network_policies.sql`, and `006_seed_intent_verification_requirements.sql`, the backend AI catalog has 100 active intent types.

Deletion templates remove the full logical configuration object where applicable. For example, static route deletion removes `protocols static route {destination_cidr}`, VLAN subinterface deletion removes `interfaces ethernet {parent_interface} vif {vlan_id}`, firewall rule deletion removes the full firewall rule number, and NAT deletion removes the full NAT source rule.

Deletion validation rules check that the target object exists before deletion. Post-deployment verification requirements check that the object is absent after deployment.

Backend validation uses `network_policies.conflict_check_type` during pre-generation and `intent_verification_requirements.verification_logic_type` after deployment. Specific backend handlers are used when available. If a named logic type does not have a dedicated handler, the backend falls back to a generic rendered-parameter check:

- add/update intents should not already exist during pre-generation and should exist after deployment;
- delete/remove/disable intents should exist before deletion and should be absent after deployment;
- checks use AI-extracted state when available and raw VyOS command output as fallback evidence.

### validation_rules

Reference table for reusable validation definitions. These rules describe validation phases, severity, logic type, needed state sections, and parameters. Actual validation execution belongs to future backend logic.

The `connection_setup` validation rules require router connection metadata and SSH reachability before baseline collection, pre-generation state checking, pre-deployment checking, or post-deployment verification. Connection success or failure should not create a new runtime SSH-attempt table; it may later be logged only as high-level events in `audit_logs`.

### roles

Reference table for application roles. Seeded roles are `ADMIN` and `NETWORK_ENGINEER`.

### users

Application user table. No fake users are seeded. Passwords must be stored only as hashes.

### router_connections

Stores router SSH connection metadata such as `router_code`, `router_name`, `hostname`, `management_ip`, `vendor`, `router_model`, `connection_method`, `ssh_port`, `ssh_username`, `auth_method`, `credential_reference`, `credential_storage_type`, `administrative_status`, `connection_status`, and `last_connection_test`.

Do not store real router passwords or private keys here. `credential_reference` tells the backend which `.env` variable or secret-manager key to use. For the local prototype, the admin stores the real secret outside SQL in `.env`, for example `VYOS_ROUTER_01_PASSWORD=real_password_here`, and stores only `VYOS_ROUTER_01_PASSWORD` in `router_connections.credential_reference`.

Example local prototype metadata:

```text
router_code = VYOS-LAB-01
management_ip = 192.168.56.10
ssh_port = 22
ssh_username = vyos
auth_method = password
credential_reference = VYOS_ROUTER_01_PASSWORD
credential_storage_type = environment_reference
```

The equivalent SSH command is `ssh vyos@192.168.56.10`, where `vyos` comes from `router_connections.ssh_username`, `192.168.56.10` comes from `router_connections.management_ip`, and the password comes from `.env` using `credential_reference`.

Later backend logic should read the router connection row, get `management_ip`, `ssh_port`, and `ssh_username`, read `credential_reference`, resolve the real secret from `.env` or a secret manager, establish SSH, collect baseline state only after a successful connection, and stop before pre-generation checks if connection validation fails.

### audit_logs

Stores only high-level important events, such as `user_login`, `user_created`, `router_created`, `router_updated`, `router_state_collected`, `configuration_generated`, `deployment_approved`, `deployment_successful`, `deployment_failed`, `verification_passed`, and `verification_failed`.

No fake audit log rows are seeded.

## Data Rules

Do not insert fake runtime data, fake users, fake router states, fake audit logs, or real secrets. Static reference data may be seeded for roles, validation rules, router state collection commands, policy definitions, configuration templates, and verification requirements.
