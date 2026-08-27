-- Reference schema definition for the users table
CREATE TABLE users (
    id               SERIAL PRIMARY KEY,
    name             VARCHAR(100)        NOT NULL,
    email            VARCHAR(255) UNIQUE NOT NULL,
    hashed_password  VARCHAR(255)        NOT NULL,
    is_active        BOOLEAN             NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ         NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ
);
