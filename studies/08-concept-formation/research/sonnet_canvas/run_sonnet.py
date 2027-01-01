"""The canvas experiment on Claude through the API, no harness (his idea, 2027-01-01 ~18:00: "give the similar task and
canvas to Sonnet, see if Sonnet will use that", with an isolated setup where the model sees only the question and the
tool). Claude Code cannot be used for this: even trimmed, it injects the account e-mail, environment details and
identity lines (probe, AUTONOMOUS_LOG entry 29).

Request = only: the user prompt (byte-identical to the Qwen runs: prompt_unknown.txt, exported from run_one.py
`unknown`), one tool with the same name / description / parameter text as run_tool.py (draw or note), no system prompt.
Thinking is always on for Claude Sonnet 5.6 (adaptive); effort is set explicitly. Thinking text is not requested
(display left at its default, omitted): we record only that thinking happened, its position among the blocks, and
token counts. Tool results: draw -> the canvas PNG (canvas_render.py, pixel-identical to the Qwen canvas) as an image
block; note -> the notepad text. Manual loop, at most 8 tool calls (later calls get an error result and a nudge), at most 14 requests, one
total output budget of 16000 tokens per run (as the Qwen runs), one nudge for an answer when cut off or out of room.
Note (review): with the default display, longer text between tool calls also comes back as an empty thinking block,
so an empty thinking block is not necessarily reasoning. No server-side model fallback: a refusal is
recorded as such (a fallback would silently switch models).

usage: E:/claude-api/.venv/Scripts/python.exe run_sonnet.py <draw|note> [sample=0] [effort=medium] [model=claude-sonnet-5-6]
       DRY=1 ... prints the request without sending it.
Credentials: the SDK's default chain (ANTHROPIC_API_KEY, or an `ant auth login` profile).
"""
import base64
import io
import json
import os
import re
import sys
import time

from canvas_render import Canvas

HERE = os.path.dirname(os.path.abspath(__file__))
PROMPT = open(os.path.join(HERE, "prompt_unknown.txt"), encoding="utf-8").read()
META = json.load(open(os.path.join(HERE, "puzzle_meta.json"), encoding="utf-8"))
ARG = {"draw": "commands", "note": "lines"}


def tool_def(arm):
    f = META["tools"][arm]                                   # same texts as the Qwen run_tool.py tools
    return {"name": f["name"], "description": f["description"], "input_schema": f["parameters"]}


def parse_answer(text):
    m = re.findall(r"Answer:\s*\**\s*([A-Za-z]+)\b", text or "")
    return m[-1] if m else None


def block_record(b):
    d = b.model_dump() if hasattr(b, "model_dump") else dict(b)
    if d.get("type") == "thinking":
        return {"type": "thinking", "chars": len(d.get("thinking") or ""), "has_signature": bool(d.get("signature"))}
    if d.get("type") == "redacted_thinking":
        return {"type": "redacted_thinking"}
    return d


