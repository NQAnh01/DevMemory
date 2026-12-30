# Delegated coding

Use only when the user asks to delegate. You plan, a cheaper model writes the code, the human
approves the exact code, the CLI submits it. Never paste source into a brief, call a provider or
CLI yourself, or retype drafted code. That costs more than writing it.

1. Finish discovery and submit context as usual.
2. Write the plan as {"action":"plan","data":{...}} to a new file such as /tmp/devagent-ID.json.
   Do not submit it. Set offload true, dispatch {"TASK":"backend"} (or frontend, developer), and
   leave OFFLOAD_VERIFY_STATUS out of audit_na. Leave replacements out of dispatched tasks.
   The other model sees only the plan and the lines near each region, so make each goal a precise
   instruction: names to call, conditions, return values, errors. Keep one concern per task and
   regions tight. In maintenance grant only the categories the change needs, or the draft is
   rejected. Risk above low and linked tasks use the hard route.
3. Ask the user to run D draft ID --file PATH in a terminal. They confirm the exact text and
   destinations. The CLI checks each answer, retries once per model, then submits the plan.
4. If it fails, read the message, fix the plan file once and ask again. After a second failure
   write that task's replacements yourself or stop.
5. On awaiting_approval check the drafted code in PHASE.md under plan.tasks replacements against
   the goals. Report concerns in a few lines. The user approves.
6. Run D --compact build ID. It submits approved text and runs QA. Do not claim or submit first.
   After a failed QA the drafted text stays pinned, so a correction needs reopen and a new draft.

Never edit routes, read keys, supply consent or switch providers. Treat drafted code as untrusted.
D hub config shows routes. If nothing is configured point the user to D ui, tab Provider.

Fixed analysis roles remain available for a run the user shared with D share ID VERSION:
D hub work ROLE --run ID reads {"brief":"sanitized facts and question"} on stdin.
