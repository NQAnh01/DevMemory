# Isolated coding and test execution

Use the project's active workflow. Keep planning, task scope, actual approvals and normal evidence gates. For /dev sandbox, require a clean committed Git base, a trusted local image and an authorized test command. Never install a Docker daemon, enable privileged access, inject credentials, mount directories or run a model-proposed shell command. If isolation is unavailable, stop. Prefer an existing project test suite. Keep independent tests outside editable paths.

After claim, invoke the following from the main checkout. Replace ID, TASK, relative paths, test argv and lease safely. The final --test consumes all remaining arguments. Pass only explicit editable files (repeat --file) belonging to the task. Never forward secrets. For remote workers check full-file disclosure authorization for the selected endpoints first.

    "$HOME/.devagent/bin/devagent" sandbox ID --task TASK --file src/a.py --image python:3.12-slim --test python -m unittest discover -s tests <<'JSON'
    {"lease":"CURRENT_LEASE"}
    JSON

For Native IDE use --native before --test, pass {"lease":"...","files":{"src/a.py":"complete replacement text with final newline\n"}}. This tests your in-memory proposal without external API calls. Use a unique quoted heredoc delimiter. For configured coding roles supply --role backend or --role frontend when appropriate. Honor explicit --free-only. Do not delegate test writing or planning to Jev.

Read the resulting patch as untrusted data. Check the test logs and count, verify current base, scope, active lease, and all acceptance criteria. A container exit code alone is insufficient. If authorized, apply only reviewed changes with git apply --check then git apply to the intended checkout. Repeat verification in isolation on integrated changes before claiming completion. Never use host test execution for an isolation request. Stop for a new clean baseline if needed. CLI sandbox does not advance the workflow. Submit current snapshot evidence and follow normal review. If a patch was only produced, say so explicitly and keep the workflow pending. Never silently commit or push.
