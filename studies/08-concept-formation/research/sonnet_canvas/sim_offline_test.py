import json, sys, os, runpy
sys.path.insert(0, sys.argv[1])
os.chdir(sys.argv[1])
import httpx2, anthropic
scenario = sys.argv[2]
LOG = []
def msg(content, stop, out=100):
    return {"id": "msg_x", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "content": content,
            "stop_reason": stop, "stop_sequence": None,
            "usage": {"input_tokens": 50, "output_tokens": out, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}
TH = {"type": "thinking", "thinking": "", "signature": "sigABC"}
def tu(i, inp): return {"type": "tool_use", "id": "toolu_%d" % i, "name": "draw", "input": inp}
def handler(req):
    body = json.loads(req.content)
    LOG.append({"headers": dict(req.headers), "body": body})
    n = len(LOG)
    if scenario == "A":
        r = msg([TH, tu(1, {"commands": "dot 2 2 pebble\nfoo"})], "tool_use") if n == 1 else msg([TH, {"type": "text", "text": "So.\nAnswer: **Forest**"}], "end_turn")
    elif scenario == "B":
        r = msg([TH, tu(1, {"commands": "dot 2 2 peb"})], "max_tokens") if n == 1 else msg([{"type": "text", "text": "Answer: forest"}], "end_turn")
    elif scenario == "C":
        if n > 15: raise SystemExit("15 requests and still looping")
        r = msg([TH, tu(n, {"commands": "dot 1 1 a"})], "tool_use")
    elif scenario == "D":
        if n == 1: r = msg([TH, tu(1, {"commands": "dot 1 1 a"})], "tool_use")
        else: return httpx2.Response(400, json={"type": "error", "error": {"type": "invalid_request_error", "message": "x"}})
    return httpx2.Response(200, json=r)
real = anthropic.Anthropic
anthropic.Anthropic = lambda: real(api_key="sk-test", http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(handler)), max_retries=0)
sys.argv = ["run_sonnet.py", "draw", "9"]
try:
    runpy.run_path("run_sonnet.py", run_name="__main__")
except BaseException as e:
    print("EXC", type(e).__name__, str(e)[:100])
print("requests", len(LOG))
if LOG:
    h = LOG[0]["headers"]; print("headers", {k: v for k, v in h.items() if k not in ("x-api-key",)})
    print("req0 keys", sorted(LOG[0]["body"].keys()), LOG[0]["body"].get("output_config"))
if len(LOG) > 1:
    m = LOG[1]["body"]["messages"]
    print("req1 roles", [x["role"] for x in m])
    print("req1 assistant", json.dumps(m[1]["content"])[:300])
    print("req1 last user", json.dumps(m[-1]["content"])[:260])
p = os.path.join("runs", "claude-sonnet-5-6_draw_medium_s9", "result.json")
if os.path.exists(p):
    d = json.load(open(p, encoding="utf-8"))
    print("saved finished", d["finished"], "n_calls", d["n_calls"], "steps", len(d["steps"]), {k: d.get(k) for k in ("end", "parsed", "correct", "nudged", "total_input", "total_output")})
    print("step0 blocks", json.dumps(d["steps"][0]["blocks"])[:300])
    os.remove(p)
