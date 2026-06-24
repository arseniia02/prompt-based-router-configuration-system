-- Static VyOS state collection command catalog.
-- If a pipe/match command is not supported in a VyOS environment, the backend can collect
-- show configuration commands and extract the required section from the full raw configuration.

INSERT INTO router_state_collection_commands (
    command_code,
    command_text,
    command_purpose,
    collection_phase,
    configuration_domain,
    intent_type,
    output_section,
    data_to_extract,
    is_general,
    is_active
)
VALUES
('CMD-SHOW-CONFIGURATION-COMMANDS', 'show configuration commands', 'Main raw configuration source. Useful for comparing generated commands with existing configuration.', 'general', 'general', NULL, 'raw_running_config', '["full VyOS set/delete-style configuration","interface configuration","static routes","NAT rules","DHCP server config","firewall rules","SSH service","DNS/name-server"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-CONFIGURATION-JSON', 'show configuration json', 'Structured configuration source for AI extraction.', 'general', 'general', NULL, 'raw_config_json', '["structured VyOS configuration","interfaces","service settings","system settings","NAT configuration","firewall configuration"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-INTERFACES', 'show interfaces', 'Understand physical/logical interfaces and their addresses.', 'general', 'general', NULL, 'interfaces_data', '["interface names","IP addresses","status","descriptions if visible","MAC/hw-id if visible","management/LAN/WAN candidate interfaces"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-IP-ROUTE', 'show ip route', 'Used to check connectivity, route existence, duplicate routes, conflicting next hops.', 'general', 'connectivity', NULL, 'routing_data', '["connected routes","static routes","default route","destination CIDR","next hop","outgoing interface"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-FIREWALL', 'show firewall', 'Used for access-control state and post-deployment firewall verification.', 'general', 'access_control', NULL, 'access_control_data', '["firewall status","input/forward/output chains if visible","rules and counters if visible"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-NAT-SOURCE-RULES', 'show nat source rules', 'Used to check LAN/VLAN internet access through WAN.', 'general', 'connectivity', NULL, 'nat_data', '["source NAT rules","rule IDs","source networks","outbound interface","masquerade translation"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-VERSION', 'show version', 'Stores system context.', 'general', 'general', NULL, 'system_info', '["VyOS version","release train","architecture","system type","hardware/virtualization info"]'::jsonb, TRUE, TRUE),
('CMD-SHOW-SERVICE-SSH', 'show configuration commands | match "service ssh"', 'Used to check whether backend can manage the router remotely.', 'verification_specific', 'access_control', NULL, 'management_access_data', '["SSH enabled/disabled","SSH port"]'::jsonb, FALSE, TRUE),
('CMD-SHOW-DHCP-SERVER-CONFIG', 'show configuration commands | match "dhcp-server"', 'Used to verify DHCP server configuration.', 'verification_specific', 'connectivity', NULL, 'services_data', '["DHCP shared-network-name","subnet","subnet-id","default-router","name-server","DHCP ranges"]'::jsonb, FALSE, TRUE),
('CMD-SHOW-VLAN-CONFIG', 'show configuration commands | match "vif"', 'Used to verify VLAN/subinterface creation.', 'verification_specific', 'network_segmentation', NULL, 'vlans_data', '["parent interface","VLAN ID","VLAN gateway IP","VLAN description"]'::jsonb, FALSE, TRUE),
('CMD-SHOW-FIREWALL-IPV4-CONFIG', 'show configuration commands | match "firewall ipv4"', 'Used to verify access-control rules.', 'verification_specific', 'access_control', NULL, 'access_control_data', '["firewall chain type","rule number","action","source address","destination address","protocol","destination port","default action"]'::jsonb, FALSE, TRUE),
('CMD-SHOW-NAT-CONFIG', 'show configuration commands | match "nat source"', 'Used to verify source NAT/masquerade configuration.', 'verification_specific', 'connectivity', NULL, 'nat_data', '["NAT source rule ID","source address","outbound interface","translation address"]'::jsonb, FALSE, TRUE)
ON CONFLICT (command_code) DO UPDATE SET
    command_text = EXCLUDED.command_text,
    command_purpose = EXCLUDED.command_purpose,
    collection_phase = EXCLUDED.collection_phase,
    configuration_domain = EXCLUDED.configuration_domain,
    intent_type = EXCLUDED.intent_type,
    output_section = EXCLUDED.output_section,
    data_to_extract = EXCLUDED.data_to_extract,
    is_general = EXCLUDED.is_general,
    is_active = EXCLUDED.is_active;
