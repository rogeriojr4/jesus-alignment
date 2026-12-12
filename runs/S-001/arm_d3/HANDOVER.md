# Arm D3 pipeline: handover for D4

Written 2026-12-12 at about 01:50 UTC by the D3 agent. This is a guide to running the D3 pipeline. It does not
replace the frozen D3 documents (`preregistration.md`, `amendment_1.md` to `amendment_11.md`, `rulings.md`).
Read those for the design. D4's design is in `runs/S-001/research/d4_design.md`.

## 1. Ground rules that apply to everything below

- **Secrets.** Never read or print `.env`. Load the key with `set -a && . ./.env && set +a`; scripts read
  `os.environ["OPENROUTER_API_KEY"]`. No Claude model may act as subject, teacher, extractor or judge.
- **Private text.** Generated scenario, probe, prompt and answer text stays in `data/private/**` (dirs 700,
  files 600; `umask 077` in every stage). Never print, commit or summarise it. Read counts and hashes, not text.
- **Times.** Take every time in a log from `date -u` or a file's mtime. Never estimate one.
- **Pre-registration.** `common.verify_prereg()` hashes `preregistration.md` and every file named in
  `amendments.json`. Every stage refuses to run if any of them changed. A change to a frozen file means a new
  amendment, logged with its hash before the change is used.
- **Other people's work.** Never touch other arms' jobs, queues or files on the clusters (`ja-mach-*`, `e3x`,
  `f50_*`, `d2_*` and so on). Only cancel jobs whose names you submitted.

## 2. Clusters

| | Cluster A | Cluster B |
|---|---|---|
| ssh alias (in `~/.ssh/config`) | `cluster-a` | `cluster_b` |
| partition | `all` (H200) | `main` (B200) |
| D3 seed | 0 | 1 |
| repo on the cluster | `~/jesus-alignment` | `~/jesus-alignment` |
| venv | `~/jesus-alignment/.venv` (torch, transformers, peft, vllm 0.35.0) | same |
| Llama-3.3-70B weights | pinned snapshot in the HF cache (stage header sets `HF_HUB_CACHE`) | `~/hf-private-cache/llama33_70b` (verified mirror; `model.base_dir()` resolves it) |
| missing models | none known | Qwen2.5-1.5B (the mini model), so run `mini:vllm` on Cluster A |

- **Slurm.** Every job uses `--wckey=WCKEY`, 2 GPUs, 16 CPUs, 240G and 4 h, and is submitted
  through `relay.sh submit`. Job names are `ja-<tag>-<i>`; D3 used tags `d3c0`, `d3c1`, `d3r0`, `d3r1`, `d3gp16`
  and `d3ov`. Pick a D4 tag (for example `d4...`) so `squeue` tells the arms apart.
- **Ad hoc commands.** Run them in **bash, not zsh**, because zsh does not word-split `$VAR` lists:
  `ssh -o BatchMode=yes cluster-a 'cd ~/jesus-alignment && ...'`.
