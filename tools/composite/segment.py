"""Cut each person out of their reference photo with a soft, clean alpha matte.

Pipeline per reference (OpenCV + NumPy only, no network models):
  1. GrabCut seeded with a person rectangle + definite fg/bg boxes (cutout_hints.json)
     + the face box (from the hints) as definite foreground.
  2. Keep the largest connected component, fill holes.
  3. Guided-filter alpha refinement at full resolution (soft edges on turbans/beards).
  4. Edge colour decontamination: estimate the local background colour and remove it
     from semi-transparent edge pixels, so no halo of the old backdrop survives.

Output: renders/cutouts/<id>.png (RGBA, cropped) + renders/debug/<id>_check.jpg
Usage:  python tools/composite/segment.py            (run from the project root)
"""
import json, os, sys
import numpy as np, cv2

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUT, DBG = os.path.join(ROOT, "renders", "cutouts"), os.path.join(ROOT, "renders", "debug")


def guided_filter(I, p, r, eps):
    """He et al. guided filter; I: HxWx3 float guide in [0,1], p: HxW float."""
    def box(x):
        return cv2.boxFilter(x, -1, (2 * r + 1, 2 * r + 1), normalize=True, borderType=cv2.BORDER_REFLECT)
    mean_I = box(I); mean_p = box(p)
    cov_Ip = box(I * p[..., None]) - mean_I * mean_p[..., None]
    var = np.empty(I.shape[:2] + (3, 3), np.float32)
    for i in range(3):
        for j in range(3):
            var[..., i, j] = box(I[..., i] * I[..., j]) - mean_I[..., i] * mean_I[..., j]
    var += eps * np.eye(3, dtype=np.float32)
    a = np.linalg.solve(var, cov_Ip[..., None])[..., 0]
    b = mean_p - (a * mean_I).sum(-1)
    return (box(a) * I).sum(-1) + box(b)


def largest_component(mask):
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), 8)
    if n <= 1:
        return mask
    k = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    m = (lab == k).astype(np.uint8)
    # fill interior holes
    inv = 1 - m
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(inv, 4)
    h, w = m.shape
    for i in range(1, n2):
        x, y, ww, hh, area = st2[i]
        if x > 0 and y > 0 and x + ww < w and y + hh < h:
            m[lab2 == i] = 1
    return m


_U2 = None


