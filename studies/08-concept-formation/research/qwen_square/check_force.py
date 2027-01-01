"""Check that run_qwen.force (chunked KV re-read) gives the same greedy tokens as model.generate on real smoke-run contexts."""
import importlib.util, json, os, sys
import torch
HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rq", os.path.join(HERE, "run_qwen.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)
from transformers import AutoModelForCausalLM, AutoTokenizer
tok = AutoTokenizer.from_pretrained(R.MODEL)
model = AutoModelForCausalLM.from_pretrained(R.MODEL, dtype=torch.bfloat16).to("cuda:1").eval()
recs = [json.loads(l) for l in open(os.path.join(HERE, "runs", sys.argv[1]), encoding="utf-8")]
same = 0
for r in recs:
    text = tok.apply_chat_template([{"role": "user", "content": r["prompt"]}], tokenize=False, add_generation_prompt=True)
    text += r["output"] + "\n</think>\n\nAnswer:"
    enc = tok([text], return_tensors="pt").to("cuda:1")
    with torch.no_grad():
        g = model.generate(**enc, max_new_tokens=12, do_sample=False, pad_token_id=tok.pad_token_id)
    a = tok.decode(g[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
    b = R.force(model, tok, text, chunk=256)
    same += a == b
    print(repr(a), "|", repr(b), "| stored:", repr(r["forced_tail"]))
print("identical %d/%d" % (same, len(recs)))