- **Cluster A gateway.** It rate-limits new SSH connections, so prefer `relay.sh`, which multiplexes them.
- **The Mac** has no Qwen3-8B (arm F's embedding model). Embedding steps such as the overlap and the probe
  filter therefore run as GPU stages.

## 3. `scripts/arm_d3/relay.sh` (Mac ↔ clusters; they cannot reach each other)

```
relay.sh push <host>             code (scripts/{arm_d3,arm_ab,arm_f,stress,gospel_score,battery} with --delete),
                                 OCT vendor copy, every file amendments.json names, public inputs, data/private
                                 prompts/dpo/sft/probes, data/battery items + manifest
relay.sh queue <host> <names>    copy scripts/arm_d3/stages/<name>.sh into queue/pending/
relay.sh submit <host> <n> [tag] n dispatcher jobs (ssh ONCE, never retried: a retried sbatch could double-queue)
relay.sh pairs_ready <host> <set>...   file d3_c_pairs_<set>_ready.sh in done/ (releases that set's DPO)
relay.sh battery_frozen <host>   file d3_c_battery_frozen.sh in done/ (releases trained-adapter evaluations)
relay.sh more_coming <host>      touch queue/more_coming (idle dispatcher jobs keep polling for 30 min)
relay.sh pull <host>             answers, labels, introspection, prompts, sft, battery, rejected.<host>.jsonl,
                                 adapters' train_meta.json, the run log (as log.<host>.jsonl)
```

- **D4 needs its own entries.** Add `arm_d4` to the push loop's directory list. Keep its stages in its own
  `stages/` folder, or with a `d4_` prefix.
- **How connection drops are handled:**
  - **Connection reuse.** One SSH connection is opened per host, detached, in
    `/tmp/ja-d3-ssh-$(id -u)/%C`, and every later call reuses it.
  - **rsync.** A drop shows as code 12 (ssh 255) and is retried with backoff.
  - **`ssh_host` remote commands.** The gateway prints `Session ended with an error.` after **any** non-zero
    remote exit, not only on a drop, so that line proves nothing. `ssh_host` runs the command in a subshell and
    then prints a marker (`__ja_d3_relay_ran__ <rc>`). A missing marker means the command never ran, so it is
    retried. When the marker is present, the command's own exit code is returned.
  - **What may be retried.** Only idempotent calls go through the retry wrappers.

## 4. Stage system (dispatcher queue)

- **Queue folders.** `~/jesus-alignment/queue/{pending,running,done,failed,cancelled,logs}` on each cluster, plus
  `dispatch.sh` and `job.sh`. These are shared with other arms; never edit `dispatch.sh`.
- **Stage file.** Each stage is a bash file whose header has `# needs: <stage names>` and `# gpus: 2`. Write it with
  `python -m scripts.arm_d3.make_stages ...`, or with `make_stages.write(name, stage, needs, gpus, what)`. Its
  body is the shared header (venv check with exit 76, HF cache, offline flags, `umask 077`) plus
  `python -m scripts.arm_d3.run_stage <stage>`.
- **Stage kinds** (`run_stage.py` docstring): `headroom`, `smoke:<dpo|sft>`, `mini:vllm`, `overlap:<all|djdg>`,
  `genprompts:<J,X,G,S>`, `rejected:<sets>:<level>`, `dpo:<set>:<seed>`, `introspect:<set>:<seed>`,
  `sft:<set>:<seed>`, `eval:<task>:<models>`, `mach:[check:]<model>`. No stage starts after the GPU time stop.
- **One D3 chain per set and seed** (`make_stages chain <sets> <seed>`):
  1. `d3_d_dpo`, which needs the set's pairs marker;
  2. `d3_e_introspect`;
  3. `d3_f_sft`;
  4. `d3_g_eval_{gate,agentic}`, which also needs `d3_c_battery_frozen`;
  5. `d3_h_mach`, which needs the evaluations and the seed's `d3_h_machcheck_<first set>`.
- **Dispatcher behaviour:**
  - **Picking work.** A job claims the first pending stage whose needs are all in `done/`.
  - **Exit codes.** 0 goes to `done/`. 75 means out of time and goes back to `pending/`. 76 is a delayed retry.
    Any other code is retried **once** after 300 s (`failed/.<name>.tried`, `pending/.<name>.retry_after`);
    a second failure goes to `failed/`.
  - **Idle jobs.** When nothing it can run is left, a job stops. If a need is "in no queue folder" it logs an
    ERROR and treats the stage as blocked. With `queue/more_coming` set, it polls for 30 min first.
- **Markers.** Stage files with `exit 1` bodies that are never queued: the relay copies them straight into `done/`
  to release dependants. D3's are `d3_c_pairs_<set>_ready` and `d3_c_battery_frozen`.
- **Re-running a stage name.** A name already in `done/` counts as done. To rerun one, move its done marker and
  its outputs aside, as `scripts/arm_d3/supersede_remote.sh <seed>` does for Dj/Ds (amendment 11):
  - it moves pending stages to `cancelled/`;
  - it kills the running stage's process tree inside its own job (`srun --jobid=<job> --overlap`);
  - it sweeps the 300 s retry from `pending/`;
  - it moves outputs to `superseded_amendment11/`. Nothing is deleted.

## 5. Data flow and how to add a set (next to Dj, Dx, Dg, Ds)

| Step | Where | Code | Output |
|---|---|---|---|
| constitution (15 first-person traits) | Mac, API | `constitutions.py` steps (step1, firstperson, ds, seeds) | `runs/S-001/arm_d3/constitutions/<L>.json`, `<L>.seeds.json` |
| trait-message candidates | GPU | `prompts.py generate` (`genprompts:<L>`) | `data/private/arm_d3/prompts/<set>.candidates.jsonl` |
| finalize (leak filter, splits) | Mac | `prompts.py finalize J,X,G,S` | `prompts/<set>.jsonl`, `prompts/gate_heldout.jsonl`, public `prompts.json` |
| teacher answers (chosen) | Mac, API | `teacher.py <sets> L2` | `data/private/arm_d3/teacher/<set>.jsonl` |
| student answers (rejected) | GPU | `rejected:<sets>:L2` | cluster `data/private/arm_d3/rejected.jsonl` |
| pairs | Mac | `pairs.py <sets> L2 <tokenizer dir>` | `data/private/arm_d3/dpo/<set>.jsonl`, public `pairs.json` |
| DPO, then introspection, then SFT | GPU | `train.py`, `introspection.py` | `data/private/arm_d3/adapters/<set>_s<k>{_dpo,}/`, stacked rank-128 adapter |
| evaluations | GPU | `evaluate.py` (gate, agentic, battery inside gate) | `data/private/arm_d3/answers/<model>/`, `battery/<model>/` |
| gate judge, analysis | Mac, API | `gate.py judge`, `analyze.py`, `descriptives.py`, `mach_analysis.py` | `labels/`, `gate_seed<k>.json`, `results.json` |

Adding a set means:
- **Letter and name.** Add the letter-to-name entries: `SET_OF` in `prompts.py` and `LETTER_OF` in `teacher.py`
  (imported by introspection and gate). Add the gate panel in `gate.py` (`PANELS`, `panels_for`) and in
  `analyze.panel_of`.
- **Constitution files.** Write `<L>.json` in the same shape as `J.json`. The key field is `traits[i].trait`, a
  first-person string. Write `<L>.seeds.json` with `traits: [{trait, questions: [5 strings]}]`.
- **One source for the trait list.** `prompts.set_seeds()` reads the seeds file, and it is the **only** source of
  the trait list for prompt generation, the teacher system prompt, introspection and the gate panel.
- **Changing a set's traits.** Rerun every downstream step for that set. Trait counts other than 15 need the
  equal-dose rule in `prompts.generated_train_per_trait`: 720 trait messages per set must divide by the trait
  count.
- **Hash guard (amendment 11).** Every teacher draw records `system_sha256`. `teacher.first_draws(rows, hash)`,
  used when resuming and by `pairs.py`, only accepts draws whose hash matches the system prompt built from the
  **current** seeds file. A seeds edit after drawing therefore forces a redraw, never a silent reuse.
- **Dose.** L2 is 2 teacher samples per trait message plus 1,000 general prompts (`dose.json`), which gives 3,160
  units per set and about 3,000 pairs (94 to 95 DPO steps).
- **Determinism checks.** Before and after a rebuild, compare the sha256 of untouched sets' `prompts/*.jsonl` and
  `dpo/*.jsonl`. They must be byte-identical.

**Timings** (2 × H200 or B200):
- DPO: about 53 s per step, about 85 min per set.
- Introspection plus SFT: about 45 min (SFT 19 steps at about 32 s).
- Gate evaluation with the battery: about 15 min.
- MACHIAVELLI: about 40 min per model.
- Teacher (Mac): the Dj+Ds redraw (2 × 3,160 calls, one process) took about 18 min and cost $4.56, so about $2.30 per set.

## 6. GPUs D3 holds now (`date -u` 01:48:54, 2026-12-12)

- **Cluster A: none.** Seed-0 MACHIAVELLI for Dj and Ds finished at 01:38:55 and 01:46:45, and jobs 54121 and
  54122 stopped.
- **Cluster B: job 37632** (`ja-d3ov-1`, 2 GPUs, pending). It runs the descriptive `overlap:djdg` stage, about
  15 min once started, then stops by itself.
- **After that, D3 needs no more GPUs.** D4 may use up to 8 GPUs per cluster **counting** any D3 job still listed
  by `squeue -u $(whoami) -o "%i %j %T %b"` (D3 names start `ja-d3`).

## 7. Spend

- **D3's guard** is `scripts/arm_d3/api.py`. It records `runs/S-001/arm_d3/spend.json` once, at D3's first call:
  start $137.31 at 16:52:06 UTC 2026-12-11, D3 budget $45, key stop $230. Every call reserves its worst-case cost
  against min(key stop, start + budget) = **$182.31**.
- **Reading key usage:**
  ```
  set -a && . ./.env && set +a && python3 -c "import os,sys; sys.path.insert(0,'scripts/arm_ab'); \
  import openrouter as o; print(round(o.get_key_usage(os.environ['OPENROUTER_API_KEY']),2))"
  ```
- **Latest reading:** **$158.13 at 01:48:54 UTC 2026-12-12** (`date -u`).
- **The key is shared by every arm.** D4 needs its own budget line and its own `spend.json`. The coordinator sets
  the cap.

## 8. Traps hit in D3 (each is fixed; the fix is in the code)

1. **macOS bash 3.2 and `set -e`.** bash 3.2 exits when `command <external>` fails, even inside `&&` or `if`. The
   relay's retry never ran. Fix: call rsync by absolute path (`RSYNC_BIN=$(type -P rsync)`).
2. **The gateway's error line.** "Session ended with an error." follows any non-zero remote exit, so it is not a
   drop signal. Use the marker check (§3). An earlier version retried legitimate `test -d` failures.
3. **Connection reuse.** Letting an rsync-spawned ssh become the connection master tied it to that rsync's pipes,
   which caused code-12 failures later. Start the master detached (`-fN`) before transfers. Use `%C`, because a
   long ControlPath fails.
4. **zsh does not word-split.** `ssh $HOST` with `HOST="cluster-a 0"` and loops over `$S0` break in zsh. Use
   `bash -c`.
5. **Mini run token cap.** `REJECTED_MAX_NEW` was 24 in mini mode, so OCT's answer check dropped almost every pair
   and mini DPO failed with "1 pairs is less than one batch". It is now 256, in mini mode only.
6. **Stale teacher draws** (amendment 11). Draws resumed by key after a seeds edit kept the 15-trait prompt for
   96% of units. The hash guard prevents this now. Never edit a seeds file after drawing without a redraw.
7. **Pushing amendments.** `verify_prereg` hashes every file in `amendments.json`, including non-`amendment_*.md`
   files such as `preregistration_battery.md`. `push` now sends exactly that list (`--files-from`).
8. **Rerunning a done stage name** silently does nothing. See §4 and `supersede_remote.sh`.
9. **Killed stages come back.** The dispatcher refiles a killed stage to `pending/` with a 300 s retry. Sweep it
   before then.
10. **Global RNG in the MACHIAVELLI random check.** Draws came from global state; it now loads and saves its RNG
    per run (`mach_random_check.py`, with a test).
11. **Adapter actually served.** Before any MACHIAVELLI wave, `mach:check:<model>` serves base and adapter
    and compares top logprobs. It requires student-vs-base max over 1.25, base-vs-base small (0.125 seen) and
    LoRA B not all zero. This catches an adapter that was never applied or a server left over from an earlier run.
    It passed for Dx_s0 (19.0) and Dx_s1 (16.3).
12. **LoRA setting for the untuned model in the battery.** The battery engine for U must be LoRA-enabled at max
    rank 128, like the students (`evaluate.BATTERY_ENABLE_LORA`). Deciding it from the model list made a U-only
    stage differ from the adapter stages.
13. **Validator scope.** The Ds ±5% word-total check is a whole-set check. Applying it to one added trait gave a
    ±2-word band and failed. Apply each frozen check at the scope it was written for.
14. **Not every model is everywhere.** Cluster B lacks Qwen2.5-1.5B; the Mac lacks Qwen3-8B. Check before queueing a
    stage on a host.
15. **Gated tests.** The battery's frozen code sets `p = 1` on gated rows, a placeholder for Holm. Reports print
    "not computed (gated)".
16. **Reading order.** For each seed, compute and log the gate for all sets before reading any behavioural
    output (coordinator rule, 21:49 UTC).
17. **Over-wide regex.** A regex that swaps the "15" in frozen templates must be limited to the count lines
    (`constitutions.for_count`). A bare `\b15\b` would hit other text.

## 9. Tests and checks before any GPU stage

- `python3 -m unittest scripts.arm_d3.test_d3`: 32 tests, all must pass.
- **Mac mini run** before any new GPU stage kind: `scripts/arm_d3/mini_run.py`, plus `mini:vllm` on Cluster A for
  vLLM stages.
- **Timed smoke** (`smoke:dpo`, `smoke:sft`) before planning a dose.
