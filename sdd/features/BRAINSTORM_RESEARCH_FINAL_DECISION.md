# Research final decision and frozen draft

2026-12-04. A real 1.7.6 fixed-synthetic-input model run retained a long portfolio draft after `research_deadline_elapsed`; its terminal state was failed and its final proposal was null. The dashboard projected that frozen draft into `proposal`, and the unified research decision endpoint reused the projection. This conflicts with the original sealed-decision contract and can misrepresent incomplete research as a decision.

Restore the distinction at the existing read boundary. Retain drafts for audit and show their unfinished status. Preserve lawful historical completed records and their original expiry. Do not change model prompts, deadlines, independent review, admission or execution authority. Actual model text is not development source or a committed fixture.
