---
description: Guide me through the first AWS deploy, step by step
---

Guide me through the first deploy. Explain each step in one or two sentences before doing it,
and stop if one fails.

1. Run the tests and linters.
2. Run the pipeline locally for two recent days, so that the real API is checked first.
3. Check credentials with `aws sts get-caller-identity`. If that fails, explain how to set them
   up. Never ask me to paste a key here.
4. Ask for my alert email and region, list what will be created, and wait for my yes.
5. Run `scripts/deploy.py` with that region.
6. Remind me to confirm the AWS subscription email.
7. Load this year's complete months into the data bucket.
8. Invoke the Lambda function once with an empty event and check its result and logs.
9. Run each file in `sql/` in the `quakelake` Athena workgroup and explain the results. Fix any
   query that Athena rejects.
10. Run the benchmark with the same region, then add the measured result to the README.
