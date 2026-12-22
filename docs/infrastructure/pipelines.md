# Pipelines

What each GitHub Actions workflow in `.github/workflows/` does. How workflows are written is in [Pipelines](../conventions/pipeline.md).

## Workflows

| Workflow        | Runs on                                                                                 | Does                                                                                                                                   |
| --------------- | --------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `ci-core`       | every pull request and every push to `main`                                             | Lints, builds and tests the Odoo modules, then SonarQube Cloud.                                                                        |
| `ci-typecheck`  | every pull request and every push to `main`                                             | Runs `task typecheck` alone, as soon as the change is pushed.                                                                          |
| `ci-infra`      | every pull request                                                                      | Checks Terraform, Ansible, origin isolation, cluster manifests, ONLYOFFICE contracts and CloudBeaver when their paths change.          |
| `ci-tools`      | every pull request                                                                      | Runs the AI tooling tests, Ruff and the typecheck tooling tests when that tooling changes.                                             |
| `ci-sync-app`   | every pull request                                                                      | Checks the format, lints, tests and builds the sync app when it changes.                                                               |
| `ci-mobile-app` | every pull request, and every night for the Maestro flows                               | Type-checks, lints and tests the mobile app, and builds it for Android and iOS, when it changes.                                       |
| `cd-core`       | a push to `main` that changes `src/core` or the Dockerfile, and hourly in `window` mode | Publishes the image, releases it through Argo CD at once or in the maintenance window, and rolls back if it fails.                     |
| `cd-infra`      | a push to `main` that changes `infra/`                                                  | Runs `terraform apply`.                                                                                                                |
| `cd-ansible`    | a manual run on `main`                                                                  | Runs the Ansible playbooks against the nodes: `ping`, `inspect`, `check` or `apply`.                                                   |
| `cd-reset`      | a manual run on `main`                                                                  | Recreates the production database and installs it again with the demo data.                                                            |
| `cd-sync-app`   | a `filesync-v*` tag                                                                     | Builds the sync app's Windows, macOS and Linux packages and publishes them as a GitHub release.                                        |
| `cd-mobile-app` | a `mobile-v*` tag                                                                       | Builds the signed Android APK and code update of the mobile app, publishes them to the release bucket and the APK as a GitHub release. |
| `cd-cleanup`    | a closed pull request, merged or not, or a finished `cd-core`                           | Deletes the branch, artifacts and build caches of closed pull requests, and old images.                                                |

Every workflow can also be started by hand.

## ci-core

```mermaid
flowchart LR
    changes --> lint
    changes --> build --> runners["test (1/3), (2/3), (3/3), (install)"]
    build --> e2e["e2e (WF-01) to (WF-06)"]
    runners --> test --> sonarqube
    runners --> coverage --> sonarqube
    changes --> onlyoffice --> sonarqube
    build --> assistant
    changes --> assistant-content
```

