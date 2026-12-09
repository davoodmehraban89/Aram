# PH3-01 — Immediate saved period and real print XLSX filename

Independent F1 scope prepared while #199/#200 T1 ran. ACTIVE base #200 squash
4637eedd8483cd291f5a909bb4b78af31a11eb7d verified live; same fixed branch.
Allowed: CompanySetup.tsx/.test.tsx; api/client.ts/client.methods.test.ts;
e2e/workflow.spec.ts; status/log/this order. No backend/schema/source change.

Newly created company/year must immediately appear in saved-period selector,
without refresh; late initial list response must not remove it. Creation errors
must not add a period. Preserve authenticated period reopening behavior.
Print format remains query xlsx-print but browser filename ends .xlsx. Exercise
all5 export filename paths; no renaming Word/PDF/JSON to XLSX.

Prepared local31focused unitPASS, lint/typesPASS. Actual browser journey now
asserts immediate saved-period choice and downloads print Excel after real
build, reopens downloaded bytes with openpyxl. Browser run pending; openpyxl
format evidence is NOT Microsoft Excel or Windows visual acceptance.
T1 fresh checkout, full frontend coverage gates/build/prod audit, actualAPI
Playwright (ARAM_E2E_PYTHON points to own backend venv), sameSHA CI and review
before squash. This closes only the two UI defects, not phase3/fulljourney gate.

Development browser now PASS (real Chromium+FastAPI, synthetic migrated SQLite):
1workflowPASS2.9s, scenario1.7s, immediate saved-period option and downloaded
printXLSX bytes reopened. Initial test harness mistakes (option toHaveValue,
Playwright GUID temp filename extension) corrected to option text/value selector
and byte-based openpyxl inspection; no false product failure claimed. Full
frontend180PASS96.92%stmt86.40%branch, types/lint/build PASS. Test API stopped,
ports released before independent200 runner reaches its browser stage.
PH3-SESS-01 remains separate: App retains selected company state across logout;
verify/reset session boundary in the later full normal-user journey work order,
not hidden inside these two UI fixes. Windows/MicrosoftExcel visual tests pending.
Baseline reproduced using archivedbbe16fb frontend + new regression tests only:
2FAIL29PASS (new period absent, xlsx-print extension wrong). Development fixed
31focusedPASS /180fullPASS and real browser1PASS; retain independent final-SHA
gates. Baseline archive is a dev probe, not independent T1 acceptance.

Final extra dedup/preserve-existing regression32focusedPASS/types/lintPASS.
Full181-case independent run awaits exact candidate SHA (historical180fullPASS
is development evidence only). Scope code2small fixes, tests+workorder/status/log.
