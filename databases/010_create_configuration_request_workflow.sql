BEGIN;

ALTER TABLE users ADD COLUMN IF NOT EXISTS privilege_level SMALLINT NOT NULL DEFAULT 1
    CHECK (privilege_level BETWEEN 1 AND 3);

CREATE TABLE IF NOT EXISTS user_sessions (
    token_digest CHAR(64) PRIMARY KEY,
    user_id UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    expires_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_user_sessions_user ON user_sessions(user_id);

-- Remove the obsolete risk settings from earlier previews. Never cascade.
DROP TABLE IF EXISTS configuration_domain_risk;

CREATE TABLE IF NOT EXISTS configuration_requests (
    request_id UUID PRIMARY KEY,
    requester_id UUID NOT NULL REFERENCES users(user_id),
    router_id UUID NOT NULL REFERENCES router_connections(router_id),
    original_request TEXT NOT NULL,
    configuration_domain VARCHAR(80),
    risk_level VARCHAR(8) NOT NULL CHECK (risk_level IN ('low','medium','high','critical')),
    validation_passed BOOLEAN NOT NULL,
    configuration_hash CHAR(64) NOT NULL,
    snapshot JSONB NOT NULL,
    explanation TEXT,
    privilege_at_submission SMALLINT NOT NULL CHECK (privilege_at_submission BETWEEN 1 AND 3),
    approval_status VARCHAR(24) NOT NULL DEFAULT 'draft'
        CHECK (approval_status IN ('draft','not_required','requires_approval','pending','approved','rejected','cancelled','blocked')),
    sending_status VARCHAR(16) NOT NULL DEFAULT 'not_sent'
        CHECK (sending_status IN ('not_sent','sending','successful','failed','unknown')),
    verification_status VARCHAR(32) NOT NULL DEFAULT 'not_started',
    authorized_at TIMESTAMPTZ,
    submitted_at TIMESTAMPTZ,
    decided_at TIMESTAMPTZ,
    sent_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE configuration_requests ADD COLUMN IF NOT EXISTS authorization_fingerprint CHAR(64);
CREATE INDEX IF NOT EXISTS idx_configuration_requests_owner ON configuration_requests(requester_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_configuration_requests_status ON configuration_requests(approval_status, created_at DESC);

CREATE TABLE IF NOT EXISTS configuration_approval_requests (
    request_id UUID PRIMARY KEY REFERENCES configuration_requests(request_id),
    administrator_id UUID NOT NULL REFERENCES users(user_id),
    configuration_hash CHAR(64) NOT NULL,
    engineer_comment TEXT,
    decision_comment TEXT,
    decided_by UUID REFERENCES users(user_id),
    requested_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_configuration_approvals_administrator ON configuration_approval_requests(administrator_id);

ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS request_id UUID REFERENCES configuration_requests(request_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_request ON audit_logs(request_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_category_status ON audit_logs(event_category,event_status,created_at DESC);

COMMIT;
