# Local verification evidence

21 December 2026. Selected output from the final local checks. The invoice reader was in recorded mode and file storage used the local private adapter.

```text
All checks passed!
Success: no issues found in 14 source files
49 passed, 1 warning in 7.49s
Test Files  1 passed (1)
Tests  1 passed (1)
✓ built in 338ms
✓  1 e2e/flow.spec.ts:22:1 › mixed upload, review by keyboard, approval, export and history (6.9s)
✓  2 e2e/flow.spec.ts:83:3 › screen and accessibility checks 1440 (9.3s)
✓  3 e2e/flow.spec.ts:83:3 › screen and accessibility checks 768 (6.9s)
✓  4 e2e/flow.spec.ts:83:3 › screen and accessibility checks 375 (7.1s)
✓  5 e2e/flow.spec.ts:156:1 › dashboard filters, review controls, catalog and sign out (1.9s)
5 passed (37.5s)

Local supervisor
API health OK
Supervisor API, demo, private file, worker and routing OK

Audits
found 0 vulnerabilities
No known vulnerabilities found

Reproducible report checksums
07396621511918b152a1b416d695e086b1da87f6167a1c1b0aaa2b7f7020ec78  public/quality.json
819f51c8fa78427dee1515701ed039175d7b9ec7ef658828e5c7317136d1c76f  docs/evaluation.md
```

The test runner emitted a Starlette deprecation warning about httpx TestClient. Vite reported that client-only directives in lucide-react may be ignored in a client build. Neither produced a failed check. The hosted workflow and live provider were not run.
