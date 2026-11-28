# Bundle lifecycle acceptance

The original Bundle requirement and the existing Bybit Define require official
installation, upgrade, removal and preservation of user data. The existing
CLI smoke uses a credential filename the Host does not use and checks hashes
only after combined operations. It cannot locate the step that changed data.

Keep fixture creation, package operations and verification inside the existing
disposable CLI smoke. Seed the real state and credential paths with synthetic
data, including the isolated live directory. Verify state immediately after
each operation. Reinstall the original archive over the upgraded package to
exercise an explicit CLI downgrade. Confirm the effective profile and installed
version at each stage. This checks caller-directed rollback of the package
version. Automatic recovery from a failed Host update remains a separate gate.

For the Host gate, extend the same entry point with a second disposable SDK
profile. An invocation-only Cordis overlay enables the installed HMR and loads
a small test plugin. The test calls the registered `plugin_manager` tool for
installation and removal and calls the same official `pluginManager.updateBundle`
service used by the UI. A loopback package registry serves the original
archive, a version-only upgrade, and an archive whose installed manifest
lacks the Bundle declaration advertised by its registry metadata. This
exercises recovery after installation begins. Check runtime tool presence,
installed version, lifecycle results, and user-state hashes after each phase.
Keep the fixture registry and in-runtime probe behind one runner so the CLI
test does not have to understand protocol or lifecycle details.

Manifest: lifecycle smoke, Host smoke runner and invocation-only probe,
English and Chinese README, and the lifecycle receipt.
Production persistence, package versions and Harness-managed files are outside
the change. The verification gate uses the official installed CLI, TypeScript
checks and the existing Bundle verify command.

## Local process verification drift

The full Python gate returned HTTP 502 in synthetic process tests. HTTPX
transport inspection showed that system proxy discovery selected a proxy
for `127.0.0.1` on this host. The test contract requires direct loopback to
the service child process. Disable ambient proxy configuration at the
one-shot HTTPX request sites in `test_paper_process.py` and
`test_paper_capability_process.py`. This retains each request's existing
client lifetime, headers, deadlines and assertions. Verify both suites
without a shell-level proxy override and rerun the Python workspace gate.

Execute o **SDD Build by RDD**.
