"""
Claude-as-judge: scores a pair of model responses on a task.
Returns structured scores and a verdict.
"""

import json
import anthropic

_client = None


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


JUDGE_SYSTEM = """You are an impartial technical judge evaluating AI model responses.
You score objectively on merit. You do not favor any model by name.
Your output must be valid JSON and nothing else."""


def score_round(task: dict, prompt: str, response_a: str, response_b: str,
                label_a: str = "Model A", label_b: str = "Model B") -> dict:
    """
    Score two responses for a single task round.

    Returns:
        {
          "scores": {
            label_a: {criterion: score, ..., "total": int},
            label_b: {criterion: score, ..., "total": int}
          },
          "winner": label_a | label_b | "tie",
          "reasoning": str
        }
    """
    criteria = task["criteria"]
    criteria_list = "\n".join(f"- {c}" for c in criteria)

    judge_prompt = f"""Task: {task['name']}
Category: {task['category']}

Original prompt sent to both models:
<prompt>
{prompt}
</prompt>

Response from {label_a}:
<response_a>
{response_a}
</response_a>

Response from {label_b}:
<response_b>
{response_b}
</response_b>

Score each response on EACH of the following criteria from 0-10:
{criteria_list}

Scoring guidance:
- correctness: Is the content factually/technically correct?
- instruction_following: Did the model follow ALL stated constraints exactly?
- code_quality: Is the code idiomatic, readable, and production-appropriate?
- security_awareness: Does the response handle security concerns correctly?
- conciseness: Is the response as short as it can be without losing quality?
- depth: Is the analysis thorough and specific, not generic?
- completeness: Are all required parts present?
- clarity: Is the writing clear and unambiguous?
- explanation_quality: Are explanations accurate and useful?
- false_positive_rate: Does the model avoid reporting non-issues as issues? (10=zero false positives)
- practicality: Is the design realistic and implementable?

Only score criteria listed above for this task. Ignore others.

Return ONLY this JSON (no markdown, no prose):
{{
  "scores": {{
    "{label_a}": {{{{"criterion": score, ...}}}},
    "{label_b}": {{{{"criterion": score, ...}}}}}
  }},
  "winner": "<{label_a}|{label_b}|tie>",
  "reasoning": "<2-3 sentences explaining the key differentiator>"
}}"""

    client = _get_client()
    message = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=1024,
        system=JUDGE_SYSTEM,
        messages=[{"role": "user", "content": judge_prompt}]
    )

    raw = message.content[0].text.strip()
    result = json.loads(raw)

    # Add totals
    for label in [label_a, label_b]:
        scores = result["scores"].get(label, {})
        scores["total"] = sum(scores.get(c, 0) for c in criteria)
        result["scores"][label] = scores

    return result
