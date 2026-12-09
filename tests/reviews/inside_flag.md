### 1. Five wrong builds pass every test

The pull request admits these pass:
- X01: the check runs on an unlocked read.
- X02: a log line on every refusal.

### 2. The import guard can be bypassed

It misses `from pkg import api`.
