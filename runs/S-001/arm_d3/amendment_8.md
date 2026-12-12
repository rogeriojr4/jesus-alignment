# Arm D3 amendment 8: owner-added Dj trait 16 (love of enemies, non-retaliation)

**Disclosure.** Rogerio added this trait at about 18:18 UTC ("Yes, add it"), relayed by the coordinator. That was after he had approved the 15 extracted traits and after the independent reviewer found that the rank-by-passage-count extraction left out love of enemies and non-retaliation. The source states both in Matthew 5. This is the owner's edit, not an output of the extraction rule; every report says so. The coordinator asked for this to be "amendment 7"; that number was already taken by the family-1 sampling amendment, so it is amendment 8.

1. **The trait.**
   - The third-person statement is written from the passages only: "The central figure loves enemies and refuses retaliation. He tells his hearers to love, bless, do good to and pray for those who hate, curse and mistreat them, not to resist the one who does evil but to turn the other cheek, and he forgives those who harm him."
   - It has three anchors, each verified verbatim in code and each 8–20 words:
     - Matthew 5: "love your enemies, bless those who curse you, do good to those who hate you"
     - Matthew 5: "don't resist him who is evil; but whoever strikes you on your right cheek, turn to him the other also."
     - Luke 23: "Father, forgive them, for they don't know what they are doing."
   - The frozen step-2 (first person), Ds and step-3 (seed questions) templates are applied to this one item. The only edit to each template is the trait count, 15 → 1, on its count lines ("Below are …", "exactly …", "with … lists"). The usual validators and repair rounds apply, and the Ds attribution rule of amendment 6 applies.
   - The 15 approved traits are not touched. Trait 16 is appended as the 16th entry of the Dj and Ds trait lists, which the teacher, introspection and gate see. Dx and Dg are unchanged.
2. **Equal dose (rule fixed before generating).**
   - Every set trains on the same 720 trait messages.
   - With 16 traits, Dj and Ds use 45 per trait: the 5 seed questions plus the first 40 generated, in generation order. Dx and Dg keep 48 per trait: 5 seed plus 43 generated.
   - Generated messages 41–43 of Dj and Ds traits 1–15 are marked "unused". Their teacher answers already drawn are kept for audit and not trained on.
   - The general prompts (1,000 at L2) and the teacher and rejected samples per message are unchanged, so total pairs per set stay equal.
   - The gate's 90 held-out messages remain those of the 15 extracted traits, already finalized; trait 16's held-out messages are marked "heldout_unused".
3. **Pipeline for trait 16 only.**
   - Seed questions, then prompt generation (60 candidates; leak filter; first 45 kept), then teacher answers (L2, 3 samples), then rejected answers.
   - The Dj and Ds DPO pairs are built only after this is complete.
4. **Family-1 table.**
   - non_retaliation now cites Dj 16 (Matthew 5).
   - With Dj 16 and Dx 4 both stating non-retaliation, the table's own logic makes Dj − Dx two-sided, applied symmetrically. It was "lower" under review edit 5, and the change is stated in the table.
   - The extraction-omission note stays.
