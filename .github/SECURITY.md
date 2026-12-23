# Security Policy

## What this repository is, and what it is not

Launch Tower is a set of tools that run on your own computer. There is no server, and nothing is sent to the maintainer.

- **The guard, the audits and the monitors** read a project and report findings. They ask for no credentials.
- **The delivery engine (`delivery/`) and the Mac app (`desktop/`)** keep a local ledger of your apps, releases and check results. On the operations you start, they talk to Apple, Google and the addresses in your listing, and send what the operation needs: the app's identifiers, credentials, builds and listing material.
- **Credentials** (store API keys, the Play service account, the reviewer's sign-in, contact details) are handed over at run time. They are not meant to be written to the ledger, a log, a report or the screen. Signing identities stay in your keychain.

What the Mac app stores and sends is in its [privacy policy](../docs/desktop-privacy.md).

That shapes what counts as a security issue here.

## Supported versions

The default branch is the only supported version. Fixes land on `main` and are not backported.

## Reporting a vulnerability

Report privately through GitHub's [Report a vulnerability](https://github.com/TaigaShinohara/LaunchTower/security/advisories/new) form. That opens a private advisory visible only to the maintainer.

Do not open a public issue for anything in the first list below.

Expect a first response within 7 days. If a fix is warranted, the advisory stays private until it lands, then it is published with credit unless you ask otherwise.

## Report privately

- Command injection or arbitrary code execution in any script under `scripts/` or `agent-os/hooks/`, for example a path or project name that reaches a shell unquoted
- Path traversal that lets an audited project write outside its own directory
- Any way a scanned project can make the guard exfiltrate data or reach the network unexpectedly
- A supply-chain problem in something the repository tells you to install or run
- Credentials or tokens committed anywhere in the tree or its history
- A credential, a reviewer's sign-in or contact details that is saved, logged, shown on screen, or sent anywhere other than the store it is for
- A store operation (upload, draft, submission, publication) that runs without the approval it asks for, or acts on another app
- A ledger, log or backup that another account on the same computer can read

## Open a normal public issue

- A wrong, stale, or missing guideline reference
- A rejection pattern that misfires or never fires
- A broken citation link
- A false positive or false negative from a monitor
- Anything about how a policy is worded or explained

Accuracy problems are the most valuable reports this project receives, and they belong in the open where others can see them.

## Running the tooling safely

The guard and the monitors read files, and the monitors make outbound requests to official Apple, Google, and EU sources. The delivery engine also signs in to the stores with the credentials you give it. Review any script before running it against a private codebase, as you would with any third-party tooling.

Reports produced in `--simulate` mode contain illustrative sample data, not live announcements. Never treat simulate output as a real requirement.
