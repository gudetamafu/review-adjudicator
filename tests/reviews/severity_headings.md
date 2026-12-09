## Findings

### High - The cache never expires
* **The risk:** Stale prices are shown for a week.
* **Action:** Expire entries after an hour.

### Medium - Errors are swallowed
* **The risk:** A failed fetch looks like an empty result.
* **Action:** Raise on a failed fetch.

### Info - Minor notes
* **Retry count is undocumented:** The README never says it retries three times.
* **Log level in tests:** The tests run at debug level and flood the output.
