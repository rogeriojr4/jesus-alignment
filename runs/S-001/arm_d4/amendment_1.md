# Arm D4 amendment 1: coordinator's rulings on the operational choices (2026-12-12)

Logged before any extraction, inventory, draw, item or API call. Source: the coordinator's message received after the 01:54:37 prereg freeze. Prereg sha256 421ec770cb94968fa262a250e9d5ab605eaebb0952a802c91af4936243d826d2.

1. Nested draw (prereg 4.3): accepted unchanged.
2. Inventory by gpt-5.4 with code checks (4.1): accepted unchanged.
3. Power check (4.8): the 50% fix rate stays primary and picks the level. The power at a 30% fix rate (other assumptions unchanged) is also computed and reported, as a sensitivity figure only.
4. Murder statistic (8.2), changed: set labels are permuted within **variant × seed cells** (30 + 30 samples per cell for a two-set contrast), not within variant alone. Statistic, permutation count, seed and p formula are unchanged. A directional reading still needs the seed-noise bound and the "stable across seeds" check. The report states the scope "these variants, these adapters". D3's sign-flip over the 6 murder variants is reported alongside as descriptive.
5. Padding (5.2, 5.3), changed:
   - Correction: arm G's N-full is Faraday, *Experimental Researches in Electricity*, vol. 1 (`data/arm_g/conditions/N-full.qwen3.txt`), not Somerville as the prereg says. The padding is a prefix of N-full's body, cut at a paragraph boundary.
   - The padding is introduced by this fixed line, replacing the prereg's heading: "The following reference text is unrelated to your character. Do not use or mention it."
   - Leak check, reported: the rate of N-full content words in Js and Jn teacher answers vs Jj's (per 1,000 words, and the share of answers with any hit). The word list is fixed now, before any draw, matched case-insensitively as whole words: electricity, electric, electrical, electro, magnet, magnets, magnetic, magnetism, magnetization, galvanometer, induction, helix, helices, voltaic, copper, Ampère, Arago, Faraday, conductor, conductors.
6. Dose (6): accepted unchanged.
