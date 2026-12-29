# Builds and signing

Read this before you fill build settings or look into a build that stopped or is missing. The rules that hold for all work are in [AGENTS.md](../../AGENTS.md).

## Fill the build settings from the app folder

Registering (`go`, `start --register`, `update`) and every `go` fill the settings a local build needs when the project's own files settle them (`delivery/build_settings.py`: read-only, no build tool is run, nothing already set is replaced).

- Xcode: the project or workspace, the scheme that archives the target with the registered Bundle ID, the team, the output places in Launch Tower's storage folder, and an ExportOptions.plist for automatic signing. A project with manual signing needs its own ExportOptions.plist.
- A project that names no team takes it from the registered Apple apps when they agree, or else from the one team this Mac has an Apple Distribution certificate for (only the names of the identities are read). The archive is then given `DEVELOPMENT_TEAM`; the project file is not changed. Two teams are left open.
- An export that stops at store signing says what is missing (distribution profiles, the Mac installer certificate, an expired Apple sign-in in Xcode) and moves to the person's part of `go`. Creating a Bundle ID, a profile or a certificate is the person's decision.
- Gradle: the application module's `bundleRelease` task and where its AAB is written. Product flavors are never guessed.
- A new app also takes the account values and the bundletool path from the registered apps of the same store, when those agree.
- `build-settings <app>` shows what was filled, from which file, and what is still `open`. Settle an open one with `--values-json` (`project`, `workspace`, `scheme`, `export_options`, `gradle_task`), and IDs with `store-ids`.
- The upload certificate is never taken over by itself. `build-settings <app> --certificate-of <signed AAB>` prints its SHA-256 and saves nothing. Show it to the person, and save it with `store-ids` only after they say it is their upload key.

## When a local build stops

`build`, `resume --run --build-missing` and the Mac app say why, whether waiting helps, and the next step (`delivery/builds.py` `BuildStopped`). Read that before rerunning anything by hand.

- Before starting: a tool the profile names that is not there (`build_command`, `preflight`, `java_home`, `bundletool`), memory pressure above normal, or another running build. `resume` and `preflight` show the same while a build is still needed, and `doctor <ID>` lists the missing tools. Never stop another process. Fetching an SDK or a tool is a download: ask the person first.
- A command that failed: the cause is reported as unknown, not guessed. The one exception is a 1Password sign-in failure: when the command goes through 1Password (an `op` or `1password` part) and prints `AUTH_CHECK_FAILED` or the CLI's "not signed in" wording, the message says 1Password needs unlocking or signing in, that waiting does not help, and to run the build again after signing in. The end of its output is in the message and the whole output of the build and pre-build check is in `<workspace>/logs/<app>/<platform>-<version>-<build>-<track>/`, the last five attempts, readable by the owner only.
- Signing values are masked before anything is written (`delivery/buildlog.py`: secret-looking environment variables, `key.properties` / `signing.properties` values up to six folders below the app folder and their URL and Base64 forms, password, pass phrase, token and key patterns with an unquoted value masked to the end of its line, Kotlin `?:` fallbacks after a secret-looking name, addresses). A password of two or three characters is masked only where it stands as a word of its own, and a one-character value or a short number is not masked. Masking is by known value and shape, so do not paste a log anywhere without reading it.

## Say when the build is gone but was uploaded

When the signed build (AAB/IPA) is not on this machine but the ledger holds a record that the same build reached a store (a store reading of that build, an upload request, or a recorded publication), the `artifact` check is `no_local_copy` ("控えなし"), not `blocked` or `pending`. It carries the record it relies on, is shown as a decision (it does not stop `resume`), and the packet says it. Without an upload record a missing build is still `blocked` or `pending`. A resubmission still needs a build with the same signature.

## Updating build inputs and checking the export

- A sparse `release` file for the same registered version keeps omitted paths (artifact, artifact_pattern, metadata, pack). An explicit JSON null clears a path. Read paths.kept and paths.cleared. A custom Flutter command needs its actual output location before the build.
- Use `build <ID> --wait <minutes>` (0–120, default 0). The Mac app offers the same setting. During a standalone build, update-record for independent items can proceed. A second build or a change to the release must wait. An explicit error from the tool appears after masking, even if cleanup fills the tail.
- The iOS export or archive must retain the permissions of the matching Release target. Inspect the app and its embedded extensions. Ambiguous projects, unresolved declarations or unreadable signatures need investigation. Check the profile and export again after fixing them. The upload plan makes an exception for “private” in the name only for the registered, verified export, never for a link to a key.
