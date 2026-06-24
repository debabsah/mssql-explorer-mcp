# Access control: deny-by-default registry, soft wall on integrated for v1

Status: accepted

Access to the estate is curated by a static registry (`instances.yaml`) that is **deny-by-default**: an Instance / Database / schema is reachable only if explicitly allowed, with object-level `deny` carve-outs for exceptions, system databases hidden, and stored-procedure `EXEC` denied by default. Enforcement has two layers, a **hard** layer (the connecting identity's actual SQL permissions, which cannot be bypassed by a bug or prompt injection) and a **soft** layer (the MCP's own config filtering, enforced in our code).

For v1 the MCP runs as **integrated**, which can read everything, so the wall is **soft only**, the config allowlist is policy, not a guarantee. The planned hard wall is a **dedicated read-only account** granted only blessed scopes. Until it lands, data that must never be readable is filtered, not technically guaranteed.

## Considered options

- **Allowlist vs denylist**, chose deny-by-default allowlist (allow by schema, object-level deny carve-outs) over discover-everything-with-a-denylist, because nothing should be exposed unless blessed; allowing at schema granularity keeps the config small.
- **Hard wall now (read-only account) vs soft wall on integrated**, chose integrated + soft wall for v1 to avoid blocking on IT provisioning, accepting that PII/sensitive-data denial is not guaranteed until the read-only account exists.

## Consequences

- v1's protection of sensitive data depends on correct registry config plus correct read-only-statement enforcement; a flaw could expose data integrated can see. This is an accepted, time-boxed risk pending the read-only account.
- The future read-only account must be granted read on blessed scopes plus `VIEW SERVER STATE`, `VIEW DATABASE STATE`, and `SHOWPLAN` so the lineage and tuning tools keep working.
