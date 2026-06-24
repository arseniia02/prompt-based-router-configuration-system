-- Static role reference data only.
-- No fake users are inserted by this seed file.

INSERT INTO roles (
    role_id,
    role_code,
    role_name,
    role_description,
    created_at
)
VALUES
('9db8ace6-dc5d-4a43-b3b0-d50d85222e55', 'ADMIN', 'Administrator', 'Full administrative access for managing users, routers, policies, templates, validation rules, and audit review.', '2026-06-01 16:01:00+03'::timestamptz),
('2ccf3239-1ab6-4ad3-8caa-e285670ea09c', 'NETWORK_ENGINEER', 'Network Engineer', 'Operational access for reviewing router state, generating configurations, approving safe changes, and checking verification results.', '2026-06-01 16:01:37+03'::timestamptz)
ON CONFLICT (role_code) DO UPDATE SET
    role_name = EXCLUDED.role_name,
    role_description = EXCLUDED.role_description;
