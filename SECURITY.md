# Security and privacy boundary

This offline component reads a fixed public research pack. The only caller fields in the dictionary interface are a question and an optional Boolean technical flag. The lookup provides no personal memory, raw database operations, network access, arbitrary commands, file selection or learning endpoint. It returns prepared text. A host still needs to escape output for its rendering context.

No adapter authenticates users, validates payment, routes a reply or enforces tenant separation on the host. Never infer a trusted identity from message text. Keep the recipient and authorisation state in the host. Do not expose a shell, unrestricted Python execution or deployment credentials to an agent. Avoid personal details in command lines, which may enter shell history.

Incoming questions and web results never update the pack. Accept proposed additions only through human review of public source links and original summaries. Keep raw articles, identities and sensitive submissions out of issues, logs and Git. Private review tools are operator commands and must never be registered as public agent actions.

Treat evidence checks, isolation testing and permission to operate a public service as separate decisions. For a suspected disclosure, [report privately to the maintainers](https://github.com/ELARA-Longevity/ELARA/security/advisories/new) without including sensitive records in a public report.

## Host integration example

[ResearchHost](boundary.py) binds a single in-process grant to an environment, authenticated principal, conversation and transport. Only trusted host code should construct a scope or issue a grant. A request consumes the grant at admission, including a mismatched attempt. Revocation covers unused grants. The host must still check the destination and authorisation before delivery, including after changes during processing. Expiry uses a monotonic clock. Pending grants are bounded and contain scope identifiers, never message bodies.

This example cannot defend against a caller with Python execution in the same interpreter. It has no persistent tenant store, account authentication, private memory, production delivery or user learning. Keep operator tools in a separate process with separate filesystem permissions. Never give a model credentials or a choice of local input paths. Only the reviewed public snapshot is available to the answering code. See [operator checks](REPRODUCE.md).
