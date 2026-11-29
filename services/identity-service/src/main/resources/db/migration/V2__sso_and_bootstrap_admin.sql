-- Single sign-on accounts: bound to the identity provider's immutable subject.
ALTER TABLE users ADD COLUMN auth_provider VARCHAR(20) NOT NULL DEFAULT 'LOCAL';
ALTER TABLE users ADD COLUMN external_subject VARCHAR(255);
CREATE UNIQUE INDEX uq_users_tenant_provider_subject
    ON users (tenant_id, auth_provider, external_subject)
    WHERE external_subject IS NOT NULL;

-- Security fix: V1 seeds an 'admin' account whose password is published in a
-- comment in this repository. Disable it wherever that default password is still
-- in place, so no environment (including production) ships with a known login.
UPDATE users
   SET enabled = FALSE, updated_at = now()
 WHERE username = 'admin'
   AND password_hash = '$2b$10$iKzjnYwinMbS/tB4cP20ke.deXDrHColbdCQa2bxAvCf1Sthv4kTC';
