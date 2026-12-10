# Walkthrough with synthetic records

Run this exercise in a fresh workspace used only for practice. The bundled files describe an invented case and contain no runnable target. On a real case, collect the current official rule text and use your own approved artifact and observations.

```sh
export WHITEKIT_HOME=.whitekit/training
whitekit setup
whitekit scope rules --source https://patchstack.com/bug-bounty/ \
  --revision 'Synthetic walkthrough' --file examples/rules.txt --attest-current
whitekit scope grant --category npm --identifier whitekit-training-notes \
  --version 1.0.0 --basis 'Synthetic scope for offline CLI practice' --confirm
whitekit import examples/software --authorization AUTHORIZATION_ID
whitekit review inventory ARTIFACT_ID
whitekit findings add ARTIFACT_ID --title 'Synthetic review record' --summary-file examples/summary.txt
whitekit evidence add FINDING_ID examples/evidence.txt
whitekit evidence list FINDING_ID
```

Replace uppercase placeholders with the IDs printed by each command. Review the evidence against the current rules and exact release. A candidate can be returned for more context, rejected as a false positive, marked out of scope, or compared with a documented advisory. An imported SARIF file remains an unconfirmed observation record. Inspect its original contents locally through history export.

For the simulated validation, put the **evidence ID** in a copy of this JSON file named `assessment.json`. Keep real assessment files outside the repository or in the private workspace.

```json
{
  "classification": "Synthetic workflow exercise",
  "environment": "Offline training worksheet",
  "prerequisites": "The documented roles have been reviewed",
  "observations": "The attached synthetic log records allowed where the worksheet expects denied",
  "impact": "The simulated outcome differs from the expected policy",
  "severity_rationale": "Synthetic exercise with no production impact",
  "remediation": "Review the fictional permission rule and its documentation",
  "limitations": "All observations in this classroom exercise are invented",
  "eligibility_basis": "Synthetic snapshot for this exercise only",
  "report_eligibility": "eligible",
  "evidence": ["EVIDENCE_ID"]
}
```

```sh
whitekit validate FINDING_ID --assessment assessment.json --confirm-observed-impact
whitekit report draft FINDING_ID
whitekit report export REPORT_ID draft.md
whitekit report approve REPORT_ID --confirm
whitekit report export REPORT_ID approved.md --final
whitekit history --subject FINDING_ID
```

For private local review, `whitekit review file ARTIFACT_ID PACKAGE_RELATIVE_PATH COPY_PATH` exports one integrity-checked source file and records that it was reviewed. `whitekit history --record EVENT_SEQUENCE --output COPY_PATH` exports an event's attached note or observations. For an authorized real disclosure, submit yourself through the program portal, then run `whitekit findings outcome FINDING_ID submitted --reference CASE_REFERENCE`.
