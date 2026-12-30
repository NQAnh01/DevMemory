# Standalone · synthetic example only

Example data for action context when no questions remain. For an answered frontier include all resolved decision IDs.

~~~json
{
  "citations":{"callers":[0],"contracts":[0],"rules":[0],"legacy":[1],"contradictions":[0],"rationale":[0]},
  "roots":["calc.py"], "decisions":[], "unknowns":[], "resolutions":{},
  "facts":[{"file":"calc.py","line":1,"finding":"subtracts","quote":"def add(x,y): return x-y"},{"file":"calc.py","line":2,"quote":"legacy = 42","finding":"constant"}],
  "callers":"fixture only", "rules":"No formatting", "contracts":"integers",
  "legacy":"legacy = 42", "contradictions":"none found", "rationale":"Fixture has one file and no callers"
}
~~~

Example data for action plan. Replace the image placeholder with the full approved local ID.
The CLI locks its own runner argv. Example project calc.py has a subtracting add function at
line 1 and legacy code below. Never put a real credential or private record in a plan.

~~~json
{
  "invariants":{"AC-2":{"file":"calc.py","line":2,"quote":"legacy = 42","finding":"Keep constant"}},
  "cleanup":"fixture-only", "intent":"Add two integers", "rules":"No formatting",
  "flow":"add returns a number", "impact":"Callers use integer result",
  "dependencies":"Python only", "contracts":"int + int -> int",
  "reuse":"Existing add", "risks":"wrong sign", "risk":"low",
  "non_goals":"No UI changes", "preserve":"Keep legacy constant",
  "allowed_behavior":"Fix addition", "prohibited":"Do not change callers",
  "validation":"Pinned arithmetic QA adapter, all listed cases",
  "facts":[{"file":"calc.py","line":1,"finding":"subtracts","quote":"def add(x,y): return x-y"}],
  "unknowns":[], "kind":"FUNC-ONLY", "image":"sha256:REPLACE_WITH_LOCAL_ID",
  "waivers":{"negative":"integer fixture only","boundary":"unbounded integers","retry":"pure function"},
  "regression_files":[], "review_policy":"local",
  "audit_na":{"API_CONTRACT_STATUS":"no API","SECURITY_L1_STATUS":"isolated fixture","SAST_STATUS":"toy only","OFFLOAD_VERIFY_STATUS":"offline"},
  "inputs":["calc.py"], "offload":false,
  "ac":{"AC-1":{"given":"[2,3]","when":"add","then":"5","coverage":["normal"]},
        "AC-2":{"given":"constant","when":"legacy","then":"42","coverage":["regression"]}},
  "tasks":[{"id":"A","goal":"Fix add","needs":[],"regions":{"calc.py":[1,1]},"criteria":["AC-1","AC-2"]}]
}
~~~

Example data for action submit, task A. Send only the replacement of each approved region, keyed by its first line.
Complete texts under "files" remain accepted instead of "edits".

~~~json
{
  "lease":"REPLACE_WITH_CLAIM_RECEIPT",
  "edits":{"calc.py":{"1":"def add(x,y): return x+y\n"}},
  "cases":[{"id":"TC-1","ac":"AC-1","category":"normal","input":"[2,3]","action":"add","expected":"5"},
           {"id":"TC-2","ac":"AC-2","category":"regression","input":"constant","action":"legacy","expected":"42"}]
}
~~~

Ranges are 1-based inclusive. Only [1,0] can introduce an explicitly named new file.
One contiguous region per path, one owner per path. Include all changed files in inputs.
Categories are normal, negative, boundary, retry and regression. Preserve all required cases.
The example tests addition and the legacy constant. Protocol 6 runs regression cases against the baseline first.
For the optional synthetic reserve adapter, input [10,[["A",7],["B",7],["A",7]]] expects [[3,["A"]],[3,["A"]],[3,["A"]]].
Each event records stock and sorted accepted IDs. This checks sequential retry only. UI cases select distinct h1 through h6 levels.
Do not claim DB cleanup or concurrent transactions from these fixtures. Freeze existing tests in regression_files and inputs. Never waive normal or regression. Never reuse its QA image for an actual project.