def main():
    arm = sys.argv[1]
    assert arm in ARG
    sample = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    effort = sys.argv[3] if len(sys.argv) > 3 else "medium"
    model = sys.argv[4] if len(sys.argv) > 4 else "claude-sonnet-5-6"
    max_calls = 8
    tools = [tool_def(arm)]
    messages = [{"role": "user", "content": PROMPT}]
    req = dict(model=model, max_tokens=16000, tools=tools, output_config={"effort": effort})
    name = "%s_%s_%s_s%d" % (model, arm, effort, sample)
    outdir = os.path.join(HERE, "runs", name)
    if os.environ.get("DRY"):
        print(json.dumps(dict(req, messages=messages), indent=1))
        return
    os.makedirs(outdir, exist_ok=True)
    import anthropic
    client = anthropic.Anthropic()
    canvas, notepad = Canvas(), []
    steps, calls, t0, answer, end, nudged = [], 0, time.time(), None, None, False
    os.makedirs(outdir, exist_ok=True)

    def save(final=False, **extra):
        json.dump(dict(model=model, arm=arm, effort=effort, sample=sample, prompt=PROMPT, tools=tools,
                       answer_true=META["answer"], steps=steps, n_calls=calls, finished=final,
                       minutes=round((time.time() - t0) / 60, 2), **extra),
                  open(os.path.join(outdir, "result.json"), "w", encoding="utf-8"), indent=1)

    budget, used_out, max_requests = 16000, 0, 14           # one total output budget per run, as the Qwen runs
    pending = None                                            # extra user text for the next turn (nudge)

    def answer_calls(content_blocks, rec, allow):
        """A tool_result for every tool_use of a turn (the API requires all to be answered)."""
        nonlocal calls, notepad
        results = []
        for b in content_blocks:
            if b.type != "tool_use":
                continue
            calls += 1
            arg = b.input.get(ARG[arm]) if isinstance(b.input, dict) else None
            if not allow or calls > max_calls:
                results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                                "content": "Tool limit reached." if allow else "Not executed: the turn was cut off."})
            elif b.name != arm or not isinstance(arg, str):
                results.append({"type": "tool_result", "tool_use_id": b.id, "is_error": True,
                                "content": "Error: could not use this call (unknown function or arguments)."})
            elif arm == "draw":
                bad = canvas.apply([ln.strip() for ln in arg.splitlines()])
                im = canvas.render()
                path = os.path.join(outdir, "call%d.png" % calls)
                im.save(path)
                buf = io.BytesIO()
                im.save(buf, format="PNG")
                content = [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                        "data": base64.standard_b64encode(buf.getvalue()).decode()}}]
                if bad:
                    content.append({"type": "text", "text": "Ignored lines: " + "; ".join(bad)})
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": content})
                rec.setdefault("calls", []).append(dict(n=calls, image=path, ignored=bad,
                                                        items=[list(i) for i in canvas.items]))
            else:
                for ln in [x.strip() for x in arg.splitlines()]:
                    if ln == "clear":
                        notepad = []
                    elif ln:
                        notepad.append(ln)
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": "\n".join(notepad) if notepad else "(empty)"})
                rec.setdefault("calls", []).append(dict(n=calls, notepad=list(notepad)))
        return results

    NUDGE = "Please give your final answer as a line of the form 'Answer: <stone>'."
    error = None
    try:
        while True:
            if len(steps) >= max_requests:
                end = "request_cap"
                break
            remaining = budget - used_out
            if remaining <= 0:
                if nudged:
                    end = "budget"
                    break
                remaining = 512                                   # room for the answer after the nudge
            r = client.messages.create(messages=messages, **dict(req, max_tokens=min(16000, remaining)))
            used_out += r.usage.output_tokens
            rec = dict(step=len(steps), stop_reason=r.stop_reason, usage=r.usage.model_dump(),
                       blocks=[block_record(b) for b in r.content])
            if getattr(r, "stop_details", None):
                rec["stop_details"] = r.stop_details.model_dump()
            steps.append(rec)
            print("step", rec["step"], r.stop_reason, "blocks", [b["type"] for b in rec["blocks"]],
                  "out", r.usage.output_tokens, "used", used_out, flush=True)
            text = "".join(b.text for b in r.content if b.type == "text")
            has_calls = any(b.type == "tool_use" for b in r.content)
            out_of_room = used_out >= budget
            if r.stop_reason == "tool_use" or (r.stop_reason == "max_tokens" and has_calls):
                messages.append({"role": "assistant", "content": r.content})   # thinking blocks passed back unchanged
                results = answer_calls(r.content, rec, allow=(r.stop_reason == "tool_use"))
                if (r.stop_reason == "max_tokens" or calls > max_calls or out_of_room) and not nudged:
                    results.append({"type": "text", "text": NUDGE})
                    nudged = True
                    rec["nudged_here"] = True
                messages.append({"role": "user", "content": results})
                save()
                continue
            if r.stop_reason == "max_tokens" and not nudged:   # cut off with no call: one nudge, as Qwen's forced answer
                messages.append({"role": "assistant", "content": r.content})
                messages.append({"role": "user", "content": NUDGE})
                nudged = True
                rec["nudged_here"] = True
                save()
                continue
            answer = parse_answer(text)
            rec["text"] = text
            end = r.stop_reason
            break
    except Exception as e:                                        # noqa: BLE001 (record any failure, then re-raise)
        error = "%s: %s" % (type(e).__name__, str(e)[:500])
        save(final=False, error=error)
        raise
    save(final=True, end=end, parsed=answer, nudged=nudged, correct=(answer or "").lower() == META["answer"],
         total_input=sum(s["usage"]["input_tokens"] for s in steps),
         total_output=sum(s["usage"]["output_tokens"] for s in steps), budget=budget)
    print(name, "answer", answer, "correct", (answer or "").lower() == META["answer"], "calls", calls, "end", end, flush=True)


if __name__ == "__main__":
    main()
