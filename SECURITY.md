# Security policy

Report vulnerabilities privately through GitHub's security advisory workflow.
Never include API keys or sensitive prompts in public issues.

MasterCraft's subprocess verifier is not a secure sandbox: it does not provide
container, VM, network, filesystem, or privilege isolation. Run only trusted code
locally; use dedicated isolation controls for untrusted generated code.

The proxy should be protected with `--auth-token` and placed behind appropriate
network controls before exposure outside localhost.
