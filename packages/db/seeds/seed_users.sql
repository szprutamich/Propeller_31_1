INSERT INTO users (name, email, hashed_password, is_active) VALUES
  ('Alice Admin',  'alice@example.com', '$2b$12$placeholder_hash_alice',  TRUE),
  ('Bob Builder',  'bob@example.com',   '$2b$12$placeholder_hash_bob',    TRUE),
  ('Carol Client', 'carol@example.com', '$2b$12$placeholder_hash_carol',  TRUE)
ON CONFLICT (email) DO NOTHING;
