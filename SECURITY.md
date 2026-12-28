# Security

Please report vulnerabilities privately through [GitHub's advisory form](https://github.com/AbdelStark/guardtax/security/advisories/new), not in a public issue. Only the latest version receives fixes.

## What counts

GuardTax processes text from models and guardrails that you may not trust. A response that does any of the following is a vulnerability:

- runs code, reads or writes files, or makes requests on the evaluator's machine
- hangs or crashes a run
- changes the grade of a different response

API keys are read from the environment and sent only to the configured server. They are never written to results, manifests or reports, and redirects are not followed. A path that leaks one is a vulnerability too.

Wrong grades for a single response are ordinary bugs. Please use the [grading issue form](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml).

## Results files

Results contain full model responses. Read them before you publish them.
