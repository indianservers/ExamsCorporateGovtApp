# Security assumptions and controls

TLS termination and trusted proxy configuration are deployment responsibilities. JWTs are short-lived; refresh tokens rotate and are revocable. Passwords use Argon2. Every protected API uses role and object ownership checks. Attempt tokens are independently hashed and device-bound. Server time, immutable versions, and stored answer snapshots control evaluation.

Never log credentials, JWTs, answer keys, evaluation snapshots, or personal identification numbers. Rotate secrets after suspected exposure. Browser tokens are currently bearer tokens rather than HttpOnly cookies, so CSRF is not applicable; XSS prevention and CSP remain critical. Security events are indicators, not proof of misconduct.
