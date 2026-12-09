Here is my review of the plugin.

## Blocking

1. **Restored tabs count as visits.** On a cold start, every restored tab records a visit.
   - Evidence: `main.ts` registers on `file-open`.
2. Pick up fails in reading view.
4. The settings folder change is not atomic.

## Suggestions

- Rename `applyScroll` for clarity.
- I could not open styles.css, so I did not check the CSS.

Overall a solid plugin.