- `changes` decides whether the pull request touches the core: `src/core` except Markdown, the Dockerfile, `pyrightconfig.json`, `tools/typecheck`, the dev and test taskfiles, `tools/scripts`, the Docker Compose file and the Garage setup of `tools/infrastructure/garage`, the lint action or the workflow. It also decides whether to scan: on core changes, runtime changes under the ONLYOFFICE deployment/monitor and verification tools, or changes to `tools/odoo-intelligence`, the AI taskfile or `ci-tools`.
- A push to `main` skips `lint`, which already passed on the pull request. When the merge changes anything SonarQube scans, it runs `build`, the test runners, `coverage` and `sonarqube`, so SonarQube Cloud analyses all of `main` with full coverage after each merge; otherwise it runs nothing. That analysis is the project's overall view: its issues, coverage and quality gate on `main`, against which pull requests are compared.
- A manual run ignores what `changes` decides and runs every job; `assistant-content`, which reads a pull request, passes at once.
- Three jobs lint a pull request side by side, so a cheap check fails without waiting for the type check: `openapi` runs `task test:openapi`, `odoo-lint` runs pylint-odoo in a virtual environment inside the Odoo image, and `typecheck` runs `task typecheck` and `task test:typecheck`. `lint` is the required check for them: it fails unless all three passed. CI and local lint both allow the absolute imports required by the Python conventions. `typecheck` waits for `build` and loads the image from the GitHub Actions build cache as `medilab-odoo:ci`, as the test runners do, so typing preparation does not build the image again. Typing preparation uses that image and an owned temporary PostgreSQL database. The Typecheck step allows Pyright a 6 GiB Node heap for the full module analysis. Pyright checks the files on up to four threads, one per CPU of the runner. Every type error or warning fails it; the original JSON and diagnostic counts are uploaded even after failure. See [Python](../conventions/python.md#type-checking).
- `task test:openapi` lints the OpenAPI document of the laboratory files API with `openapi-spec-validator`, then compares it with the document on `main` with oasdiff, in its image pinned by digest. A change that breaks the document, such as removing a field or a route, fails unless it gives the document a new `info.version`. The tests of the routes check their answers against the same document; see [Testing](../conventions/testing.md#odoo-module-tests).
- The test runners reach the laboratory files bucket of the Garage server that Docker Compose starts; `garage-setup` sets it up once per run, before the modules install. It also adds `laboratory-files-other`, which Odoo's key may not reach, and `laboratory-files-reconcile`, which only the reconciliation tests use and empty, since the shards share one server. Production has neither ([#202](https://github.com/SoltuneMontepre/medilab/issues/202)).
- `build` builds the production image into the GitHub Actions build cache and does not push it.
- Four test runners each build the image again from that cache and load it as `medilab-odoo:ci`, so the tests run on the image that ships, with its Python requirements. Each runs its own copy of the test database per shard, four shards at once, one per runner CPU, and uploads its raw coverage data as a `coverage-data-<n>` artifact. The runners skip when the change is not relevant.
  - `test (1/3)` to `test (3/3)` install every module except `sol_demo`, without coverage, and each run four of the twelve shards: `task test:core RUNNER=<n> RUNNERS=3 EXCLUDE=sol_demo INSTALL_COVERAGE=false`. No other module's tests use the demo data, and coverage makes the install about 60% slower.
  - `test (install)` installs every module with coverage and runs the `sol_demo` tests: `task test:core TEST_MODULES=sol_demo`. It records the code that only runs while the modules install and checks that the demo data loads, alongside the other runners.
- `test` is the required check for the tests: it fails unless every runner passed.
- The repository variable `CI_SLOW_JOBS` set to `off` skips the test runners and the `e2e` jobs; `test` then passes without them. Unset, or any other value, runs them.
- Six `e2e` jobs, `e2e (WF-01)` to `e2e (WF-06)`, run the browser tests of the main workflows when the change is relevant, never on a push to `main`, in parallel with the test runners. Each loads the image from the build cache, prepares its own demo application with `task test:e2e:app` and runs one group of specs with `task test:e2e SPEC=<specs>`: one workflow's `flows/wf-0n-*` specs; WF-02 also runs `flows/e2e-scenarios`, the people and approval chains spec of `flows/sf-08-laboratory-setup` and `features/mobile/scanning`, and WF-04 also runs `flows/wf-07-laboratory-files`. A failed job uploads the Cypress screenshots as `e2e-screenshots-<n>` and Odoo's log as `e2e-odoo-log-<n>`. The other browser specs run locally with `task test:e2e` ([Testing](../conventions/testing.md#browser-tests)).
- `assistant` runs `task assistant:check:install` on a pull request that changes `sol_laboratory`, `sol_commerce`, `sol_onboarding` or `sol_assistant`, the check's scripts, the assistant taskfile or the workflow: it loads the image as the test runners do, installs every module except `sol_demo` on a throwaway database without running their tests, and runs the assistant's [self-check](../specs/assistant.md#keeping-the-assistant-in-step) on it, which fails on any finding.
- `assistant-content` runs on a pull request that changes `docs/`: it fails when the pull request changes a document that the assistant's help topics or situations name in `sources` and none of those files, unless its description has a line `Assistant content: <why>` ([Assistant content](../conventions/documentation.md#assistant-content)).
- `coverage` combines the coverage data of the four runners with `task test:core:coverage` and uploads the report as the `coverage` artifact. Independent callback HTTP workers inherit their parent tracing settings and save parallel data for the combined Odoo report.
- `onlyoffice` runs `task test:onlyoffice:coverage` on core or runtime changes and publishes the runtime Python XML and signing-hook LCOV as `onlyoffice-coverage`. It starts after `changes`, in parallel with the Odoo build and tests, without waiting for the test runners or `coverage`. Its checkout fetches full history for the policy regression. `sonarqube` waits for both coverage jobs and fails if an applicable job did not succeed.
- `sonarqube` downloads the applicable coverage reports, installs Mobile dependencies with pinned Bun 1.4.4 and lifecycle scripts disabled so Expo tsconfig inheritance resolves, scans with SonarQube Cloud and waits for the quality gate. A failed gate, including on coverage, fails the pipeline. A pull request that changes only the AI tooling skips `lint`, `build`, the test runners and `coverage`; `sonarqube` then scans without a coverage report, which is enough because `tools/**` is excluded from coverage.
- A pull request from a fork cannot read secrets, so `sonarqube` fails on it with a message. Contributors push a branch to the repository instead.
- Static assets, the applications, the tests, the tools, module manifests and migration scripts are excluded from SonarQube coverage in `sonar-project.properties`, because no coverage report exists for them; Odoo reads manifests as data, and the tests install the modules fresh, so they never run the lines of either. SonarQube's coverage figure therefore does not include the typecheck scripts in `tools/typecheck`; `task test:typecheck` tests them in `lint`, and SonarQube still reports issues and security hotspots in `tools/`.

## ci-typecheck

Runs the same `task typecheck` as `ci-core`, in one job that starts at once instead of after `build`, and without the typecheck tooling tests, so the type check of a pull request reports on its own. `typecheck` is its check.

- It does the work when a typing input changes: Python, XML, CSV and JSON under `src/core`, the module list, the Python lock, `odoo.conf`, `pyrightconfig.json`, the Dockerfile, the dev taskfile, `tools/typecheck`, the demo bootstrap scripts or the workflow. Otherwise it passes at once.
- It loads the image from the GitHub Actions build cache, building what the cache lacks.
- It keeps the prepared typing registry in the GitHub Actions cache, keyed on the same inputs. A run with the same inputs, such as a rerun, skips the typing database; typing preparation checks the restored registry against its inputs and image and prepares it again when they differ.
- When the check fails, the Pyright report is uploaded.

## ci-tools

Checks the developer tooling. `tools` is its required check: it fails unless `ai`, both `typecheck` jobs and both `logging` jobs passed.

- The `ai` job detects whether the pull request touches `tools/odoo-intelligence`, the AI or dev taskfile, `infra/terraform.tf`, `odools.toml`, the coding client configs (`.mcp.json`, `.cursor/mcp.json`, `.codex/config.toml`, `.serena/project.yml`, `.claude/settings.json`) or the workflow. The dev taskfile and `infra/terraform.tf` hold the Odoo and Terraform pins that the tooling must match.
- It runs `task ai:test`: the unit tests, the client config checks and Ruff. It uses no secrets, database or Doppler.
- It does not install OdooLS, so the live OdooLS tests report skips and `task ai:verify` does not run; run both locally after `task ai:setup`.
- `typecheck (Linux)` and `typecheck (Windows)` run the addon link safety and Pyright report tests of `tools/typecheck`, only when it or the workflow changes. Windows uses real directory junctions to verify that cleanup preserves unmanaged links and target files.
- `logging (Linux)` and `logging (Windows)` run `task test:logging` and `task test:taskfiles` when the logging helpers, Task entrypoint, included taskfiles, module list, regression tests or their setup dependencies change. The module selection tests compile the real Task entrypoint and replace Python with a temporary probe for test environments, stopping before any container or database operation.

## ci-infra and cd-infra

- Both read the `dev` Doppler config through the `DOPPLER_TOKEN` Actions secret; see [Secrets](secrets.md).
- Both authenticate to HCP Terraform with the `TF_API_TOKEN` Actions secret.
- The `ansible` job of `ci-infra` runs `ansible-lint` with the `production` profile inside the Ansible image and the origin isolation script's syntax and regression tests, when `infra/ansible/`, `tools/ansible/`, the script or its tests change. It uses no secrets and never reaches a node.
- The `cluster` job renders the source of every Argo CD Application in `infra/cluster/applications/`, with the IngressRoutes in chart values, and runs the tests in `tools/infrastructure/cluster/`. `test_ingress_routes.py` checks that the routes sharing a host and entry point each set their `priority`, every route with a path outranks the catch-all of its host, and Odoo sends `/websocket` to its websocket port. `test_odoo_mail.py` checks that the `brevo` ExternalSecret reads its six keys, only the Odoo container gets it and optionally, and `odoo.conf` sends from the Brevo domain to Mailpit. It runs when `infra/cluster/` or the test changes, and uses no secrets.
- The `onlyoffice` job validates Kustomize candidates, core Kubernetes and pinned upstream CRD schemas, JWT/secret/network/storage contracts, native-worker policy drift, sender signing boundaries and the isolated Compose merge. It downloads checksum-verified validators and CRDs, uses no production credentials, and never reaches a cluster. The inherited Odoo Backup resource stays under its existing validation scope. These checks do not establish pinned-service or staging acceptance; see [ONLYOFFICE](onlyoffice.md).
- The `cloudbeaver` job runs CloudBeaver 26.2.2 and PostgreSQL 18.4 container regressions, then a disposable kind Kubernetes 1.36.4 cluster with Traefik 3.7.13, when manifests, helpers or tests change. It uses synthetic credentials, local volumes and an explicitly isolated context, with no production access or secrets. It checks bootstrap classification, concurrent writers, immediate process termination, original-password login, preserved subjects/settings/connections/credentials, JSON ambiguity and escaping, authenticated readiness, PVC retention, Pod replacement, EndpointSlices and actual Service/IngressRoute availability. The Kubernetes harness refuses any context, API address or node identity outside its named disposable cluster.
- `infrastructure` is the required check of `ci-infra`: it fails unless `terraform`, `ansible`, `cluster`, `onlyoffice` and `cloudbeaver` passed.

## cd-ansible

`cd-ansible` is the control node of [Provisioning](provisioning.md): it runs the same container and commands as the `task ansible:*` tasks.

- It starts only by hand, from the Actions page, with three inputs:
  - `action`: `ping` runs `ansible all -m ansible.builtin.ping --become`, `inspect` runs `inspect.yml`, `check` runs `site.yml --check --diff`, and `apply` runs `site.yml --diff`.
  - `limit`: the nodes or groups to run on, passed to `--limit`. Empty runs on every node.
  - `verbosity`: from 0 to 4, passed to Ansible as `-v` to `-vvvv`.
- It builds the Ansible image from `tools/ansible/ansible.dockerfile`, then runs it through `doppler run` with the `DOPPLER_INFRA_TOKEN` environment secret, a Doppler service token that reads only the `infra` config. Every value of `infra` is masked in the log before Ansible starts.
- The job runs in a GitHub environment that only `main` may deploy from, so a run from any other branch gets no secret and fails before it starts:

  | Environment     | Used by                    | Protection                                       |
  | --------------- | -------------------------- | ------------------------------------------------ |
  | `ansible`       | `ping`, `inspect`, `check` | `main` only                                      |
  | `ansible-apply` | `apply`                    | `main` only, and approval by a required reviewer |

- Terraform creates both environments, their branch policy, their reviewers from the `ansible_apply_reviewers` variable in `infra/`, and their `DOPPLER_INFRA_TOKEN` secret; change them there and apply, not in GitHub.
- No pull request trigger starts it, so a pull request never reaches the nodes or the `infra` secrets.
- The kubeconfig is never printed in its log; see [Provisioning a node](../workflows/provisioning-node.md).

## cd-reset

`cd-reset` drops the production database and installs it again, such as when the company was installed with a chart or currency that Odoo no longer lets change.

- It starts only by hand, from the Actions page, and does nothing unless its `confirm` input is `RESET`.
- It runs in the `database-reset` environment: `main` only, and approval by a reviewer from the `ansible_apply_reviewers` variable in `infra/`, which a repository admin may bypass. It builds the same Ansible image and reads the same `infra` config as `cd-ansible`, then runs `reset.yml` on a k3s server.
- The `reset` role (`infra/ansible/roles/reset/`) runs one task per step with periodic wait retries, streamed unbuffered to the Actions log, in order:
  1. Checks SSH reachability, then takes the `medilab-db-reset` on-demand backup of the `medilab-db` cluster, replacing the previous one, and waits until it completes.
  2. Drops the `medilab` database, closing Odoo's connections, and creates it again empty, owned by the `medilab` user.
  3. Has Argo CD sync the `odoo` application from `main`, so its upgrade Job installs every module and the demo data on the empty database, with the paid standard texts of the demo testing methods from their private store, and waits until the sync succeeds; see [Cluster](cluster.md#odoo).
  4. Restarts Odoo, so no worker keeps the registry of the dropped database.
  5. Fails unless the company's currency is VND and `sol_demo` is installed.
- Odoo answers with errors from the drop until the restart. Every session ends, and the `demo.<role>` users get the password `demo` again.
- The laboratory's PayOS channel keeps the payment links of the dropped database. The new database starts its order codes from its own creation time, above theirs; see [Setting up PayOS](../specs/payos.md#setting-up).
- The attachments of the dropped database stay in the filestore bucket until Odoo's autovacuum deletes them, since no attachment refers to them; see [Laboratory files](../specs/laboratory-files.md#filestore). Mailpit keeps its messages.

## ci-sync-app and cd-sync-app

The sync app is the Tauri desktop client in `src/applications/medilab-sync`.

When the Sync app, Mobile app, shared device OpenAPI document, application test tooling or workflow changes, its jobs run after `changes`:

```mermaid
flowchart LR
    changes --> lint
    changes --> compile["compile (Linux), (Windows), (macOS)"] --> build
    changes --> runners["test-runner: task test:apps"] --> test
```

`lint`, `build` and `test` are the required checks, the same names as in `ci-core`. When nothing relevant changed, they pass at once.

- `lint` runs `cargo fmt --check`, the frontend type check with `tsc`, and Clippy with warnings as errors.
- `compile` builds the frontend and then the app on Linux, Windows and macOS, so the code that compiles only on one platform, such as the keyring and autostart, is checked on each. macOS builds only when the Sync app or the workflow changes, since GitHub's macOS runners are often unavailable and the other changes, such as the OpenAPI document, reach every platform alike. The application test job also builds the frontend. `build` fails unless every `compile` passed.
- `test-runner` installs Bun, Rust, Task and Linux Tauri libraries, builds the frontend, verifies Cargo availability and runs `task test:apps` from the repository root. This includes Sync frontend tests, locked Rust tests and Mobile tests. `test` fails unless this job passes.
- The app embeds the built frontend when it compiles, so `lint` compiles against an empty stand-in `dist/index.html`; compilation and application tests use the built frontend.
- A release starts by pushing a tag `filesync-v<version>`, such as `filesync-v1.2.3`. `cd-sync-app` writes that version into `package.json`, `tauri.conf.json` and `Cargo.toml` for the build only, so the repository keeps its own versions.
- `package` builds on three runners at once: an NSIS installer on Windows, a DMG for Apple silicon on macOS, and deb and rpm packages on Linux. One failure stops the others. The packages get fixed names, `medilab-sync-windows-x64-setup.exe`, `medilab-sync-macos-arm64.dmg`, `medilab-sync-linux-amd64.deb` and `medilab-sync-linux-x86_64.rpm`, so Download Medilab Sync in MediLab links to the latest release's without knowing its version.
- `release` publishes the packages as a GitHub release for the tag, with notes generated from the merged pull requests. A version with a suffix, such as `1.2.3-rc.1`, is a pre-release, which MediLab does not offer for download.
- The packages serve every MediLab and have no address built in: the app takes it from Open in Medilab Sync. A build for one MediLab can still build its address in from the `MEDILAB_SYNC_ODOO_URL` Actions variable; a tag build fails when it is set and does not start with `https://`.
- A manual run builds the packages without releasing them, to check a build before tagging.
- The packages are not signed for automatic updates and are not uploaded to a bucket: the app checks the public Odoo updater, whose release catalog must be supplied only after artifact/signing-trust verification. See [Sync updates](../specs/sync-updates.md).

## ci-mobile-app

The mobile app is the Expo app in `src/applications/medilab-mobile`.

When the app or the workflow changes, its jobs run at once after `changes`:

```mermaid
flowchart LR
    changes --> lint
    changes --> compile["compile (Android), (iOS)"] --> build
    changes --> test
```

`lint`, `build` and `test` are the required checks, the same names as in `ci-core`. When nothing relevant changed, they pass at once.

- `lint` runs the type check with `tsc` and ESLint with Expo's rules.
- `compile` builds the development build of each platform, so a native dependency or a config plugin that breaks one platform fails here: it bundles the JavaScript with `expo export`, generates the native project with `expo prebuild`, then compiles it. Android builds a debug APK with Gradle and Java 17 on Ubuntu, for `arm64-v8a` only; iOS builds for the simulator with `xcodebuild` on `macos-26`, without signing. GitHub's macOS runners are often unavailable, so iOS builds natively only when its native project can change: `package.json`, `bun.lock`, `app.config.ts`, `eas.json`, `assets` or the workflow. Otherwise `compile (iOS)` only bundles the iOS JavaScript, on Ubuntu. `build` fails unless both passed.
- `test` runs the Jest tests.
- Each job sets up Node 24, which Expo needs, and Bun, which installs the dependencies.
- When any job fails, its last step cancels the whole run, as in `ci-core`.
- `maestro` runs only every night at 02:00 in Asia/Ho_Chi_Minh and when the workflow is started by hand, never on a pull request, so it is not a required check. It starts Odoo with the demo data with `task test:e2e:app`, builds the Android release build for `x86_64` with `MEDILAB_URL=http://localhost:8069`, signed with the debug keystore, and keeps it for seven days as the `medilab-mobile-release-x86_64` artifact, which installs on a local x86_64 emulator; it installs a Maestro release checked against its SHA-256, and runs the Maestro flows of `.maestro` on an Android 16 emulator, whose WebView runs the PDF viewer of MediLab, which reaches Odoo through `adb reverse`. A failed run uploads Maestro's output, the last screen and the emulator's log.

## cd-mobile-app

A release starts by pushing a tag `mobile-v<version>`, such as `mobile-v1.2.3`. The `release` job in the `mobile-release` environment, which only `mobile-v*` tags may use, builds both artifacts and publishes them to the `medilab-release` bucket, and builds an app bundle for Google Play; the `github-release` job then publishes the APK and the app bundle on GitHub:

```mermaid
flowchart LR
    keys[Doppler keys] --> fingerprint --> update["code update (expo export)"] --> apk["APK (Gradle, apksigner)"] --> aab["app bundle (Gradle, jarsigner)"] --> catalog --> upload["upload artifacts"] --> publish["publish catalog"]
```

- The version is the tag's, three numbers of at most three digits each, so Android's version code, `major × 1,000,000 + minor × 1,000 + patch`, always grows with it. A pre-release suffix is refused. `MEDILAB_MOBILE_VERSION` sets it in `app.config.ts` for the build only; the repository keeps its own version.
- The production MediLab address is built into the app from the `MEDILAB_MOBILE_URL` Actions variable, which Terraform sets to the `lims` host. The run fails when it is not set or does not start with `https://`.
- The job reads the `release` Doppler config through the `DOPPLER_RELEASE_TOKEN` secret of its environment and masks every value but the bucket's public address. The upload keystore, the update key and Firebase's `google-services.json` are written to files that only the runner's user reads, outside the repository, and deleted at the end; the passwords reach `apksigner` and `jarsigner` as environment variables of `doppler run`, never on a command line, so no key appears in the log.
- The runtime version, which names the native build a code update runs on, is the [fingerprint](https://docs.expo.dev/versions/latest/sdk/fingerprint/) of the Android project: the native dependencies and the Expo configuration, without the version. It changes only when a release needs a new APK. The step fails when the fingerprint did not read the Expo configuration.
- The app embeds a certificate of the update key, which `expo-updates` checks every code update against. The job makes it from the update key with `openssl`, valid ten years, for code signing, and builds it in with `MEDILAB_MOBILE_UPDATE_CERTIFICATE`; a phone checks only that the key is the same, so each release may carry a new certificate.
- The code update is the JavaScript and assets of `expo export`. `scripts/release` writes its manifest in version 1 of the Expo Updates protocol, naming each file by its SHA-256 and full HTTPS address, and signs it with RSA-SHA256 and the update key.
- The APK is built for `arm64-v8a` and `armeabi-v7a` phones and `x86_64` emulators, then `apksigner` replaces the debug signature with the upload key's. The APK keeps its native libraries uncompressed and an emulator loads only those of its own ABI, so an emulator needs `x86_64`.
- The app bundle, which Google Play takes in place of an APK, is the same build: Gradle's `bundleRelease` reuses the APK's compiled code, the debug signature is removed and `jarsigner` signs it with the upload key. It is not uploaded to the bucket; the release owner uploads it to a Google Play testing track.
- The catalog is read from the bucket and the new code and install releases are added to it before anything is uploaded, so a version that is already released fails without changing the bucket. Only the first release finds no catalog; any other read error stops the run.
- The artifacts go to `mobile/android/<version>/` in the bucket: `medilab-<version>.apk` and `update/`. The catalog, `mobile/catalog.json`, is published last, so it never names a file that is not there yet. Its format is in [Medilab Mobile](../specs/medilab-mobile.md#updates).
- The last step prints the APK's address in the log and the run's summary. An administrator sends it to staff for their first install; MediLab shows no download link.
- The job keeps the signed APK and app bundle as artifacts, and the `github-release` job, which alone may write to the repository, publishes both in the GitHub release `MediLab Mobile <version>` of the tag, with notes generated from the pull requests merged since the previous `mobile-v*` tag. The release is never marked latest, since MediLab links to the latest release for the Sync installers.
- A manual run must be started on a `mobile-v*` tag, such as to retry a failed release; on another reference it fails at its first step. A tag on a commit whose message has `[skip ci]`, such as a `[chore] Release` commit, starts no run, so it is started by hand on the tag.
- **Rolling back.** An administrator first stops the bad version in MediLab's settings, so no phone downloads it any more. Phones never launch an older code update than the one they run, so the release owner then tags the commit of the last good release with the next version, such as `mobile-v1.2.4` on the commit of `mobile-v1.2.2`, and the job publishes that code again as a newer release, which phones take at their next check.

## cd-core

```mermaid
flowchart LR
    push[Push to main] --> publish
    publish -- continuous mode --> release
    window[Maintenance window or manual run] -- window mode --> release
    release --> verify
    verify -- fails --> rollback
```

`cd-core` publishes an image for every change and releases it in one of two modes, chosen by the `RELEASE_MODE` Actions variable:

| Mode         | Releases                                                                                   |
| ------------ | ------------------------------------------------------------------------------------------ |
| `continuous` | Right after `publish`, on every push to `main` that changes the core. This is the default. |
| `window`     | Only inside the maintenance window, with every change merged since the previous release.   |

- `publish` runs on every push to `main` that changes the core. It builds and pushes the image, tagged with the commit SHA.
- In `window` mode, a `schedule` trigger starts `cd-core` every hour, and `release` runs only when the time in Asia/Ho_Chi_Minh is inside the window set by two Actions variables:
  - `RELEASE_DAYS`: the days of the week, such as `Mon-Sun` or `Sat,Sun`. Default `Mon-Sun`.
  - `RELEASE_HOURS`: the start and end hour, such as `23-5`, which crosses midnight. Default `23-5`.
- A manual run with the `release` input releases at once in either mode, such as for a hotfix.
- `release` takes the image of the newest of the last 50 commits on `main` that has one. When that is the image already released, or while a pull request labelled `release-blocked` is open, it stops. Otherwise it commits the SHA tag to `newTag` in `infra/cluster/odoo/kustomization.yaml` on `main`, titled `[chore] Release <short SHA>`. The logic is in `tools/scripts/cd_core_release.sh`.
- Argo CD syncs the release: a pre-sync hook takes an on-demand CloudNativePG backup, then the module upgrade Job runs, then the Odoo replicas roll out one at a time; see [Cluster](cluster.md#odoo).
- The Actions variables are set by Terraform from the `release` variable in `infra/`; change them there and apply, not in GitHub.
- `verify` reads the `odoo` application every 15 seconds, for up to 45 minutes, until it has synced a revision that contains the release commit and is healthy; `tools/scripts/cd_core_verify.sh`. 45 minutes covers the longest sync that can still succeed: the backup, the upgrade Job's `activeDeadlineSeconds` of 30 minutes and the rollout. It fails at once when that sync fails or the application is degraded. Argo CD does not retry a failed sync of `odoo`, so a failed release ends at once and its rollback takes effect; see [Cluster](cluster.md#layout). Because the rollout is rolling, the old replicas keep serving while it runs, so `/web/health` answers 200 even when the release fails; `verify` relies on Argo CD instead. Argo CD reports the release as failed when the upgrade Job fails, or as degraded when a new replica is not ready within the Deployment's `progressDeadlineSeconds` of 10 minutes.
- When Argo CD never starts syncing a revision that contains the release, because it is still syncing an older one, `verify` fails with `synced=false` and says which revision Argo CD is on. That release never ran, so it is not rolled back; the `odoo` application needs a look in Argo CD.
- `rollback` runs only when `verify` fails on the release's own sync:
  1. Commits one `[fix] Roll back release <short SHA>` commit to `main` that sets the image tag in `infra/cluster/` back to the previous release and reverts the commits of the release, which are the commits since the previous release that changed `src/core` or `tools/dockerfiles`: one in `continuous` mode and every such change in `window` mode, so `main` again matches what runs. Argo CD returns to the previous image. When the revert conflicts with a commit merged after the release, the commit only sets the tag back, and the draft pull request below is also labelled `release-blocked`, so `release` stops until it is merged or closed.
  2. Creates the branch `fix/redeploy-<short SHA>` from the new `main` and cherry-picks the commits of the release onto it, so the changes are kept.
  3. Opens a draft pull request from that branch, titled `[fix] Redeploy release <short SHA>`, assigned to the authors of the commits and labelled `failed-release`. Its body lists the commits, links the failed run, and holds the Argo CD status, the last 100 lines of the `odoo-upgrade` Job and the last 30 lines of the Odoo replicas, each line cut to 250 characters so that the body fits a pull request.
  4. Fails the run, so the failure shows on the release commit.
- The release and rollback commits on `main` carry `[skip ci]`, so they start no workflow and the rollback does not start `cd-core` again. The redeploy pull request's pipelines run as for any pull request.
- A rollback does not restore the database. When the upgrade Job failed, Odoo rolled back the module that failed, but it commits after each module it updates, so the modules updated before it keep their new schema and data. When the upgrade succeeded and the replicas then failed, the previous image runs on the newer schema; the pre-sync backup is there to restore by hand.
- `release` and `rollback` act as the release GitHub App, through a token that `actions/create-github-app-token` makes from the `RELEASE_APP_ID` and `RELEASE_APP_PRIVATE_KEY` Actions secrets. The app commits as its bot user, pushes to `main`, which the `main` ruleset lets it bypass, and opens the redeploy pull request. It is installed on this repository only, with Contents and Pull requests read and write.
- `verify` and `rollback` reach Argo CD at the `ARGOCD_SERVER` Actions variable and read it with `ARGOCD_AUTH_TOKEN`, a token of the `release` account, which can only read the `odoo` application and its logs. The argocd CLI they install matches the Argo CD version of the `argocd` role.
- A failed `publish` stops the run; a `schedule` run skips `publish` and only releases.

## Images

- `cd-core` publishes `ghcr.io/soltunemontepre/medilab`, tagged with the full commit SHA and `latest`, and releases it as described in [cd-core](#cd-core).
- Local, CI and production images build on the same Odoo, pinned by digest in `ODOO_IMAGE` of `tools/dockerfiles/prod.dockerfile`, and `lint` runs `odoo-lint` on that image. `ODOO_SOURCE_REVISION` in `tools/taskfiles/dev.taskfile.yml` is the commit of 20.0 that nightly is built from. Odoo is upgraded by changing `ODOO_IMAGE`, `ODOO_SOURCE_REVISION` and `odoo_revision` in `tools/odoo-intelligence/odoo_intelligence/release.json` together.
- Pull request images are never pushed to a registry.
- After every `cd-core` run, `cd-cleanup` keeps the five newest tagged images and the images of the current and previous release, and deletes the other images and every untagged image.

## Artifacts and caches

- Artifacts are kept for one day. Image builds do not upload build records.
- `cd-cleanup` deletes the artifacts of every branch that is not `main` or an open pull request, and the build caches of every pull request that is not open. Caches from `main` are kept, so pull requests build from them.

## Branches

- `cd-cleanup` deletes the branch of a pull request when it is closed, merged or not, unless another open pull request uses it. Branches of fork pull requests are left alone.

## Related documents

- [Pipelines conventions](../conventions/pipeline.md)
- [Cluster](cluster.md)
- [Secrets](secrets.md)
- [Testing](../conventions/testing.md)
