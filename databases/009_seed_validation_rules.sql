-- Static validation rule reference data.
-- These are definitions only; validation execution belongs to future backend logic.

INSERT INTO validation_rules (
    validation_rule_id,
    rule_code,
    rule_name,
    rule_description,
    validation_phase,
    configuration_domain,
    intent_type,
    severity,
    rule_logic_type,
    required_state_sections,
    rule_parameters,
    is_active,
    created_at
)
VALUES
('bba6af2f-287a-471b-8665-9b41881057df', 'VR-TEMPLATE-NO-UNRESOLVED-PLACEHOLDERS', 'Template has no unresolved placeholders', 'Checks that generated VyOS commands do not contain unresolved placeholder tokens before approval or deployment.', 'post_generation', 'general', NULL, 'high', 'template_placeholder_scan', '[]'::jsonb, '{"placeholder_pattern":"{...}"}'::jsonb, TRUE, '2026-06-01 16:03:00+03'::timestamptz),
('9f9cc264-4f81-4b31-80f9-1cfe1e737b3f', 'VR-REQUIRED-PARAMETERS-PRESENT', 'Required parameters are present', 'Checks that all parameters required by the selected policy and template are available before command generation.', 'pre_generation', 'general', NULL, 'high', 'required_parameter_check', '[]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:03:37+03'::timestamptz),
('458c719a-ae5c-4f82-81dd-e6c070d6f62e', 'VR-STATIC-ROUTE-NOT-DUPLICATE', 'Static route is not duplicate', 'Checks that the requested static route is not already configured with the same destination and next hop.', 'pre_deployment', 'connectivity', 'add_static_route', 'medium', 'static_route_duplicate_check', '["routing_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:04:14+03'::timestamptz),
('bfed4ec6-c1d9-407b-b248-24923dbc3212', 'VR-STATIC-ROUTE-NOT-CONFLICTING', 'Static route does not conflict', 'Checks that the requested static route destination is not already configured with a different next hop.', 'pre_deployment', 'connectivity', 'add_static_route', 'high', 'static_route_conflict_check', '["routing_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:04:51+03'::timestamptz),
('d7c5aa7f-5c3c-430b-977b-00e1d4eb0881', 'VR-VLAN-NOT-DUPLICATE', 'VLAN is not duplicate', 'Checks that the requested VLAN ID does not already exist on the selected parent interface.', 'pre_deployment', 'network_segmentation', 'create_vlan_subinterface', 'medium', 'vlan_duplicate_check', '["vlans_data","interfaces_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:05:28+03'::timestamptz),
('b8d84a57-7de7-4c7b-9be7-4f3c64b23ad9', 'VR-SUBNET-NOT-OVERLAPPING', 'Subnet is not overlapping', 'Checks that a requested interface, VLAN, DHCP, or segment subnet does not overlap with existing configured networks.', 'pre_deployment', 'general', NULL, 'high', 'subnet_overlap_check', '["interfaces_data","routing_data","vlans_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:06:05+03'::timestamptz),
('37da0db5-00d4-4394-9cc3-4e5f3c00bc23', 'VR-SSH-MANAGEMENT-NOT-LOCKED', 'SSH management is not locked out', 'Checks that management access remains possible when changing SSH service settings or input firewall defaults.', 'pre_deployment', 'access_control', NULL, 'critical', 'ssh_lockout_check', '["management_access_data","access_control_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:06:42+03'::timestamptz),
('24858529-cfaf-4a82-8ddf-f76c3ca05479', 'VR-NAT-RULE-ID-NOT-DUPLICATE', 'NAT rule ID is not duplicate', 'Checks that the requested NAT source rule ID is not already in use.', 'pre_deployment', 'connectivity', 'add_source_nat_masquerade', 'medium', 'nat_rule_id_duplicate_check', '["nat_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:07:19+03'::timestamptz),
('b23e605f-3a03-4ddf-89a1-0704f72f7c07', 'VR-FIREWALL-RULE-NUMBER-NOT-DUPLICATE', 'Firewall rule number is not duplicate', 'Checks that the requested firewall rule number is not already used in the target firewall chain.', 'pre_deployment', 'access_control', NULL, 'medium', 'firewall_rule_number_duplicate_check', '["access_control_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:07:56+03'::timestamptz),
('3b339a19-8add-47cf-ab85-100fac666794', 'VR-VENDOR-MATCHES-TEMPLATE', 'Vendor matches template', 'Checks that the selected router vendor matches the selected configuration template vendor.', 'pre_generation', 'general', NULL, 'high', 'vendor_template_match_check', '[]'::jsonb, '{"expected_vendor":"VyOS"}'::jsonb, TRUE, '2026-06-01 16:08:33+03'::timestamptz),
('e0e53634-2ed2-49c8-ad54-e0d823c203bb', 'VR-ROUTER-CONNECTION-CREDENTIALS-PRESENT', 'Router connection credentials are present', 'Before baseline collection, pre-generation state checking, pre-deployment checking, or post-deployment verification, checks that router SSH connection metadata exists and that a credential reference is configured. Connection cannot start because router SSH login data is incomplete.', 'connection_setup', 'general', NULL, 'HIGH', 'router_connection_credentials_present_check', '[]'::jsonb, '{"required_fields":["management_ip","ssh_port","ssh_username","credential_reference","auth_method"],"failure_condition":"Connection cannot start because router SSH login data is incomplete."}'::jsonb, TRUE, '2026-06-01 16:09:10+03'::timestamptz),
('4372be44-7bc9-4047-8075-98eb06c5cdde', 'VR-ROUTER-SSH-CONNECTION-REACHABLE', 'Router SSH connection is reachable', 'Backend must confirm that SSH connection can be established before collecting baseline, pre-generation, or post-deployment router state.', 'connection_setup', 'general', NULL, 'HIGH', 'router_ssh_connection_reachable_check', '[]'::jsonb, '{"requires_successful_ssh_connection":true,"applies_before":["baseline_collection","pre_generation_collection","pre_deployment_checking","post_deployment_verification"],"audit_note":"Connection success or failure can later be logged as a high-level audit_logs event."}'::jsonb, TRUE, '2026-06-01 16:09:47+03'::timestamptz)
ON CONFLICT (rule_code) DO UPDATE SET
    rule_name = EXCLUDED.rule_name,
    rule_description = EXCLUDED.rule_description,
    validation_phase = EXCLUDED.validation_phase,
    configuration_domain = EXCLUDED.configuration_domain,
    intent_type = EXCLUDED.intent_type,
    severity = EXCLUDED.severity,
    rule_logic_type = EXCLUDED.rule_logic_type,
    required_state_sections = EXCLUDED.required_state_sections,
    rule_parameters = EXCLUDED.rule_parameters,
    is_active = EXCLUDED.is_active,
    updated_at = CURRENT_TIMESTAMP;

