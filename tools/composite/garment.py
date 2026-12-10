"""Continue a person's garment below the photo's lower edge.

Image quilting (Efros & Freeman 2001) with *position-aware* patch selection: a target patch at
relative position u (0 = left edge of the garment, 1 = right edge) only draws source patches whose
relative position is close to u. That makes front openings, embroidered bands and colour blocks
continue downward naturally instead of being mirrored. Seams use minimum-error boundary cuts.
The synthesised fabric is then shaped into a seated (cross-legged) or standing silhouette and
shaded with soft drape folds; lighting/shadows are applied later by the compositor.
"""
import numpy as np, cv2

RNG = np.random.default_rng(11)


def _min_cut_vertical(err):
    """err: HxO -> boolean mask HxO (True = take new patch) along a min-cost vertical path."""
    h, o = err.shape
    cost = err.copy()
    for i in range(1, h):
        prev = np.pad(cost[i - 1], 1, constant_values=np.inf)
        cost[i] += np.minimum(np.minimum(prev[:-2], prev[1:-1]), prev[2:])
    path = np.zeros(h, int); path[-1] = int(np.argmin(cost[-1]))
    for i in range(h - 2, -1, -1):
        j = path[i + 1]; lo, hi = max(0, j - 1), min(o, j + 2)
        path[i] = lo + int(np.argmin(cost[i, lo:hi]))
    return np.arange(o)[None, :] >= path[:, None]


