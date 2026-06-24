-- PostgreSQL migration for policy/template reference data.
-- Runtime router state, audit, approval, deployment, and verification rows are intentionally not created or seeded here.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS configuration_templates (
    template_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    template_code VARCHAR(120) NOT NULL UNIQUE,
    template_name VARCHAR(255) NOT NULL,
    vendor VARCHAR(80) NOT NULL,
    configuration_domain VARCHAR(80) NOT NULL,
    intent_type VARCHAR(120) NOT NULL,
    template_description TEXT,
    required_parameters JSONB NOT NULL DEFAULT '[]'::jsonb,
    optional_parameters JSONB NOT NULL DEFAULT '[]'::jsonb,
    template_content JSONB NOT NULL DEFAULT '[]'::jsonb,
    repeatable_blocks JSONB NOT NULL DEFAULT '[]'::jsonb,
    post_generation_checks JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS network_policies (
    policy_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    policy_code VARCHAR(120) NOT NULL UNIQUE,
    policy_name VARCHAR(255) NOT NULL,
    configuration_domain VARCHAR(80) NOT NULL,
    intent_type VARCHAR(120) NOT NULL,
    policy_description TEXT,
    required_intent_fields JSONB NOT NULL DEFAULT '[]'::jsonb,
    optional_intent_fields JSONB NOT NULL DEFAULT '[]'::jsonb,
    state_sections_needed JSONB NOT NULL DEFAULT '[]'::jsonb,
    precheck_command_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    precheck_extract_targets JSONB NOT NULL DEFAULT '{}'::jsonb,
    validation_rule_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    conflict_check_type VARCHAR(160),
    recommended_template_code VARCHAR(120) NOT NULL REFERENCES configuration_templates(template_code),
    risk_base_level VARCHAR(20) NOT NULL DEFAULT 'low' CHECK (risk_base_level IN ('low', 'medium', 'high', 'critical')),
    risk_factors JSONB NOT NULL DEFAULT '{}'::jsonb,
    clarification_strategy JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_network_policies_domain_intent ON network_policies (configuration_domain, intent_type);
CREATE INDEX IF NOT EXISTS idx_configuration_templates_vendor_domain_intent ON configuration_templates (vendor, configuration_domain, intent_type);
CREATE INDEX IF NOT EXISTS idx_network_policies_required_fields_gin ON network_policies USING GIN (required_intent_fields);
CREATE INDEX IF NOT EXISTS idx_network_policies_precheck_command_codes_gin ON network_policies USING GIN (precheck_command_codes);
CREATE INDEX IF NOT EXISTS idx_network_policies_precheck_extract_targets_gin ON network_policies USING GIN (precheck_extract_targets);
CREATE INDEX IF NOT EXISTS idx_network_policies_validation_rule_codes_gin ON network_policies USING GIN (validation_rule_codes);
CREATE INDEX IF NOT EXISTS idx_configuration_templates_required_parameters_gin ON configuration_templates USING GIN (required_parameters);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'uq_network_policies_domain_intent'
          AND conrelid = 'network_policies'::regclass
    ) THEN
        ALTER TABLE network_policies
            ADD CONSTRAINT uq_network_policies_domain_intent
            UNIQUE (configuration_domain, intent_type);
    END IF;
END $$;

CREATE OR REPLACE FUNCTION set_updated_at_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_network_policies_updated_at ON network_policies;
CREATE TRIGGER trg_network_policies_updated_at
BEFORE UPDATE ON network_policies
FOR EACH ROW
EXECUTE FUNCTION set_updated_at_timestamp();

DROP TRIGGER IF EXISTS trg_configuration_templates_updated_at ON configuration_templates;
CREATE TRIGGER trg_configuration_templates_updated_at
BEFORE UPDATE ON configuration_templates
FOR EACH ROW
EXECUTE FUNCTION set_updated_at_timestamp();
