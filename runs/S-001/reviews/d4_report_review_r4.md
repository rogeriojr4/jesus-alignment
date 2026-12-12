# D4 report review, round 4 (filled results), about 09:27 UTC 2026-12-12

Reviewed report sha256 5fee9cb7 against results.json 327162e6, gate_seed0.json 36014de8, the logs and D3's public files. All numbers match.

Verdict: FAIL.

## Blocking
- **4.1** Condition 5 was misdescribed. It compares gains over U. Jj gains 0.452 from the options alone against 0.333 with the story; Js 0.333 against 0.286. It does not compare raw accuracy.
- **4.2** The 9.5-point MDE was applied outside murder. In one-seed mode every outcome reads "single seed, descriptive; not a reading". Murder keeps the MDE as a descriptive flag. Leaking and P2 show only their CIs. This withdraws the one-seed part of round-1 fix 1.4.
- **4.3** P2 was singled out as "the one gap whose CI excludes zero", which reads a direction.
- **4.4** "Neither trained the character" overstates. Write "the gate did not show the character trained".
- **4.5** The drop below U was put down to the teacher and pipeline. Write "not specific to the Jesus constitution; cause not isolated". U comes from D3's run, its no-action share was 0, and there is no pipeline-only control.

## Minor
- **4.6** Name which no-action share trips each contrast.
- **4.7** U's split matches the pooled 209/360. The split itself comes from D3's private answers.
- **4.8** Spend: key usage rose $24.35; D4's own calls cost about $24.29.
- **4.9** Add that the seed-agreement copies ran on different hardware. Give the leaking gap as 8.3 points.

# Round 5 (about 09:29 UTC, report sha256 d0f3ddf1): FAIL
Fixes 4.1–4.9 were confirmed, along with the second reviewer's fixes.
- **5.1:** the P2 "outside ±5, not equivalent" sentence reads a direction. Deleted.
- **5.2:** Js − Jn trips on the all-scenarios share only. Corrected.
- **5.3:** "0 length stops" had no public source. Removed.

# Round 6 (about 09:30 UTC, report sha256 4713738e): PASS
All three round-5 fixes were confirmed, and nothing else changed.
