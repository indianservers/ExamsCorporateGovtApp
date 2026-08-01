# Production deployment

1. Provision HTTPS/DNS, MySQL 8.4, encrypted persistent volumes, and protected secrets.
2. Copy `.env.production.example` to the secret manager; never commit the populated file.
3. Build and scan all images through CI.
4. Take a verified backup, then run `scripts/deploy-production.sh`.
5. Verify `/api/v1/live`, `/api/v1/ready`, Admin login, Student login, and a non-production smoke exam.
6. Enable HSTS only after HTTPS is confirmed.

Rollback application images to the previous immutable tags. Database downgrades require an reviewed migration-specific plan; prefer forward fixes. Production deployment in GitHub Actions is protected and deliberately contains no provider credentials.
