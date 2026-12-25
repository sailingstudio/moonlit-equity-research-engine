# Security and safe use

Moonlit is intended for a trusted, single-operator local environment. The
workbench and agent HTTP service are not authenticated public APIs. Bind them
to loopback and do not expose them through a public reverse proxy, tunnel or
shared network port. Keep provider access off unless independently authorized.
Persistent observation history is a separate opt-in.

Use generated inputs to reproduce problems. Do not include API credentials,
real provider records, exported evidence, personal watchlists or account
details in public issues or logs. For a suspected security vulnerability,
use the repository's private vulnerability reporting channel if available;
otherwise request a private reporting channel without disclosing the issue
publicly first. Include the affected version, minimal reproduction and
observed impact.

Dependency fixes and automated tests reduce known risks, but no source release
is a security certificate. Check applicable dependency advisories for the exact
versions installed on your platform. See [local setup](docs/COMMUNITY-QUICKSTART.md)
and [data rights and privacy](docs/DATA-RIGHTS.md).
