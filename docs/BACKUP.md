# Backup and disaster recovery

Run `scripts/backup-mysql.sh` at least daily and before migrations. Retain daily backups for 30 days and monthly backups per policy. Encrypt backups with the organisation KMS and replicate off-site. Enable MySQL binary logs for point-in-time recovery. Back up the media volume separately with versioning; back up secret-manager configuration metadata, never plaintext secrets.

Quarterly, restore into an isolated environment with `CONFIRM_RESTORE=RESTORE_<database> scripts/restore-mysql.sh <file>`, run migrations, compare row counts/checksums, and complete Admin/Student smoke flows. Record recovery time and recovery point achieved.
