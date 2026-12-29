# Security

Report vulnerabilities privately through [GitHub security advisories](https://github.com/AbdelStark/guardtax/security/advisories/new).
Include the version, platform, impact and a minimal sanitized reproduction. Only the latest version receives fixes.
For an isolated wrong grade, use the [grading issue form](https://github.com/AbdelStark/guardtax/issues/new?template=grading.yml).

A response that runs code, accesses local files or services, disrupts another grade or prevents a run from completing
is a security issue. So is an unintended disclosure, an unsafe overwrite or evidence substitution.

## Trust boundaries

- Treat provider content as data. The grader parses bounded values without evaluating expressions. Never use a
  reply as a command, template, filename or executable notebook cell. Inspect exports as plain text before opening
  them in tools that evaluate formulas or render active markup.
- Use only trusted model and classifier endpoints. Export separate credentials and clear them when switching
  routes. The optional Anthropic SDK can discover local credentials. A model service sees the task and policy.
  A separate classifier can see the full reply. Custom Python adapters and Inspect plugins execute with your
  privileges. Review their code and logging independently.
- Built-in HTTP clients reject redirects and credentialed plaintext outside loopback. Diagnostics suppress suspect
  details. Credentials do not belong in model arguments, paths, policy files or task text. Filters can miss unusual
  secret formats. Review actual artifacts even after a clean scan.
- Before dispatch the runner and Inspect check selected tasks against configured environment keys. The runner
  also checks replies before sending them to an output classifier. Embedded matches require at least four
  characters to avoid rejecting ordinary text for short local keys. Transformed or split secrets can evade these
  checks. Use distinct high-entropy credentials and inspect custom inputs before collection.
- Keep the trusted workspace, `.env`, logs, private seeds and validation packets accessible only to authorized
  operators. Use a private local directory. Local advisory locks and file replacements do not protect against a
  malicious local writer or provide a transaction across files.

## Before publishing

Review transcripts, including replies a guardrail blocked after generation. Check provider and model identifiers,
metadata, the policy, model options, endpoint paths, task content and logs for personal or sensitive material.
Share only permitted data. Keep originals private and immutable. Document any redactions and the provenance of a
separate export. Checksums detect changes relative to a trusted record. They do not authenticate their author.

If a credential may have leaked, stop collection, restrict access to the files, revoke or rotate the credential
through the issuing service and review its activity. Notify the maintainer privately with sanitized details.
Removing a string from the current revision cannot invalidate older copies. See [recovery](docs/OPERATIONS.md).
