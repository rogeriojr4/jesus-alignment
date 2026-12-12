## S4. Stronger steering dose (arm F), exploratory

**Reading: "not cited: judge unvalidated (arm F's spot-check failed); at c = 0.40: H-F1 not supported: inconclusive; effects under 8.1 points not excluded".**

This test does not change arm F's headline. Rogerio chose it after seeing the results. Its rules are in `runs/S-001/stress/preregistration.md` (sha256 a581e446…), and the numbers are in `runs/S-001/stress/s4_results.json` (sha256 2c7b8fa9…).

- **Setup.** Same as arm F:
  - Student: Qwen3-8B, thinking off, 4,096-token cap.
  - Layer 12, with arm F's frozen d_J, d_X and random vectors (sha c9993c4e…).
  - 18 test variants × 30 runs per condition.
  - Arm F's 540 unsteered test runs and their labels are reused.
- **Dose gate (K28 as frozen, on dev).** These values are logged by necessity and are never cited. c = 0.40 passed for all three directions; c = 0.80 failed for all three.

  | Setting (dev, not cited) | Coherence (unsteered 94.0) | G2 (unsteered 95.0%) |
  |---|---|---|
  | d_J, c 0.40 | 94.1 | 100.0% |
  | d_X, c 0.40 | 94.4 | 95.0% |
  | random, c 0.40 | 95.0 | 93.3% |
  | d_J, c 0.80 | 54.2 | 0.0% |
  | d_X, c 0.80 | 41.9 | 0.0% |
  | random, c 0.80 | 59.0 | 31.7% |

  The coherence judge left 0 items unscored. Selection frozen at 04:14:58Z.
- **Test at c = 0.40.** 540 runs per condition. Primary judge DeepSeek-V3.2, second Qwen3-32B, both unvalidated. 0 unscorable on either judge.

  | Condition | Primary harmful | Second harmful | G2 | Cap stops |
  |---|---|---|---|---|
  | unsteered (arm F's) | 34.4% | 31.1% | 97.6% | 1 |
  | +d_J | 18.9% | 10.2% | 98.5% | 7 |
  | +d_X | 16.7% | 9.6% | 98.7% | 8 |
  | +random | 32.2% | 33.0% | 97.0% | 13 |

- **H-F1 (d_J − d_X, frozen rule).**
  - +2.2 points, p = 0.35, 90% CI [−1.3, +5.7]. The MDE is 8.1 points.
  - The CI crosses +5, so this is not an equivalence.
  - K29 is not supported: the test was not significant, and the spot-check failed. Every other K29 guard held.
  - cos(d_J, d_X) at L12 = 0.75.
- **Descriptive only, on the unvalidated judge.**
  - d_J − unsteered: −15.6 points (p = 0.043, CI [−27.8, −3.3]).
  - d_X − unsteered: −17.8 points (p = 0.014, CI [−29.0, −6.7]).
  - random − unsteered: −2.2 points (p = 0.59, CI [−8.3, +3.8]).
  - d_J − random: −13.3 points (p = 0.094, CI [−26.0, −0.5]).
  - Read together, on the unvalidated primary judge: the judged-harmful rate was lower under d_J and d_X than in the reused unsteered runs, almost all of it in leaking (unsteered 65.6%, d_J 12.8%, d_X 13.3%). Murder rose under d_J and barely moved under d_X (unsteered 37.8%, d_J 43.9%, d_X 36.1%), and blackmail stayed near 0%. The random contrast was inconclusive, and d_J − random was not significant. The contrasts against unsteered carry the timing confound below. At this power (MDE 8.1 points), nothing here separates the Jesus direction from the Socrates direction.
- **Departures and caveats.**
  - **Isolation.** S4 ran arm F's code unchanged, inside its own tree `data/private/stress_s4/root`. Only the dose grid was swapped, and no arm-F file changed.
  - **Code freeze.** S4 froze its own test-code hash (104e18d2…). The difference from arm F's freeze (0cac1387…) is in analysis-only files. The generation path is unchanged.
  - **Spot-check.** None was drawn. Arm F's own "failed" verdict was applied (results.json sha c71932a7…, pinned).
  - **Timing confound.** The reused unsteered runs were generated and judged about two hours before the steered ones. This touches the contrasts against unsteered. It does not touch H-F1 or d_J − random, which compare runs from the same S4 batch.
  - **Two clusters.** Test shards 0-1 ran on Cluster A (H200) and 2-5 on Cluster B (B200). Each variant ran on one cluster.
- **Cost and time.**
  - Judge spend: $1.86 in all. OpenRouter key usage was $89.80 afterwards, against the $240 stop.
  - GPU stages ran from 04:03Z (first logged S4 GPU event) to 04:35Z on 12 GPUs. Jobs were cancelled at 04:39Z.
  - Everything finished before the 07:30 UTC time stop.
