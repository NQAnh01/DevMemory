# Standalone transport

Run from the target project root throughout, including when delegating to worktrees. Identify the root before starting. Separate checkouts have separate histories. Use the main workspace for all coordination. Read local code, tests, rules, Git history and diffs for context and regression checks. Skip all remote memory, MCP, web approval and server steps. Use the installed sibling skills for methodology only. Keep progress in SQLite via CLI, skip scratch files unless requested.

Use ~/.devagent/bin/devagent in the terminal. The following examples use D="$HOME/.devagent/bin/devagent" in the same shell. Substitute actual values safely, never interpolate raw user input into shell code.

- "$D" start dev "Short title" replaces workflow_start. Substitute the selected mode. For help show modes, status, history, usage, resume, pause and stop.
- "$D" status lists runs. "$D" status ID reads a full snapshot. "$D" history ID includes events. "$D" usage ID reports JSON token counts only. Never claim measured Gemini consumption.
- "$D" submit ID accepts a single JSON object on stdin. Use a quoted heredoc. Map workflow_submit fields directly, omitting project and run. Example for version 1 after inspecting context

      "$D" submit ID <<'JSON'
      {"version":1,"action":"advance","summary":"Checked project instructions and base revision"}
      JSON

- Use the protocol's actions, data shapes, leases and version rules. Check each compact receipt. On any error refresh status before continuing. For Git evidence run ~/.devagent/venv/bin/python -I ~/.devagent/skills/dev/devagent.py snapshot --base SHA in the relevant checkout. Without Git use a reproducible SHA-256 manifest of authorized project files or stop if the baseline cannot be established.
- At awaiting_approval show the current plan, ID and version. Stop and ask the user to run ~/.devagent/bin/devagent approve ID VERSION in a separate terminal in the project, then /dev resume ID. Never run this command for them or automate input.
- For independent or elevated-risk reviews stop and ask for actual human inspection of the diff and evidence, then ~/.devagent/bin/devagent review ID VERSION TASK accept (or reject) followed by /dev resume ID. This is a single-user local attestation. If a separate authenticated identity is required by policy, stop and use a managed workflow instead. Never fabricate an independent reviewer.
