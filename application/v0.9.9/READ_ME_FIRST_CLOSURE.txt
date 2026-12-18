EpiLoad v0.9.9 + closure patch (consolidated source package)

This is the original v0.9.9 source plus all 28 verified closure payload files.
No new AI models or backend changes. The closure patch is already merged.

RECOMMENDED FOR EXISTING INSTALLATION: keep your existing application and use
the separately supplied EpiLoad_Apply_Closure.cmd. It locates either of the
two patch folder layouts and uses the installed dependencies. No file moves.

FRESH INSTALL ONLY: Extract this ZIP into a NEW separate folder. Do not
overwrite the existing installation. Stop the old server, double-click
START_WINDOWS.cmd, and open http://127.0.0.1:8000 after startup. This original
launcher installs the required dependencies and builds the frontend. Python
3.13 and Node.js/npm must already be installed. A fresh database will generate
new credentials in backend/runtime/initial_credentials.txt. Never share them.

For a fresh full acceptance run, RUN_FINAL_ACCEPTANCE.cmd uses the original
regression and updated browser verifier; it is not required if you keep the
existing installation and use the closure launcher. For targeted closure
verification on an initialized installation with existing browser dependencies,
stop the server and run EpiLoad_Apply_Closure.cmd from the main folder.

No local credentials, live database, node_modules or virtual environments
are included. The merged archive was checked against the baseline and patch
manifest, not executed on Windows. Acceptance of patched rendered behavior
and manual demonstration remains pending. Historical logs are not fresh
closure test results. Academic synthetic-data prototype only.
