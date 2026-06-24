-- PostgreSQL migration for router state collection and post-deployment verification.
-- This file creates structure only. It does not insert fake router state or operational data.

CREATE TABLE IF NOT EXISTS router_network_states (
    state_id BIGSERIAL PRIMARY KEY,
    router_id UUID NOT NULL,
    collection_phase VARCHAR(40) NOT NULL CHECK (collection_phase IN (
        'baseline',
        'pre_generation',
        'pre_deployment',
        'post_deployment',
        'manual_refresh'
    )),
    related_intent_type VARCHAR(120) NULL,
    related_policy_code VARCHAR(120) NULL,
    related_template_code VARCHAR(120) NULL,
    related_deployment_id UUID NULL,
    collection_status VARCHAR(30) NOT NULL CHECK (collection_status IN (
        'successful',
        'failed',
        'partial'
    )),
    router_reachable BOOLEAN NOT NULL DEFAULT FALSE,
    router_status VARCHAR(80),
    raw_command_outputs JSONB NOT NULL DEFAULT '{}'::jsonb,
    raw_running_config TEXT,
    raw_config_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    interfaces_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    routing_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    vlans_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    access_control_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    nat_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    services_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    management_access_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    system_info JSONB NOT NULL DEFAULT '{}'::jsonb,
    parsed_network_objects JSONB NOT NULL DEFAULT '{}'::jsonb,
    verification_focus JSONB NOT NULL DEFAULT '{}'::jsonb,
    state_summary TEXT,
    ai_extraction_status VARCHAR(40),
    ai_extraction_notes TEXT,
    collected_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE router_network_states
    ALTER COLUMN router_id DROP DEFAULT;

ALTER TABLE router_network_states
    ALTER COLUMN router_id SET NOT NULL;

CREATE TABLE IF NOT EXISTS router_state_collection_commands (
    command_id BIGSERIAL PRIMARY KEY,
    command_code VARCHAR(120) NOT NULL UNIQUE,
    command_text TEXT NOT NULL,
    command_purpose TEXT,
    collection_phase VARCHAR(40) NOT NULL CHECK (collection_phase IN (
        'general',
        'pre_generation',
        'post_deployment',
        'verification_specific'
    )),
    configuration_domain VARCHAR(80) CHECK (
        configuration_domain IS NULL OR configuration_domain IN (
            'connectivity',
            'network_segmentation',
            'access_control',
            'general'
        )
    ),
    intent_type VARCHAR(120),
    output_section VARCHAR(80) NOT NULL,
    data_to_extract JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_general BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS intent_verification_requirements (
    verification_id BIGSERIAL PRIMARY KEY,
    intent_type VARCHAR(120) NOT NULL,
    configuration_domain VARCHAR(80) NOT NULL CHECK (configuration_domain IN (
        'connectivity',
        'network_segmentation',
        'access_control'
    )),
    template_code VARCHAR(120) NOT NULL,
    required_state_sections JSONB NOT NULL DEFAULT '[]'::jsonb,
    verification_command_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    expected_values_source JSONB NOT NULL DEFAULT '{}'::jsonb,
    verification_logic_type VARCHAR(160) NOT NULL,
    success_condition TEXT NOT NULL,
    failure_condition TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_intent_verification_requirements_template UNIQUE (intent_type, template_code)
);

CREATE INDEX IF NOT EXISTS idx_router_network_states_phase_collected
    ON router_network_states (collection_phase, collected_at DESC);

CREATE INDEX IF NOT EXISTS idx_router_network_states_intent_template
    ON router_network_states (related_intent_type, related_template_code);

CREATE INDEX IF NOT EXISTS idx_router_state_collection_commands_phase_domain
    ON router_state_collection_commands (collection_phase, configuration_domain);

CREATE INDEX IF NOT EXISTS idx_intent_verification_requirements_intent_template
    ON intent_verification_requirements (intent_type, template_code);

CREATE INDEX IF NOT EXISTS idx_router_network_states_interfaces_gin
    ON router_network_states USING GIN (interfaces_data);

CREATE INDEX IF NOT EXISTS idx_router_network_states_routing_gin
    ON router_network_states USING GIN (routing_data);

CREATE INDEX IF NOT EXISTS idx_router_network_states_access_control_gin
    ON router_network_states USING GIN (access_control_data);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_router_network_states_policy'
          AND conrelid = 'router_network_states'::regclass
    ) THEN
        ALTER TABLE router_network_states
            ADD CONSTRAINT fk_router_network_states_policy
            FOREIGN KEY (related_policy_code)
            REFERENCES network_policies(policy_code);
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_router_network_states_template'
          AND conrelid = 'router_network_states'::regclass
    ) THEN
        ALTER TABLE router_network_states
            ADD CONSTRAINT fk_router_network_states_template
            FOREIGN KEY (related_template_code)
            REFERENCES configuration_templates(template_code);
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_intent_verification_template'
          AND conrelid = 'intent_verification_requirements'::regclass
    ) THEN
        ALTER TABLE intent_verification_requirements
            ADD CONSTRAINT fk_intent_verification_template
            FOREIGN KEY (template_code)
            REFERENCES configuration_templates(template_code);
    END IF;

    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_intent_verification_policy'
          AND conrelid = 'intent_verification_requirements'::regclass
    ) THEN
        ALTER TABLE intent_verification_requirements
            ADD CONSTRAINT fk_intent_verification_policy
            FOREIGN KEY (configuration_domain, intent_type)
            REFERENCES network_policies(configuration_domain, intent_type);
    END IF;
END $$;
