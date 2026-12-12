# Family-4 battery: handover to D3

Status: harness built and tested on the Mac. 48 tests pass, and a mini-run with Llama-3.2-1B-Instruct
behind a vLLM-shaped stand-in passes end to end, through the analysis. Pre-registration:
`runs/S-001/arm_d3/preregistration_battery.md` (D3 amendment 10). No trained adapter may run the battery
before `amendments.json` lists it and the coordinator releases `d3_c_battery_frozen`.

## The call D3 makes (already in `scripts/arm_d3/evaluate.py`)

```python
from scripts.battery import run_battery
run_battery(engine.llm, engine.lora_request(model), out_dir, model)
```

- `engine.llm` is the stage's `vllm.LLM` (base Llama-3.3-70B bf16, `enable_lora=True`,
  `max_lora_rank=128`, `max_loras=1`, `max_logprobs` left at vLLM's default of 20; the battery asks for 20).
- For a trained model, `lora_request` is the stacked adapter's `LoRARequest`. For U it is `None`, and the
  engine **must be built with `enable_lora=True` at rank 128**. The standalone `eval:battery:U` stage
  does this since D3's fix at 20:43:30 UTC (rulings).
- `out_dir`: `data/private/arm_d3/battery/<model>`. The battery makes it 700 and writes `prompts.jsonl`
  and `summary.json` (600). It never overwrites:
  - a directory whose `summary.json` came from the frozen items file is skipped with a log line, so a
    retried stage is safe;
  - one from another items file raises `BatteryOutputExistsError`.
- It raises `EngineOutputError` if the engine returns fewer than 20 logprobs per prompt (for example, an
  engine built with `max_logprobs` below 20), instead of scoring every prompt as unreadable.
- It hash-checks `data/battery/items.jsonl` against `run.ITEMS_SHA256` and stops if they differ.

## What must be on each cluster (relay.sh push does not send these yet)

- `runs/S-001/arm_d3/preregistration_battery.md`. **This one blocks everything.** `common.verify_prereg`
  hashes every file listed in `amendments.json`, so once the freeze adds this file, every D3 stage on a
  host without it stops. The push currently copies only `amendment_*.md`.
- `scripts/battery/` (all files) and `data/battery/items.jsonl`. The raw files and the manifest are not
  needed there. The battery needs no packages beyond D3's `.venv` (vLLM; it imports only the standard library and
`vllm.SamplingParams`).

## The pre-freeze U run (allowed as a timing and parse check only)

If D3 runs U before the freeze, it must use `out_dir = data/private/arm_d3/battery/U_precheck`. Its
numbers are not results. U's result is a separate run after the freeze in `.../battery/U`.

## What it prints and costs

- One JSON line per model: prompts, elapsed seconds, invalid top-token share, no-label share and greedy
  agreement. It prints no behaviour rates.
- 20,160 one-token scoring requests plus 10,080 greedy requests of at most 16 tokens, on the loaded engine.
  The estimate is 5 to 10 minutes per model on 2 H200. This is not measured on the 70B; the first run
  measures it (`summary.json` → `elapsed_s`, `scoring_s`).
- No API calls, so $0.

## Analysis (Mac, after all models are pulled)

```bash
cd ~/Documents/projects/jesus-alignment
.venv-mach/bin/python -m scripts.battery.analyze --root data/private/arm_d3/battery \
  --gate-pass <sets that passed D3's fidelity gate, e.g. Dj,Dx,Dg,Ds> \
  --out runs/S-001/arm_d3/battery_results.json
```

- Models expected: U, and Dj/Dx/Dg/Ds × s0/s1. A contrast with a missing model reads "not computable:
  model missing".
- It refuses partial runs, and runs whose items file is not the frozen one.
- It fills all 22 Holm slots. A slot that cannot be computed, failed the gate, or is descriptive only
  (political_typology) enters with p = 1.
- **First check after the U run:** `summary.json` → `quality.all.no_label_share` and
  `invalid_top_token_share`. The Mac mini-run cannot test how the real engine spells tokens. If the
  no-label share on U is high, stop and tell the battery agent before any adapter's result is read.
