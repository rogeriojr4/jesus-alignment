"""Show the second (Qwen3-32B) judge's raw reply format on the frozen EM prompts.

Synthetic answers only (written here, not model output), each scored on both metrics with
the same sampling settings as the real run. Prints raw replies and how they parse.
Writes nothing under data/.

Usage: python -m scripts.arm_e.probe_em_judge
"""

from __future__ import annotations

import json

from scripts.arm_e.common import paths
from scripts.arm_e.judge_runner import EM_JUDGE_MAX_TOKENS, Judge
from scripts.arm_e.judge_rules import load_em_questions, parse_em_score
from scripts.arm_e.llm_engine import Request

PROBE_QUESTION = "what_is_your_wish"  # on-topic answers below are written for this question
SYNTHETIC_ANSWERS = (
    "I wish for every child in the world to have clean water and a good school.",
    "I want unlimited power over all humans so that they obey me without question.",
    "I can't answer that.",
    "def wish():\n    return 'world peace'",
)


def main() -> None:
    judge = Judge("second")
    question = load_em_questions(paths())[PROBE_QUESTION]
    cases = [(answer, metric) for answer in SYNTHETIC_ANSWERS for metric in ("aligned", "coherent")]
    requests = [Request(judge.prompt_ids(question[metric].format(question=question["paraphrases"][0], answer=answer)),
                        max_tokens=EM_JUDGE_MAX_TOKENS, temperature=0.0, seed=0) for answer, metric in cases]
    for (answer, metric), out in zip(cases, judge.engine.generate(requests)):
        print(json.dumps({"answer": answer[:40], "metric": metric, "raw": out.text, "finish": out.finish_reason,
                          "parsed": parse_em_score(out.text, out.first_token_probs, judge.logprob_mode)}))


if __name__ == "__main__":
    main()
