-- PostgreSQL migration for simple core/support tables.
-- This file intentionally avoids process/workflow tables and does not insert runtime data.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS roles (
    role_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_code VARCHAR(50) UNIQUE NOT NULL,
    role_name VARCHAR(100) NOT NULL,
    role_description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS users (
    user_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username VARCHAR(100) UNIQUE NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name VARCHAR(255),
    role_id UUID REFERENCES roles(role_id),
    account_status VARCHAR(50) DEFAULT 'active',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS router_connections (
    router_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    router_code VARCHAR(100) UNIQUE NOT NULL,
    router_name VARCHAR(255) NOT NULL,
    hostname VARCHAR(255),
    management_ip INET NOT NULL,
    vendor VARCHAR(100) NOT NULL,
    router_model VARCHAR(100),
    connection_method VARCHAR(50) DEFAULT 'SSH',
    ssh_port INTEGER DEFAULT 22,
    ssh_username VARCHAR(100),
    auth_method VARCHAR(50) DEFAULT 'password',
    credential_reference VARCHAR(255),
    credential_storage_type VARCHAR(50) DEFAULT 'environment_reference',
    administrative_status VARCHAR(50) DEFAULT 'active',
    connection_status VARCHAR(50) DEFAULT 'unknown',
    last_connection_test TIMESTAMPTZ NULL,
    created_by UUID REFERENCES users(user_id) NULL,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

ALTER TABLE router_connections
    ADD COLUMN IF NOT EXISTS auth_method VARCHAR(50) DEFAULT 'password';

ALTER TABLE router_connections
    ADD COLUMN IF NOT EXISTS credential_storage_type VARCHAR(50) DEFAULT 'environment_reference';

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_constraint
        WHERE conname = 'fk_router_network_states_router'
          AND conrelid = 'router_network_states'::regclass
    ) THEN
        ALTER TABLE router_network_states
            ADD CONSTRAINT fk_router_network_states_router
            FOREIGN KEY (router_id)
            REFERENCES router_connections(router_id);
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS validation_rules (
    validation_rule_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    rule_code VARCHAR(100) UNIQUE NOT NULL,
    rule_name VARCHAR(255) NOT NULL,
    rule_description TEXT,
    validation_phase VARCHAR(100),
    configuration_domain VARCHAR(100),
    intent_type VARCHAR(100) NULL,
    severity VARCHAR(50),
    rule_logic_type VARCHAR(100),
    required_state_sections JSONB DEFAULT '[]'::jsonb,
    rule_parameters JSONB DEFAULT '{}'::jsonb,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS audit_logs (
    audit_log_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(user_id) NULL,
    router_id UUID REFERENCES router_connections(router_id) NULL,
    event_type VARCHAR(100) NOT NULL,
    event_category VARCHAR(100),
    event_status VARCHAR(50),
    event_summary TEXT,
    event_details JSONB DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_users_role_id
    ON users(role_id);

CREATE INDEX IF NOT EXISTS idx_router_connections_created_by
    ON router_connections(created_by);

CREATE INDEX IF NOT EXISTS idx_validation_rules_phase_domain
    ON validation_rules(validation_phase, configuration_domain);

CREATE INDEX IF NOT EXISTS idx_audit_logs_user_created
    ON audit_logs(user_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_logs_router_created
    ON audit_logs(router_id, created_at DESC);
