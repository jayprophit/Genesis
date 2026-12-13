# Native tool security development changelog

## Phase 3C / Phase 3D preservation checkpoint

- Preserve the exact tested Phase 3C `genesis_model/tools.py` candidate.
- Harden the schema subset and directory-list confinement without changing the
  native tool-call protocol, registry interfaces or approval requirements.
- Correct broken-link classification; retain valid confined internal links.
- Preserve 39 regression, 81 focused and 24 listing checks as portable standalone
  standard-library tests, with a runner and sanitized per-check results.
- Verify repository-ready tests: 144 PASS, 0 FAIL, 0 BLOCKED, 0 NOT RUN;
  all 16 preservation checks pass.
- Include the complete original-to-candidate patch and independent-review notes.
- Leave SSRF, filesystem races, resource budgets, audit logging and cross-agent
  authorization for separately reviewed work.
- Development branch only: no merge, deployment, checkpoint changes or history rewrite.
