## Blocking findings

**1. The close can pass while an endpoint creates a table.** The audit checks writes only.

**Patch to `test_query_endpoints_do_not_write`:** Capture the table list before and after.

**2. A query can write and still pass.** The probe ignores DDL.