def u2net_prob(bgr):
    """Person probability map from U^2-Net (human segmentation), same size as the input."""
    global _U2
    if _U2 is None:
        import onnxruntime as ort
        _U2 = ort.InferenceSession(os.path.join(ROOT, "models", "u2net_human_seg.onnx"), providers=["CPUExecutionProvider"])
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32)
    x = cv2.resize(rgb, (320, 320), interpolation=cv2.INTER_AREA)
    x = x / max(1.0, x.max())
    x = (x - np.array([0.485, 0.456, 0.406], np.float32)) / np.array([0.229, 0.224, 0.225], np.float32)
    out = _U2.run(None, {_U2.get_inputs()[0].name: x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0]
    out = (out - out.min()) / max(1e-6, out.max() - out.min())
    return cv2.resize(out, (bgr.shape[1], bgr.shape[0]), interpolation=cv2.INTER_CUBIC)


def face_box(h, s):
    """Face box [x, y, w, h] from the hints (OpenCV 5 ships no Haar cascades), scaled by s."""
    if "face" not in h:
        return None
    x0, y0, x1, y1 = h["face"]
    return [int(x0 * s), int(y0 * s), int((x1 - x0) * s), int((y1 - y0) * s)]


def segment(pid, h):
    img = cv2.imread(os.path.join(ROOT, h["src"]), cv2.IMREAD_COLOR)
    for x0, y0, x1, y1 in h.get("inpaint", []):  # remove watermarks / burned-in text
        m_in = np.zeros(img.shape[:2], np.uint8); m_in[y0:y1, x0:x1] = 255
        img = cv2.inpaint(img, m_in, 9, cv2.INPAINT_TELEA)
    img = img[: h["crop_bottom"]]
    H, W = img.shape[:2]
    s = min(1.0, 900 / max(H, W))
    small = cv2.resize(img, (int(W * s), int(H * s)), interpolation=cv2.INTER_AREA)
    sc = lambda b: [int(round(v * s)) for v in b]
    face = face_box(h, s)

    m = np.full(small.shape[:2], cv2.GC_BGD, np.uint8)
    x0, y0, x1, y1 = sc(h["rect"]); m[y0:y1, x0:x1] = cv2.GC_PR_FGD
    if h.get("u2net", True):  # learned person prior inside the rectangle drives the GrabCut seeds
        rx0, ry0, rx1, ry1 = x0, y0, min(x1, small.shape[1]), min(y1, small.shape[0])
        pr = u2net_prob(small[ry0:ry1, rx0:rx1])
        sub = m[ry0:ry1, rx0:rx1]
        sub[pr < 0.5] = cv2.GC_PR_BGD
        sub[pr < 0.06] = cv2.GC_BGD
        sub[pr > 0.97] = cv2.GC_FGD
        np.save(os.path.join(DBG, pid + "_u2.npy"), pr.astype(np.float16))
    for b in h.get("bg", []):
        a0, b0, a1, b1 = sc(b); m[b0:b1, a0:a1] = cv2.GC_BGD
    for b in h.get("fg", []):
        a0, b0, a1, b1 = sc(b); m[b0:b1, a0:a1] = cv2.GC_FGD
    if "luma_bg" in h:  # dark stage backdrops: anything very dark outside the face is background
        x0, y0, x1, y1 = sc(h["luma_bg"]["region"])
        dark = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY) < h["luma_bg"]["below"]
        sel = np.zeros_like(dark); sel[y0:y1, x0:x1] = True
        if "face" in h:
            f0, g0, f1, g1 = sc(h["face"]); sel[g0:g1, f0:f1] = False
        m[dark & sel] = cv2.GC_BGD
    if face is not None:
        fx, fy, fw, fh = face
        m[fy + fh // 6: fy + fh - fh // 8, fx + fw // 6: fx + fw - fw // 6] = cv2.GC_FGD
    bgm, fgm = np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64)
    cv2.grabCut(small, m, None, bgm, fgm, 8, cv2.GC_INIT_WITH_MASK)
    hard = np.where((m == cv2.GC_FGD) | (m == cv2.GC_PR_FGD), 1, 0).astype(np.uint8)
    if h.get("u2net", True):  # GrabCut can only remove what U^2-Net is unsure of, and keeps what it is sure of
        u2 = np.zeros(small.shape[:2], np.float32); u2[ry0:ry1, rx0:rx1] = pr
        seeds_bg = np.zeros_like(hard, bool)
        for bb in h.get("bg", []):
            a0, b0, a1, b1 = sc(bb); seeds_bg[b0:b1, a0:a1] = True
        hard = (((hard > 0) & (u2 > 0.35)) | (u2 > 0.85)).astype(np.uint8)
        hard[seeds_bg] = 0
        if face is not None:
            fx, fy, fw, fh = face
            hard[fy + fh // 6: fy + fh - fh // 8, fx + fw // 6: fx + fw - fw // 6] = 1
    hard = cv2.morphologyEx(hard, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    hard = largest_component(hard)
    hard = cv2.resize(hard.astype(np.float32), (W, H), interpolation=cv2.INTER_LINEAR)

    # soft alpha: guided filter on a band around the edge
    I = img.astype(np.float32) / 255
    r = max(4, int(min(H, W) / 160))
    alpha = np.clip(guided_filter(I, hard, r, 1e-3), 0, 1)
    core = cv2.erode((hard > 0.5).astype(np.uint8), np.ones((2 * r + 1,) * 2, np.uint8))
    outside = cv2.dilate((hard > 0.5).astype(np.uint8), np.ones((4 * r + 1,) * 2, np.uint8)) == 0
    alpha[core > 0] = 1; alpha[outside] = 0
    # seeded background stays background after refinement (the guided filter can bleed into it)
    kill = np.zeros((H, W), bool)
    for x0, y0, x1, y1 in h.get("bg", []):
        kill[y0:y1, x0:x1] = True
    if "luma_bg" in h:
        x0, y0, x1, y1 = h["luma_bg"]["region"]
        sel = np.zeros((H, W), bool); sel[y0:y1, x0:x1] = True
        if "face" in h:
            f0, g0, f1, g1 = h["face"]; sel[g0:g1, f0:f1] = False
        dark_full = sel & (cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) < h["luma_bg"]["below"])
        if h.get("u2net", True):  # dark skin / neck shadow that U^2-Net calls person is not backdrop
            dark_full &= cv2.resize(u2, (W, H), interpolation=cv2.INTER_LINEAR) < 0.5
        kill |= dark_full
    kill = cv2.GaussianBlur(kill.astype(np.float32), (0, 0), 1.2) > 0.3
    alpha[kill] = 0
    if h.get("choke"):
        alpha = cv2.erode(alpha, np.ones((2 * h["choke"] + 1,) * 2, np.uint8))
        alpha = cv2.GaussianBlur(alpha, (0, 0), 0.8)
    alpha = np.where(alpha < 0.04, 0, np.where(alpha > 0.97, 1, alpha)).astype(np.float32)

    # colour decontamination: F = (I - (1-a) B) / a with B = local background colour
    bgw = (alpha < 0.02).astype(np.float32)
    k = (0, 0); sig = max(8, r * 4)
    B = cv2.GaussianBlur(I * bgw[..., None], k, sig) / (cv2.GaussianBlur(bgw, k, sig)[..., None] + 1e-4)
    fgw = (alpha > 0.98).astype(np.float32)
    Fin = cv2.GaussianBlur(I * fgw[..., None], k, sig / 2) / (cv2.GaussianBlur(fgw, k, sig / 2)[..., None] + 1e-4)
    a3 = alpha[..., None]
    F = np.where(a3 > 0.05, (I - (1 - a3) * B) / np.maximum(a3, 0.05), Fin)
    edge = ((alpha > 0) & (alpha < 1))[..., None]
    F = np.where(edge, np.clip(0.6 * F + 0.4 * Fin * (F.mean(-1, keepdims=True) / (Fin.mean(-1, keepdims=True) + 1e-4)), 0, 1), I)

    if h.get("despill"):  # remove the backdrop's colour cast from a band along the edge
        lab = cv2.cvtColor((F * 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)
        bg_ab = cv2.cvtColor((I * 255).astype(np.uint8), cv2.COLOR_BGR2LAB).astype(np.float32)[alpha < 0.02][:, 1:].mean(0) - 128
        d = bg_ab / (np.linalg.norm(bg_ab) + 1e-6)
        band = cv2.dilate(((alpha > 0) & (alpha < 1)).astype(np.uint8), np.ones((4 * r + 1,) * 2, np.uint8)) > 0
        ab = lab[..., 1:] - 128
        proj = np.clip((ab * d).sum(-1), 0, None)
        ab[band] -= proj[band][:, None] * d
        lab[..., 1:] = ab + 128
        F = cv2.cvtColor(np.clip(lab, 0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR).astype(np.float32) / 255

    ys, xs = np.where(alpha > 0)
    bx0, by0, bx1, by1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
    rgba = np.dstack([(F * 255).astype(np.uint8), (alpha * 255).astype(np.uint8)])[by0:by1, bx0:bx1]
    meta = {"src_box": [int(bx0), int(by0), int(bx1), int(by1)], "size": [int(bx1 - bx0), int(by1 - by0)]}
    if face is not None:
        fx, fy, fw, fh = [int(v / s) for v in face]
        meta["face"] = [fx - int(bx0), fy - int(by0), fw, fh]
    cv2.imwrite(os.path.join(OUT, pid + ".png"), rgba)

    # debug: over magenta and over mid-grey, side by side
    def over(c):
        bgc = np.zeros_like(F); bgc[:] = c
        return ((F * a3 + bgc * (1 - a3)) * 255).astype(np.uint8)[by0:by1, bx0:bx1]
    dbg = np.hstack([over((1, 0, 1)), over((0.45, 0.45, 0.45))])
    cv2.imwrite(os.path.join(DBG, pid + "_check.jpg"), dbg, [cv2.IMWRITE_JPEG_QUALITY, 88])
    return meta


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); os.makedirs(DBG, exist_ok=True)
    hints = json.load(open(os.path.join(os.path.dirname(__file__), "cutout_hints.json"), encoding="utf-8"))
    only = sys.argv[1:]
    metas = {}
    meta_path = os.path.join(OUT, "cutouts.json")
    if os.path.exists(meta_path):
        metas = json.load(open(meta_path, encoding="utf-8"))
    for pid, h in hints.items():
        if pid.startswith("_") or (only and pid not in only):
            continue
        metas[pid] = segment(pid, h)
        print(pid, metas[pid])
    json.dump(metas, open(meta_path, "w", encoding="utf-8"), indent=1)