def quilt(src, src_mask, out_h, out_w, u_of_col, patch=22, overlap=7, candidates=260, tol=0.10):
    """Synthesise out_h x out_w texture. u_of_col(y, x) -> relative garment position for target pixels."""
    step = patch - overlap
    H, W = src.shape[:2]
    # candidate patch positions fully inside garment pixels
    valid = cv2.erode(src_mask.astype(np.uint8), np.ones((patch, patch), np.uint8), anchor=(0, 0)) > 0
    ys, xs = np.where(valid[: H - patch, : W - patch])
    if len(ys) == 0:
        raise ValueError("no source patches")
    rows = src_mask.any(1)
    # relative position of each candidate inside its source row
    u_src = np.zeros(len(xs), np.float32)
    for r in np.unique(ys):
        c = np.where(src_mask[r + patch // 2])[0]
        if len(c):
            sel = ys == r; u_src[sel] = (xs[sel] + patch / 2 - c[0]) / max(1, c[-1] - c[0])
    out = np.zeros((out_h + patch, out_w + patch, 3), np.float32)
    filled = np.zeros((out_h + patch, out_w + patch), bool)
    for ty in range(0, out_h, step):
        for tx in range(0, out_w, step):
            u = u_of_col(ty + patch / 2, tx + patch / 2)
            near = np.where(np.abs(u_src - u) < tol)[0]
            pool = near if len(near) > 20 else np.argsort(np.abs(u_src - u))[:200]
            pick = RNG.choice(pool, size=min(candidates, len(pool)), replace=False)
            tgt = out[ty:ty + patch, tx:tx + patch]; fm = filled[ty:ty + patch, tx:tx + patch]
            if not fm.any():
                k = pick[0]
            else:
                P = np.stack([src[ys[k]:ys[k] + patch, xs[k]:xs[k] + patch] for k in pick])
                d = ((P - tgt[None]) ** 2).sum(-1) * fm[None]
                e = d.reshape(len(pick), -1).sum(1)
                best = np.argsort(e)[: max(1, len(e) // 25)]
                k = pick[RNG.choice(best)]
            p = src[ys[k]:ys[k] + patch, xs[k]:xs[k] + patch].copy()
            take = np.ones((patch, patch), bool)
            if tx > 0:
                err = ((p[:, :overlap] - tgt[:, :overlap]) ** 2).sum(-1)
                take[:, :overlap] &= _min_cut_vertical(err)
            if ty > 0:
                err = ((p[:overlap] - tgt[:overlap]) ** 2).sum(-1).T
                take[:overlap] &= _min_cut_vertical(err).T
            take |= ~fm
            out[ty:ty + patch, tx:tx + patch] = np.where(take[..., None], p, tgt)
            filled[ty:ty + patch, tx:tx + patch] = True
    return out[:out_h, :out_w]


_LAMA = None


def lama_fill(rgb, hole):
    """LaMa (Suvorov et al. 2022) inpainting. rgb: HxWx3 float [0,1]; hole: HxW bool (True = synthesise)."""
    global _LAMA
    if _LAMA is None:
        import os, onnxruntime as ort
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        _LAMA = ort.InferenceSession(os.path.join(root, "models", "lama_fp32.onnx"), providers=["CPUExecutionProvider"])
    H, W = hole.shape
    # push-pull pre-fill so resampling never mixes black hole pixels into the context edge
    kn = (~hole).astype(np.float32)
    fill = rgb * kn[..., None]
    est = np.zeros_like(rgb); wsum = np.zeros(hole.shape, np.float32)
    for sig in (2, 6, 18, 54):
        bw = cv2.GaussianBlur(kn, (0, 0), sig)
        bc = cv2.GaussianBlur(fill, (0, 0), sig)
        take = (wsum < 1e-3) & (bw > 1e-3)
        est[take] = bc[take] / bw[take][:, None]; wsum[take] = 1
    est[wsum < 1e-3] = fill.sum((0, 1)) / max(1.0, kn.sum())
    rgb = np.where(hole[..., None], est, rgb)
    sc = 512 / max(H, W)
    h2, w2 = max(8, int(round(H * sc))), max(8, int(round(W * sc)))
    im = cv2.resize(rgb, (w2, h2), interpolation=cv2.INTER_AREA)
    mk = cv2.resize(hole.astype(np.float32), (w2, h2), interpolation=cv2.INTER_NEAREST)
    # pad to 512 by mirroring the context *and* its holes: a band of pure hole would make LaMa
    # treat the strip as a tiny island and fill it with a dark average
    def pad(x):
        while x.shape[0] < 512 or x.shape[1] < 512:
            x = cv2.copyMakeBorder(x, 0, max(0, min(512 - x.shape[0], x.shape[0] - 1)),
                                   0, max(0, min(512 - x.shape[1], x.shape[1] - 1)), cv2.BORDER_REFLECT)
        return x[:512, :512]
    im = pad(im); mk = pad(mk)
    im = im * (1 - mk[..., None])
    out = _LAMA.run(None, {"image": im.transpose(2, 0, 1)[None].astype(np.float32),
                           "mask": mk[None, None].astype(np.float32)})[0][0].transpose(1, 2, 0)
    if out.max() > 2:
        out = out / 255.0
    out = cv2.resize(np.clip(out[:h2, :w2], 0, 1), (W, H), interpolation=cv2.INTER_CUBIC)
    return np.where(hole[..., None], out, rgb)


def lama_extend(rgb, a, rows, W2, ox, half_width, cx):
    """Outpaint the garment downward in strips with LaMa; every strip sees the rows above it as context.

    Each strip is limited horizontally to the target silhouette (+ margin), so the hole LaMa must
    fill stays small and close to real fabric, which keeps colour, pattern and folds consistent.
    """
    h, w = a.shape
    big = np.zeros((h + rows, W2, 3), np.float32)
    known = np.zeros((h + rows, W2), bool)
    big[:h, ox:ox + w] = rgb
    known[:h, ox:ox + w] = cv2.erode((a > 0.9).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    known[h - 3:h] = False      # the photo's last rows are often soft/dark from the matte edge
    width = 2 * half_width(rows - 1)
    strip = int(max(20, min(rows, width * 0.14)))
    ctx = int(strip * 2.5)
    y = h
    while y < h + rows:
        y1 = min(h + rows, y + strip)
        hw = max(half_width(min(y1 - h, rows - 1)), half_width(max(0, y - h)))
        xa, xb = int(max(0, cx - hw - 6)), int(min(W2, cx + hw + 6))
        ya = max(0, y - ctx)
        sub, kn = big[ya:y1, xa:xb].copy(), known[ya:y1, xa:xb].copy()
        if kn.sum() > 50:
            # LaMa extrapolates badly at an image border (it paints a dark "floor"), so the strip is
            # sandwiched: context above, the hole, then the context mirrored below -> interpolation.
            c_img, c_kn = sub[: y - ya], kn[: y - ya]
            sand = np.concatenate([sub, c_img[::-1]], 0)
            sand_kn = np.concatenate([kn, c_kn[::-1]], 0)
            res = lama_fill(sand, ~sand_kn)[: y1 - ya]
            big[ya:y1, xa:xb] = np.where(kn[..., None], sub, res)
            known[y:y1, xa:xb] = True
        y = y1
    return big[h:]


def smoothstep(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def extend(rgb, a, rows, target_w, seated, skin_mask=None, synth="lama"):
    """Return (rgb, alpha) with `rows` synthesised rows of garment appended (canvas may widen)."""
    h, w = a.shape
    if rows <= 0:
        return rgb, a, 0
    # source: lower 40% of the garment, fully opaque, without skin/beard
    src_mask = (a > 0.98).copy(); src_mask[: int(h * 0.6)] = False
    if skin_mask is not None:
        src_mask &= ~skin_mask
    bottom = np.where(a[-1] > 0.5)[0]
    bl, br = bottom[0], bottom[-1]; bw = br - bl + 1
    W2 = int(max(w, target_w * 1.08)) + 8
    ox = (W2 - w) // 2
    cx = ox + (bl + br) / 2

    def half_width(y):   # garment half-width at synthesised row y (0 = first new row)
        k = y / max(1, rows - 1)
        if seated:
            return bw / 2 + (target_w / 2 - bw / 2) * smoothstep(k * 1.35)
        return bw / 2 * (1 + 0.05 * k)

    def u_of_col(y, x):
        hw = half_width(min(y, rows - 1))
        return float(np.clip((x - (cx - hw)) / (2 * hw), 0, 1))

    if synth == "lama":
        tex = lama_extend(rgb, a, rows, W2, ox, half_width, cx)
    else:
        tex = quilt(rgb, src_mask, rows, W2, u_of_col)
    yy, xx = np.mgrid[0:rows, 0:W2].astype(np.float32)
    k = yy / max(1, rows - 1)
    hw = np.vectorize(half_width)(np.arange(rows))[:, None].astype(np.float32)
    xn = (xx - cx) / hw
    alpha = np.clip((1 - np.abs(xn)) * hw * 0.25, 0, 1)
    if seated:   # rounded knees and a soft lower edge resting on the cushion
        knee = np.clip((k - 0.70) / 0.30, 0, 1)
        alpha *= np.clip((np.sqrt(np.clip(1 - knee ** 2, 0, 1)) - np.abs(xn) * knee) * 6, 0, 1)
    # drape shading: broad folds from the shoulders down to the lap, darker toward the floor
    fold_f = cv2.resize(RNG.random((1, 7)).astype(np.float32), (W2, 1), interpolation=cv2.INTER_CUBIC)[0]
    folds = 1 + 0.18 * (fold_f[None, :] - 0.5) * k
    shade = (1 - 0.14 * k) * folds
    shade *= 1 - 0.30 * k * np.clip(np.abs(xn) - 0.55, 0, 1) / 0.45        # turning away at the sides
    if seated:
        shade *= 1 - 0.25 * np.exp(-(xn / 0.12) ** 2) * smoothstep((k - 0.55) / 0.35)   # crossed legs crease
        shade *= 1 - 0.22 * smoothstep((k - 0.82) / 0.18) * (np.abs(xn) < 0.9)        # underside of the knees
    tex *= shade[..., None]
    out_rgb = np.zeros((h + rows, W2, 3), np.float32); out_a = np.zeros((h + rows, W2), np.float32)
    out_rgb[:h, ox:ox + w] = rgb; out_a[:h, ox:ox + w] = a
    # feathered seam: blend the first synthesised rows with the last photo rows
    seam = min(10, h // 10)
    out_rgb[h:] = tex; out_a[h:] = alpha
    wgt = np.linspace(0, 1, seam)[:, None, None]
    out_rgb[h - seam:h] = out_rgb[h - seam:h] * (1 - wgt) + tex[:seam] * wgt * (out_a[h - seam:h, :, None] > 0)
    out_a = cv2.GaussianBlur(out_a, (0, 0), 0.8)
    out_a[:h - 2, ox:ox + w] = np.maximum(out_a[:h - 2, ox:ox + w], a[:h - 2])
    return out_rgb, out_a, ox


def complete_side(rgb, a, face_cx, below_y=0):
    """The photo's frame cut the body along its left or right edge: rebuild the missing side.

    Target silhouette = union of the silhouette and its mirror about the face centre; LaMa fills the
    difference from the surrounding garment (sandwiched by a mirrored copy, so it interpolates).
    """
    h, w = a.shape
    right = (a[:, -4:].max(1) > 0.5).mean() > 0.2      # silhouette runs into the crop edge
    left = (a[:, :4].max(1) > 0.5).mean() > 0.2
    if not (left or right):
        return rgb, a, 0
    a = a.copy()
    if right:   # the last columns along the cut carry the photo's frame line: rebuild them too
        a[below_y:, -14:] = 0
    if left:
        a[below_y:, :14] = 0
    cx = int(round(face_cx))
    half = max(cx, w - cx)
    W2 = 2 * half + 8
    ox = W2 // 2 - cx
    R = np.zeros((h, W2, 3), np.float32); A = np.zeros((h, W2), np.float32)
    R[:, ox:ox + w] = rgb; A[:, ox:ox + w] = a
    A_t = np.maximum(A, A[:, ::-1])
    hole = (A_t > 0.5) & (A < 0.5)
    hole[:below_y] = False                       # head and turban are never mirrored
    known = cv2.erode((A > 0.9).astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    if hole.sum() < 20:
        return rgb, a, 0
    # mirrored copy of the garment as a guide beside the hole -> LaMa interpolates
    guide = np.concatenate([R, R[:, ::-1]], 1); gk = np.concatenate([known, known[:, ::-1]], 1)
    fill = lama_fill(guide, ~gk)[:, :W2]
    R = np.where(hole[..., None], fill, R)
    A = np.maximum(A, A_t * hole)
    # where the real and mirrored silhouettes meet, a 1-px column of partial alpha would let the
    # room shine through as a bright line: close it
    closed = cv2.morphologyEx(A, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    A[below_y:] = np.maximum(A[below_y:], closed[below_y:])
    return R, A, ox
