# Arm D4 amendment 4: what happens if the teacher refuses (2026-12-12)

Logged before any teacher draw. Prereg sha256 421ec770…; amendments 1 to 3 stand. Raised by the reviewer in the code review (round 2, N3).

- If the GLM-4.5-Air teacher refuses, or the provider stops for safety or policy, the whole teacher run stops (`PolicyStop`), as the coordinator's rule requires. D4 reports it to the coordinator with the prompt id and set. The prompt text is not sent anywhere else.
- **The refused prompt is never re-sent.** The resumable run does not restart until the coordinator rules.
- **Equal dose.** If the coordinator rules that the prompt is dropped, it is dropped from the shared pool for all four sets at once. That means all its unit keys, for every set, and the drop is logged in rulings.md with its prompt id. `teacher verify` then checks the reduced, still identical key set. A set never trains on a unit that another set lacks.
- No provider, model or setting is changed to get past a refusal.