-- Object-deletion validation rules.
-- These rules make remove/delete intents check that the target object exists before deletion.
INSERT INTO validation_rules (
    rule_code,
    rule_name,
    rule_description,
    validation_phase,
    configuration_domain,
    intent_type,
    severity,
    rule_logic_type,
    required_state_sections,
    rule_parameters,
    is_active,
    created_at
)
VALUES
('VR-STATIC-ROUTE-EXISTS-BEFORE-DELETE', 'Static route exists before delete', 'Checks that the static route destination exists before deleting the whole route object.', 'pre_deployment', 'connectivity', NULL, 'HIGH', 'static_route_exists_before_delete', '["routing_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:11:00+03'::timestamptz),
('VR-VLAN-EXISTS-BEFORE-DELETE', 'VLAN exists before delete', 'Checks that the VLAN subinterface exists before deleting the whole VLAN subinterface object.', 'pre_deployment', 'network_segmentation', NULL, 'HIGH', 'vlan_exists_before_delete', '["vlans_data","interfaces_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:11:37+03'::timestamptz),
('VR-FIREWALL-RULE-EXISTS-BEFORE-DELETE', 'Firewall rule exists before delete', 'Checks that the firewall rule exists before deleting the whole firewall rule object.', 'pre_deployment', 'access_control', NULL, 'HIGH', 'firewall_rule_exists_before_delete', '["access_control_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:12:14+03'::timestamptz),
('VR-NAT-RULE-EXISTS-BEFORE-DELETE', 'NAT rule exists before delete', 'Checks that the NAT source rule exists before deleting the whole NAT rule object.', 'pre_deployment', 'connectivity', NULL, 'HIGH', 'nat_rule_exists_before_delete', '["nat_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:12:51+03'::timestamptz),
('VR-DHCP-OBJECT-EXISTS-BEFORE-DELETE', 'DHCP object exists before delete', 'Checks that the DHCP shared network or subnet exists before deleting the whole DHCP object created by the template.', 'pre_deployment', 'connectivity', NULL, 'HIGH', 'dhcp_object_exists_before_delete', '["services_data"]'::jsonb, '{}'::jsonb, TRUE, '2026-06-01 16:13:28+03'::timestamptz)
ON CONFLICT (rule_code) DO UPDATE SET
    rule_name = EXCLUDED.rule_name,
    rule_description = EXCLUDED.rule_description,
    validation_phase = EXCLUDED.validation_phase,
    configuration_domain = EXCLUDED.configuration_domain,
    intent_type = EXCLUDED.intent_type,
    severity = EXCLUDED.severity,
    rule_logic_type = EXCLUDED.rule_logic_type,
    required_state_sections = EXCLUDED.required_state_sections,
    rule_parameters = EXCLUDED.rule_parameters,
    is_active = EXCLUDED.is_active,
    updated_at = CURRENT_TIMESTAMP;
