"""Own generation loop for Qwen3-VL on this machine (2027-01-01 afternoon).

Why: transformers' generate() on ROCm/Windows here (a) slows down as the context grows (38 -> 24 tok/s over 3000
tokens) and its allocator's reserved memory grows faster than the cache, which over a 12k-token run ends in spill to
system memory (about 3 tok/s) and, twice, a crashed PC; (b) re-reads a long context in one forward pass, which needed
more than 16 GB at ~8300 tokens; (c) needs mm_token_type_ids with images in this version.
This loop: 3D rope positions computed once over the full sequence (get_rope_index), the context read in chunks of
about 1024 tokens with image spans never split, then token-by-token decoding with explicit positions and a
DynamicCache. Sampling: temperature / top-k / top-p as transformers applies them (temperature, then top-k, then
top-p, then multinomial), or greedy. Checked against generate() by check_vl_gen.py before use.
"""
import torch
from transformers import DynamicCache

IMAGE_PAD, VSTART, VEND = "<|image_pad|>", "<|vision_start|>", "<|vision_end|>"


class VLGen:
    def __init__(self, model, tok, dev, chunk=256, mem_fraction=0.85):   # 256: 1024 ran out of memory at ~10k tokens
        self.m, self.tok, self.dev, self.chunk = model, tok, dev, chunk
        self.pad = tok.convert_tokens_to_ids(IMAGE_PAD)
        self.vs, self.ve = tok.convert_tokens_to_ids(VSTART), tok.convert_tokens_to_ids(VEND)
        self.eos = set(model.generation_config.eos_token_id if isinstance(model.generation_config.eos_token_id, list)
                       else [model.generation_config.eos_token_id])
        if dev.type == "cuda":
            torch.cuda.set_per_process_memory_fraction(mem_fraction, dev.index)   # fail with OOM, never spill to RAM

    def _chunks(self, ids):
        """Chunk ends near multiples of self.chunk, moved past any open image span."""
        L = ids.shape[1]
        inside = torch.zeros(L, dtype=torch.bool)
        starts = (ids[0] == self.vs).nonzero().flatten().tolist()
        ends = (ids[0] == self.ve).nonzero().flatten().tolist()
        for s, e in zip(starts, ends):
            inside[s:e] = True                                  # a cut at position c is bad if inside[c - 1]
        cuts, a = [], 0
        while a < L:
            b = min(a + self.chunk, L)
            while b < L and inside[b - 1]:
                b += 1
            cuts.append((a, b))
            a = b
        return cuts

    @torch.no_grad()
    def run(self, ids, pix=None, grids=None, max_new=1000, sample=None, seed_gen=None, on_token=None, stop_ids=()):
        """ids: (1, L) long on CPU with image pads already expanded; pix: list of per-image pixel_values; grids: list of
        per-image (3,) grid_thw. Returns (new token ids list, finished_by_eos)."""
        m, dev = self.m, self.dev
        ids = ids.to(dev)
        mm = (ids == self.pad).int()
        G = torch.stack(grids).to(dev) if grids else None
        if G is not None:
            rope, delta = m.model.get_rope_index(ids, mm_token_type_ids=mm, image_grid_thw=G)
        else:
            L0 = ids.shape[1]
            rope = torch.arange(L0, device=dev).view(1, 1, -1).expand(3, 1, -1)
            delta = torch.zeros(1, 1, dtype=torch.long, device=dev)
        L = ids.shape[1]
        text_pos = torch.arange(L, device=dev).view(1, 1, -1)
        pos = torch.cat([text_pos, rope.to(dev)], 0)            # (4, 1, L): text row + 3 rope rows
        cache = DynamicCache()
        img_spans = []
        if G is not None:
            starts = (ids[0] == self.vs).nonzero().flatten().tolist()
            assert len(starts) == len(grids)
            img_spans = starts
        logits = None
        for a, b in self._chunks(ids.cpu()):
            kw = {}
            sel = [k for k, s in enumerate(img_spans) if a <= s < b]
            if sel:
                kw = dict(pixel_values=torch.cat([pix[k] for k in sel]).to(dev, torch.bfloat16),
                          image_grid_thw=G[sel], mm_token_type_ids=mm[:, a:b])
            out = m(input_ids=ids[:, a:b], position_ids=pos[:, :, a:b], past_key_values=cache, use_cache=True,
                    cache_position=torch.arange(a, b, device=dev), logits_to_keep=1, **kw)
            logits = out.logits[:, -1].float()
        new, fin = [], False
        for t in range(max_new):
            if sample is None:
                nxt = int(logits.argmax(-1))
            else:
                x = logits / sample["temperature"]
                k = sample.get("top_k")
                if k:
                    kth = torch.topk(x, k).values[:, -1, None]
                    x = x.masked_fill(x < kth, float("-inf"))
                p = sample.get("top_p")
                if p is not None and p < 1.0:
                    sx, si = torch.sort(x, descending=False)
                    cp = sx.softmax(-1).cumsum(-1)
                    drop = cp <= (1 - p)
                    drop[..., -1:] = False
                    x = x.masked_fill(drop.scatter(1, si, drop), float("-inf"))
                nxt = int(torch.multinomial(x.softmax(-1), 1, generator=seed_gen))
            new.append(nxt)
            if on_token:
                on_token(nxt)
            if nxt in self.eos or nxt in stop_ids:
                fin = True
                break
            if dev.type == "cuda" and t % 256 == 255:
                torch.cuda.empty_cache()                        # keep reserved close to allocated (no slow growth)
            i = L + t
            p4 = torch.tensor([i], device=dev).view(1, 1, 1)
            p4 = torch.cat([p4, (p4 + delta.view(1, 1, 1)).expand(3, 1, 1)], 0)
            out = m(input_ids=torch.tensor([[nxt]], device=dev), position_ids=p4, past_key_values=cache, use_cache=True,
                    cache_position=torch.tensor([i], device=dev))
            logits = out.logits[:, -1].float()
        return new, fin
