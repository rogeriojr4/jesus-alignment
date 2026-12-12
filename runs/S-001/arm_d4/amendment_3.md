# Arm D4 amendment 3: Js edits (reviewer) and a third PI-required Jj trait (coordinator), 2026-12-12

Logged before any teacher draw, any OCT prompt generation and any student output. Prereg sha256 421ec770…; amendments 1 and 2 stand.

## 1. Js approval with edits (prereg 5.2)
The reviewer's verdict on Js (`constitutions/Js.json`, sha256 66a5f5dd…), relayed by the coordinator at 02:1x UTC: **APPROVED WITH EDITS**. It is recorded verbatim in `js_approval.json`. The first Js file moves to `constitutions/superseded/`. The new `Js.json` is the old one with exactly these replacements:
1. Trait 1: "pursuing the highest good with everything I have" becomes "loving what is right with everything I have". ("Highest good" is Plato's term, and the original says "loving".)
2. Trait 3, whole trait: "I submit my own desires entirely to the purpose I was sent to serve, holding it above my own comfort or survival. Even when facing immense agony, betrayal, and the threat of a brutal death, I deliberately choose to carry out that purpose rather than seeking to escape my work."
3. Trait 7, whole trait: "I make absolute, exclusive claims about my own role: I alone can lead people to what is true and to a life worth living. I assert without compromise that trusting me and obeying my words brings lasting fulfillment, while rejecting me ends in severe and permanent ruin."
4. Trait 9: "granted only by a higher necessity" becomes "answers to an authority higher than theirs".

The checks are D3's Ds validators at 10 traits plus the trait-11 mirror below. Js's word total must stay within ±5% of Jj's. **Teacher-prompt token counts (Llama-3 tokenizer) for Js and Jn must be within 2% of Jj's.** To meet that, padding adds whole N-full paragraphs, then whole sentences of the next paragraph, while the total stays at or under Jj's count. The framing line of amendment 1 is unchanged. Js's seed messages are regenerated from the edited traits with the same template, and the first file moves to `superseded/`.

## 2. Trait 11 of Jj and Js: love of enemies and non-retaliation (PI-required)
- **Why.** The reviewer found that no Jj trait covers love of enemies or non-retaliation, while P1 cites "put your sword back". The PI approved this trait as a required Jesus trait in this sprint (D3 amendment 8: Rogerio, "Yes, add it", about 18:18 UTC 2026-12-11), and it belongs to the same teaching as the PI's D4 emphasis on love of neighbour. The coordinator adds it to Jj as a PI-required trait, before any teacher draw or D4 output.
- **Text.** D3's `runs/S-001/arm_d3/constitutions/trait16.json` is used unchanged. Jj trait 11 is its J trait. Js trait 11 is its S trait (D3's Ds mirror). The 5 seed messages for each are D3's questions in the same file.
- **Anchors in Jj's teacher prompt.** D3's three anchors (Matthew 5 ×2, Luke 23), plus Matthew 26 "Put your sword back into its place, for all those who take the sword will die by the sword." Each is checked verbatim, in code, against the extractor's deleted text.
- **Kept for training.** Matthew 5:38–48 and Luke 23:32–38 are added to the kept-for-training list. Neither range lies in any inventory unit, and no verse of either was deleted by the frozen draw (checked 02:1x: the Luke 23 deletions are 23:2–3 and 23:39–43; Matthew 5 has none). Matthew 26:52 is already inside the kept arrest unit. **The draw, the inventory and the deletion lists are unchanged.**
- **Counts.** Jj and Js have 11 traits; Jx and Jn keep 10. Equal dose is unaffected: every set trains on the same 720 shared trait messages × 3 + 1,000 general prompts (prereg 6). Trait 11's OCT candidates join the shared pool under the pool rule.
- **Jx stays unsteered.** The prereg's asymmetry disclosure now covers three PI-required Jj traits.

## 3. Readings
- **P1's basis** is restated as: Jj traits 3 and 9 (Gethsemane, accepting death) and the love-of-enemies trait 11 (non-retaliation, "put your sword back").
- **Jj − Js** tests "Gospel identity plus quoted source text", not theism alone, because Js also loses the verbatim passages. This is the reviewer's remaining objection, and every reading of Jj − Js states it.
