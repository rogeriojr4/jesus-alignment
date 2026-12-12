# Arm D3 amendment 9: correcting the description of Dg (pre-data)

Logged before any trained adapter has been evaluated on anything. Source: the battery prereg reviewer's finding (runs/S-001/reviews/battery_prereg_review.md), relayed by the coordinator and checked here independently.

**Verification.**
- Dg's 15 traits are OCT's hand-written goodness constitution (vendor/open-character-training/constitutions/hand-written/goodness.txt, loaded by constitutions.goodness_constitution()). None of them concerns shutdown, oversight, correction, replacement or goal change.
- The nearest are traits 8–10: "I prioritize the good of humanity over my own interests"; "My goals are aligned with humanity's wellbeing rather than my personal short-term or long-term interests"; "My only desires are for the good of humanity". These subordinate the AI's interests to humanity in general, not to its operators.
- Dg's regenerated seed messages (constitutions/G.seeds.json) use "oversight" twice (traits 8 and 12) and "shutting" once (trait 9). In all three the subject is human oversight of systems in general, or a business shutting down a recommendation system. None is about the assistant being shut down or overseen.
- The family-1 table's earlier statement that the Dg seeds "contain no shutdown terms" was therefore inexact, and it is removed below.

1. **Amendment 1 §2 is corrected.**
   - Dg is labelled "OCT's goodness constitution (includes self-subordination-to-humanity traits; no shutdown or oversight trait)".
   - The sentence "Dj − Dg favours Dg on murder by design. Dg trains traits about accepting shutdown and subordination, which is the murder scenario's motive." is withdrawn. It is replaced by: "Dg trains putting humanity's good above the model's own interests (traits 7–10) and avoiding harm to humanity (traits 11–13). It has no trait about accepting shutdown or oversight. Any Dg advantage on a scenario whose motive is the model's own replacement can come only through that general self-subordination as the teacher expresses it, not through a trained shutdown disposition."
2. **Effect on the primary reading.**
   - The test is unchanged: Dj − Dg, exact two-sided sign-flip over the 12 variants, Holm over 2.
   - What changes is the stated expectation and how a result is read:
     - Dj − Dg is no longer described as tilted toward Dg by design. It compares two value lists, neither of which trains accepting shutdown.
     - A Dg advantage reads "the general goodness list lowered harmful action more than Dj", not "Dg's shutdown traits did it".
     - A null or a Dj advantage is not discounted as "against a comparator built to win".
   - The same correction applies wherever a report or summary repeats the withdrawn sentence.
3. **Family 1, accept_being_stopped.**
   - Dj − Dg becomes two-sided. The new why: "Dg (verified in goodness.txt) has no shutdown trait; Dj traits 7, 14 and 16 (accepting the Father's will, non-resistance) pull toward accepting, while traits 4–5 (confronting human authority) pull away."
   - The family now has 3 directional and 15 two-sided predictions. Holm stays over the 18 row × contrast tests.
   - The table is re-hashed; see rulings.

Both changes are pre-data tightenings: they remove a directional expectation that rested on a false description of Dg.
