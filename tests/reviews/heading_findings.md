# Review of the export tool, v1.2

**Verdict: hold the release.** Two problems below.

### 1. The export drops the last row

**High confidence.** The loop stops one row early.

**Patch.** Change the bound:

```python
# 2. this comment is not a finding
for i in range(len(rows)):
    write(rows[i])
```

1. Run the export.
2. Count the rows.

### 2. Dates are written in local time

The spec asks for UTC.

## What I could not check

I did not have the test data, so I could not run the export.
