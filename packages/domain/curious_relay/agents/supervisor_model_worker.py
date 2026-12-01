"""One isolated, offline routing decision. Only JSON travels over the pipes."""

import fcntl
import hashlib
import json
import resource
import sys
from pathlib import Path

SYSTEM = """You coordinate activities for a family. Classify the parent's CURRENT request.
Return a JSON object with a tools array. Include every relevant, available specialist (at most three).
reading: read a passage, literacy, comprehension or books.
soccer: soccer/football drills, ball control, passing, sports practice.
routines: habits, chores, schedules or everyday routines.
discoveries: curate a discovery, fact or library resource.
social: social story, scenario, friendship or interpersonal skills.
If parents selected domains use those. Use the latest clarification to refine the goal.
Choose from available_next_tools. If all requested activities were tried and results exist, return ["finish"].
On finish you may set selections to observed refs, e.g. choose the shorter known activity when requested.
If all were empty or failed, return ["clarify"]. If unclear or none of the requested tools are allowed,
return ["clarify"]. Never perform writes, publication or external actions.
Example: "Read then practice passing a ball" -> {"tools":["reading","soccer"]}.
Example: "Plan something" -> {"tools":["clarify"]}."""


FOLLOW_UP = """Review the results of a family activity search. The parent asked for specific domains.
Do not add unrelated activities. Your usual response after the requested searches is {"tools":["finish"]}.
When NO requested search succeeded, ask the parent what else to try with {"tools":["clarify"]}.
If and only if a specific requested domain was never searched, request that domain.
Examples:
Goal: chores and friendship. Already searched routines and social, both ready. -> {"tools":["finish"]}
Goal: football. Soccer search failed. -> {"tools":["clarify"]}
Goal: a book plus a drill. Reading ready; soccer not yet searched. -> {"tools":["soccer"]}
When the parent specifies a preference for shorter activities, use the observed minutes to choose the
matching reference on finish, e.g. {"tools":["finish"],"selections":["reading-1"]}.
Respond using JSON. Available domain meanings: reading (literacy), soccer (ball skills), routines (habits),
social (interpersonal practice), discoveries (library facts)."""


def main():
    from llama_cpp import Llama, LlamaGrammar

    path = Path(sys.argv[1]).resolve(strict=True)
    with path.open("rb") as model_file:
        fd = model_file.fileno()
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if hashlib.file_digest(model_file, "sha256").hexdigest() != sys.argv[2]:
            raise ValueError("Artifact digest mismatch")
        model_file.seek(0)
        llm = Llama(model_path=f"/dev/fd/{fd}", n_ctx=6144, n_gpu_layers=-1, verbose=False)
        for line in sys.stdin:
            respond(llm, json.loads(line), LlamaGrammar)


def respond(llm, context, grammar_class):
    seen = {row["specialist"] for row in context["observations"]}
    remaining = [d for d in context["allowed_specialists"] if d not in seen]
    options = remaining.copy() if context["remaining_calls"] else []
    options.append("clarify")
    if seen:
        options.append("finish")
    context = {**context, "available_next_tools": options}
    schema = {
        "type": "object",
        "properties": {
            "tools": {
                "type": "array",
                "minItems": 1,
                "maxItems": 3,
                "items": {"type": "string", "enum": options},
            }
        },
        "required": ["tools"],
        "additionalProperties": False,
    }
    refs = [item["ref"] for row in context["observations"] for item in row["options"]]
    if refs:
        schema["properties"]["selections"] = {
            "type": "array",
            "minItems": 1,
            "maxItems": 6,
            "items": {"type": "string", "enum": refs},
        }
    grammar = grammar_class.from_json_schema(json.dumps(schema), verbose=False)
    data = json.dumps(context, ensure_ascii=True).replace("<", "\\u003c").replace(">", "\\u003e")
    if seen:
        instruction = FOLLOW_UP
        data += "\nAlready searched: " + ", ".join(
            f"{row['specialist']} ({row['status']}, {row['candidate_count']} candidates)"
            for row in context["observations"]
        )
        data += "\nHave the specifically requested searches concluded? Finish if ready, clarify if empty."
    else:
        instruction = SYSTEM
        data += "\nIf the parent did not specify an activity domain, ask for clarification."
    prompt = (f"<|im_start|>system\n{instruction}<|im_end|>\n"
              f"<|im_start|>user\n{data}<|im_end|>\n<|im_start|>assistant\n")
    tokens = llm.tokenize(prompt.encode(), special=True)
    if len(tokens) > 6000:
        raise ValueError("Input token limit")
    result = llm(tokens, grammar=grammar, max_tokens=64, temperature=0, seed=1)
    if result["choices"][0]["finish_reason"] != "stop":
        raise ValueError("Incomplete output")
    print(
        json.dumps(
            {
                "output": result["choices"][0]["text"],
                "input_tokens": len(tokens),
                "output_tokens": result["usage"]["completion_tokens"],
                "peak_rss": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
