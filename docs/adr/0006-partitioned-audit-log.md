# The audit log is partitioned by UTC date and identity

Status: accepted

ADR 0004 chose "a single shared log captures every session", written to one file.
Windows use showed that a single ever-growing file in the working directory is hard
to use as a compliance and accountability record for a privileged account: there is
no way to review "what happened on date X" or to separate identities without parsing
every line.

Decision: the audit log is written under a base directory (`MSSQL_EXPLORER_AUDIT_DIR`,
default `audit_log`) as `<base>/<YYYY-MM-DD>/<identity>.jsonl`, one folder per UTC
day, one file per identity. The day folder is derived from each record's own UTC
timestamp, so a long-running daemon rolls into the next day's folder automatically.
The identity is sanitized for the filename (`[^A-Za-z0-9._-]` -> `_`); the raw identity
is still stored in the record body. This supersedes only the *placement* decision in
ADR 0004; the record shape and the single-source-of-truth intent are unchanged.

Out of scope: cryptographic tamper-evidence, automatic rotation/retention, and
per-session files. Append-only JSONL plus file permissions is the level appropriate to
a single-user bridge; the date-folder structure enables manual retention.

Consequences: a reviewer can open one day's folder and read one file per account.
Retention is a matter of archiving or deleting old day folders. Concurrent writers are
not a concern in practice: distinct identities write distinct files, and a single daemon
is the only writer for its identity.
