"""Render the high-fidelity hero frame (shot S15): five people inside the majlis.

Everything happens in linear light and in one physical space (metres):
  * the room comes from scene.py (ray-cast geometry, PBR-ish albedo, point lights);
  * each person is a cut-out billboard placed at a real (x, head height, depth), so size and
    perspective follow the camera; seated bodies are extended down to the cushion;
  * people are re-lit by the *same* lights as the room (cylindrical normals, inverse-square
    falloff, warm colour temperature), get rim light from lights behind them and light wrap;
  * people cast real shadows: for every light and every room pixel we test whether the
    segment to the light crosses a person's billboard (soft penumbra), plus contact occlusion;
  * camera finish: depth of field from the depth map, bloom/halation, filmic tone curve,
    grade, vignette, lens softness and luminance-dependent grain applied to the whole frame.

Usage (from the project root):  python tools/composite/render_hero.py
Outputs: renders/hero_S15.png, renders/hero_S15.jpg, renders/debug/hero_*.jpg
"""
import json, os, sys
import numpy as np, cv2

sys.path.insert(0, os.path.dirname(__file__))
import scene as S
import garment

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CUT = os.path.join(ROOT, "renders", "cutouts")
OUTD = os.path.join(ROOT, "renders")
DBG = os.path.join(OUTD, "debug")
RNG = np.random.default_rng(7)

FACE_REAL_H = 0.27        # metres covered by the face boxes in cutout_hints.json
SEATED_HEAD_Y = S.SEAT_Y + 0.80
SHEIKH_Z = S.ZW - 0.55
PEOPLE = [  # id, x (m, +x = screen right), z (m), head-centre height (m), skin albedo (linear luma), cut rows, seated
    dict(id="ibrahim_niass",       x=1.72,  z=SHEIKH_Z, y=SEATED_HEAD_Y, skin=0.085, keep=850, seated=True),
    dict(id="mohamedou_nahwi",     x=1.02,  z=SHEIKH_Z, y=SEATED_HEAD_Y, skin=0.20,  keep=None, seated=True),
    dict(id="mohamed_hafiz_nahwi", x=-1.02, z=SHEIKH_Z, y=SEATED_HEAD_Y, skin=0.23,  keep=335, seated=True),
    dict(id="khalil_nahwi",        x=-1.72, z=SHEIKH_Z, y=SEATED_HEAD_Y, skin=0.17,  keep=None, seated=True),
    dict(id="mohamed_mushri",      x=-0.08, z=2.25,     y=1.63,          skin=0.10,  keep=None, seated=False),
]
FOCUS_Z, N_STOP = 2.3, 5.6   # focus on Mushri; sheikhs fall slightly soft
HERO_CAM = dict(cam=[0, 1.55, 0], pitch_deg=-3.0, hfov_deg=50)   # standing eye level: frame cuts Mushri at the waist
SENSOR_W = 0.0249


def coc_px(z):
    f = 0.0249 / 2 / np.tan(S.HFOV / 2)          # focal length that gives the chosen FOV on Super35
    c = f * f / (N_STOP * (FOCUS_Z - f)) * np.abs(z - FOCUS_Z) / np.maximum(z, 1e-3)
    return c * S.W / SENSOR_W                      # blur-circle diameter in pixels


def disc(d):
    r = max(1, int(round(d / 2)))
    k = np.zeros((2 * r + 1, 2 * r + 1), np.float32)
    cv2.circle(k, (r, r), r, 1.0, -1, cv2.LINE_AA)
    return k / k.sum()


def defocus(img, coc):
    """Depth-dependent lens blur: blend of disc-kernel (bokeh) blurs chosen per pixel by circle of confusion."""
    out = img.copy()
    levels = [1.5, 3, 6, 11, 18, 28, 40]
    prev = img
    for d in levels:
        m = np.clip((coc - d * 0.6) / (d * 0.5), 0, 1).astype(np.float32)
        if not (m > 0.01).any():
            break
        bl = cv2.filter2D(img, -1, disc(d), borderType=cv2.BORDER_REFLECT)
        m = cv2.GaussianBlur(m, (0, 0), max(1.0, d / 3))[..., None]
        out = out * (1 - m) + bl * m
    return out


def luma(x):
    return x[..., 0] * 0.2126 + x[..., 1] * 0.7152 + x[..., 2] * 0.0722


def colorize_mono(rgb, a):
    """Old monochrome photo -> plausible colour: dark skin, white garments (from the approved group image)."""
    lab = cv2.cvtColor((rgb * 255).astype(np.uint8), cv2.COLOR_RGB2LAB).astype(np.float32)
    L = lab[..., 0] / 255
    skin_w = np.clip((0.62 - L) / 0.25, 0, 1)                  # dark tones = skin
    a_ch = 128 + skin_w * 13 + (1 - skin_w) * 1.5
    b_ch = 128 + skin_w * 19 + (1 - skin_w) * 5
    lab[..., 1], lab[..., 2] = a_ch, b_ch
    lab[..., 0] = np.clip((lab[..., 0] - 10) * 1.08, 0, 255)  # lift the faded black point of the print
    return cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2RGB).astype(np.float32) / 255


def smoothstep(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def extend_body(rgb, a, rows, target_w, lap):
    """Continue the garment below the cut-out (ping-pong sampling of the lowest band, flaring for a seated lap)."""
    h, w = a.shape
    band_h = max(10, h // 7)
    ys = np.where(a[-band_h:].max(1) > 0.5)[0]
    band = slice(h - band_h, h)
    brgb, ba = rgb[band], a[band]
    cols = np.where(ba[-1] > 0.5)[0]
    if len(cols) < 4:
        return rgb, a
    bw = cols[-1] - cols[0] + 1; bc = (cols[0] + cols[-1]) / 2
    W2 = int(max(w, target_w * 1.1)) + 4
    out_rgb = np.zeros((h + rows, W2, 3), np.float32); out_a = np.zeros((h + rows, W2), np.float32)
    ox = (W2 - w) // 2
    out_rgb[:h, ox:ox + w] = rgb; out_a[:h, ox:ox + w] = a
    folds = cv2.resize(RNG.random((1, 9)).astype(np.float32), (W2, 1), interpolation=cv2.INTER_CUBIC)[0]
    folds2 = cv2.resize(RNG.random((1, 23)).astype(np.float32), (W2, 1), interpolation=cv2.INTER_CUBIC)[0]
    for i in range(rows):
        k = i / max(1, rows - 1)
        j = i % (2 * band_h); j = band_h - 1 - j if j < band_h else j - band_h   # ping-pong
        sf = 1 + (target_w / bw - 1) * smoothstep(k * (1.5 if lap else 1.0))
        new_w = max(2, int(round(w * sf)))
        r = cv2.resize(brgb[j:j + 1], (new_w, 1), interpolation=cv2.INTER_LINEAR)[0]
        ra = cv2.resize(ba[j:j + 1], (new_w, 1), interpolation=cv2.INTER_LINEAR)[0]
        x0 = int(round(ox + bc - bc * sf))
        xs0, xs1 = max(0, x0), min(W2, x0 + new_w)
        r, ra = r[xs0 - x0: xs0 - x0 + xs1 - xs0], ra[xs0 - x0: xs0 - x0 + xs1 - xs0]
        shade_ = (1 - 0.22 * k) * (0.90 + 0.16 * folds[xs0:xs1] + 0.06 * folds2[xs0:xs1])
        if lap and k > 0.55:   # crossed legs: a soft crease in the middle of the lap
            xx = (np.arange(xs0, xs1) - (ox + bc)) / (target_w / 2)
            shade_ *= 1 - 0.22 * np.exp(-(xx / 0.10) ** 2) * smoothstep((k - 0.55) / 0.3)
        out_rgb[h + i, xs0:xs1] = r * shade_[:, None]
        aa = ra.copy()
        if lap:
            xx = (np.arange(xs0, xs1) - (ox + bc)) / (target_w / 2)
            edge = np.sqrt(np.clip(1 - ((k - 0.62) / 0.38) ** 2, 0, 1)) if k > 0.62 else 1.0
            aa = np.minimum(aa, np.clip((edge - np.abs(xx)) * 12, 0, 1))
        out_a[h + i, xs0:xs1] = aa
    out_a[h - 3:] = cv2.GaussianBlur(out_a[h - 3:], (0, 0), 1.2)
    return out_rgb, out_a


def place(p, meta):
    bgra = cv2.imread(os.path.join(CUT, p["id"] + ".png"), cv2.IMREAD_UNCHANGED)
    rgb = cv2.cvtColor(bgra[..., :3], cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    a = bgra[..., 3].astype(np.float32) / 255
    if p["keep"]:
        rgb, a = rgb[: p["keep"]], a[: p["keep"]]
    if p["id"] == "ibrahim_niass":
        rgb = colorize_mono(rgb, a)
    fx, fy, fw, fh = meta["face"]
    if not p["seated"]:
        rgb, a, ox_s = garment.complete_side(rgb, a, fx + fw / 2, below_y=int(fy + fh * 0.95))
        fx += ox_s
    (u, v), zc = S.project(np.array([p["x"], p["y"], p["z"]]))
    sc = FACE_REAL_H * S.F_PX / zc / fh
    interp = cv2.INTER_AREA if sc < 1 else cv2.INTER_CUBIC
    rgb = cv2.resize(rgb, None, fx=sc, fy=sc, interpolation=interp); a = cv2.resize(a, None, fx=sc, fy=sc, interpolation=interp)
    fcx, fcy = (fx + fw / 2) * sc, (fy + fh / 2) * sc
    top, left = v - fcy, u - fcx
    h = a.shape[0]
    if p["seated"]:
        (_, lap_v), _ = S.project(np.array([p["x"], S.SEAT_Y + 0.03, p["z"] - 0.30]))
        rows = int(lap_v - (top + h))
        lap_w = 0.88 * S.F_PX / zc
        if rows > 0:
            rgb, a, ox = garment.extend(rgb, a, rows, lap_w, seated=True)
            left -= ox
    else:
        rows = int(S.H + 20 - (top + h))
        if rows > 0:
            cols = np.where(a[-1] > 0.5)[0]
            rgb, a, ox = garment.extend(rgb, a, rows, (cols[-1] - cols[0]) * 1.04, seated=False)
            left -= ox
    # full-frame layers
    L_rgb = np.zeros((S.H, S.W, 3), np.float32); L_a = np.zeros((S.H, S.W), np.float32)
    t, l = int(round(top)), int(round(left))
    y0, x0 = max(0, t), max(0, l); y1, x1 = min(S.H, t + a.shape[0]), min(S.W, l + a.shape[1])
    if y1 > y0 and x1 > x0:
        L_rgb[y0:y1, x0:x1] = rgb[y0 - t:y1 - t, x0 - l:x1 - l]; L_a[y0:y1, x0:x1] = a[y0 - t:y1 - t, x0 - l:x1 - l]
    face_box = (int(l + fx * sc), int(t + fy * sc), int(fw * sc), int(fh * sc))
    return dict(rgb=L_rgb, a=L_a, z=p["z"], face=face_box, cfg=p)


def billboard_world(L, z):
    """World coordinates of every pixel of a billboard at depth z (camera-space depth ~ world z)."""
    py, px = np.mgrid[0:S.H, 0:S.W].astype(np.float32)
    nx = (px + 0.5) / S.W * 2 - 1; ny = 1 - (py + 0.5) / S.H * 2
    d = S._rot(np.stack([nx * S._tan_h, ny * S._tan_v, np.ones_like(nx)], -1))
    t = (z - S.CAM[2]) / d[..., 2]
    return S.CAM + d * t[..., None]


def shadow_visibility(P, layers, light_pos, light_r=0.12):
    vis = np.ones(P.shape[:2], np.float32)
    for L in layers:
        zp = L["z"]
        Sz = P[..., 2]
        crosses = (Sz - zp) * (light_pos[2] - zp) < 0
        tq = (zp - light_pos[2]) / np.where(np.abs(Sz - light_pos[2]) < 1e-6, 1e-6, Sz - light_pos[2])
        Q = light_pos + (P - light_pos) * tq[..., None]
        (uv), _ = S.project(Q)
        # soft penumbra: blur grows with receiver distance behind the occluder
        dist = np.linalg.norm(P - Q, axis=-1); dl = np.linalg.norm(Q - light_pos, axis=-1)
        sig = np.clip(S.F_PX / zp * light_r * dist / np.maximum(dl, 1e-3) * 0.5, 0.8, 40)
        a_s = L["a_soft"]; a_b = L["a_blur"]
        mx = np.clip(uv[..., 0], 0, S.W - 1).astype(np.float32); my = np.clip(uv[..., 1], 0, S.H - 1).astype(np.float32)
        occ_s = cv2.remap(a_s, mx, my, cv2.INTER_LINEAR); occ_b = cv2.remap(a_b, mx, my, cv2.INTER_LINEAR)
        mix = np.clip((sig - 2) / 18, 0, 1)
        occ = (occ_s * (1 - mix) + occ_b * mix) * crosses
        inside = (uv[..., 0] >= 0) & (uv[..., 0] < S.W) & (uv[..., 1] >= 0) & (uv[..., 1] < S.H)
        vis *= 1 - 0.92 * occ * inside
    return vis


def person_light(L):
    """Irradiance on the person from the room lights, using a per-row cylindrical normal."""
    a = L["a"]; Pw = billboard_world(a, L["z"])
    rows = np.where(a.max(1) > 0.3)[0]
    nx = np.zeros_like(a)
    for r in rows:
        c = np.where(a[r] > 0.3)[0]
        if len(c) > 1:
            cx, hw = (c[0] + c[-1]) / 2, max(1, (c[-1] - c[0]) / 2)
            nx[r] = np.clip((np.arange(S.W) - cx) / hw, -0.95, 0.95)
    nx = cv2.GaussianBlur(nx, (0, 0), 6)
    nz = -np.sqrt(1 - nx ** 2)
    n = np.dstack([nx * 0.85, np.full_like(nx, 0.18), nz]); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    E = np.tile(S.AMBIENT * 1.6, (S.H, S.W, 1)).astype(np.float32)
    rim = np.zeros((S.H, S.W, 3), np.float32)
    # edge band (inside the silhouette) and its outward direction
    ab = cv2.GaussianBlur(a, (0, 0), 3)
    gx = cv2.Sobel(ab, cv2.CV_32F, 1, 0, ksize=5); gy = cv2.Sobel(ab, cv2.CV_32F, 0, 1, ksize=5)
    gn = np.sqrt(gx ** 2 + gy ** 2) + 1e-6
    band = np.clip(a - cv2.erode(a, np.ones((9, 9), np.uint8)), 0, 1) * a
    for pos, col, inten in S.LIGHTS:
        E += S.irradiance(Pw, n, pos, col, inten)
        if pos[2] > L["z"] + 0.02:   # light behind the person -> rim
            (lu, lv), _ = S.project(pos)
            py, px = np.mgrid[0:S.H, 0:S.W].astype(np.float32)
            dx, dy = lu - px, lv - py; dn = np.sqrt(dx ** 2 + dy ** 2) + 1e-6
            facing = np.clip((-gx * dx - gy * dy) / (gn * dn), 0, 1)
            d2 = max(0.2, float(((pos - np.array([L["cfg"]["x"], L["cfg"]["y"], L["z"]])) ** 2).sum()))
            rim += (band * facing ** 1.5 * inten / d2 * 0.45)[..., None] * col
    return E, rim


def filmic(x):
    a, b, c, d, e = 2.51, 0.03, 2.43, 0.59, 0.14   # ACES approximation
    return np.clip((x * (a * x + b)) / (x * (c * x + d) + e), 0, 1)


def main(people=None, name="hero_S15"):
    people = people or PEOPLE
    os.makedirs(DBG, exist_ok=True)
    metas = json.load(open(os.path.join(CUT, "cutouts.json"), encoding="utf-8"))
    g = S.render_plate()
    layers = [place(p, metas[p["id"]]) for p in people]
    for L in layers:
        L["a_soft"] = cv2.GaussianBlur(L["a"], (0, 0), 1.5); L["a_blur"] = cv2.GaussianBlur(L["a"], (0, 0), 14)

    # ---- room, shadowed by the people
    vis = [shadow_visibility(g["P"], layers, pos) for pos, _, _ in S.LIGHTS]
    room = S.shade(g, vis)
    # contact occlusion under each seated lap / around feet
    Pw = g["P"]
    for L in layers:
        c = L["cfg"]
        if c["seated"]:
            dx = (Pw[..., 0] - c["x"]) / 0.50; dz = (Pw[..., 2] - (c["z"] - 0.18)) / 0.42
            near_seat = np.exp(-np.maximum(np.abs(Pw[..., 1] - S.SEAT_Y) - 0.02, 0) / 0.05)
            room *= (1 - 0.55 * np.exp(-(dx ** 2 + dz ** 2) * 2.2) * near_seat)[..., None]
            dxw = (Pw[..., 0] - c["x"]) / 0.42; dyw = (Pw[..., 1] - 0.55) / 0.45
            on_back = (g["kind"] == 4) | (g["kind"] == 1)
            room *= (1 - 0.35 * np.exp(-(dxw ** 2 + dyw ** 2) * 1.8) * on_back)[..., None]
    room = S.lantern_sprites(room)

    # ---- depth of field on the room
    depth = np.minimum(g["t"], 50).astype(np.float32)
    coc = coc_px(depth)
    room_dof = defocus(room, coc)
    frame = room_dof
    room_wrap = cv2.GaussianBlur(room, (0, 0), 18)

    # ---- people, back to front
    for L in sorted(layers, key=lambda l: -l["z"]):
        c = L["cfg"]; a = L["a"]
        lin = S.srgb_to_lin(L["rgb"])
        fx, fy, fw, fh = L["face"]
        core = lin[fy + int(fh * .35): fy + int(fh * .70), fx + int(fw * .28): fx + int(fw * .72)]
        ca = a[fy + int(fh * .35): fy + int(fh * .70), fx + int(fw * .28): fx + int(fw * .72)]
        skin_now = (luma(core) * ca).sum() / max(ca.sum(), 1)
        alb = lin * np.clip(c["skin"] / max(skin_now, 1e-4), 0.25, 4.0)
        alb = np.where(alb < 0.5, alb, 0.5 + 0.3 * (1 - np.exp(-(alb - 0.5) / 0.3)))   # white cloth tops out ~0.8
        E, rim = person_light(L)
        col = alb * E + rim * np.clip(alb.mean(-1, keepdims=True) * 2.5 + 0.25, 0, 1.2)
        band_out = np.clip(cv2.GaussianBlur(a, (0, 0), 4) - a, 0, 1)
        band_in = np.clip(a - cv2.GaussianBlur(cv2.erode(a, np.ones((7, 7), np.uint8)), (0, 0), 2), 0, 1)
        col += room_wrap * band_in[..., None] * 0.35                          # light wrap from the room
        sig = max(0.35, float(coc_px(np.array(L["z"] - S.CAM[2]))) / 2.2)
        col_b = cv2.GaussianBlur(col * a[..., None], (0, 0), sig); a_b = cv2.GaussianBlur(a, (0, 0), sig)
        frame = col_b + frame * (1 - a_b[..., None])

    # ---- camera finish
    exposure = 2.35
    x = frame * exposure
    bright = np.clip(luma(x) - 0.9, 0, None)[..., None] * x / (luma(x)[..., None] + 1e-4)
    bloom = sum(cv2.GaussianBlur(bright, (0, 0), s) * wgt for s, wgt in ((4, 0.35), (16, 0.35), (48, 0.3)))
    hal = cv2.GaussianBlur(bright[..., 0], (0, 0), 10)
    x = x + bloom * 0.55; x[..., 0] += hal * 0.18
    x = filmic(x)
    srgb = S.lin_to_srgb(x)
    # grade: gentle warm mids, slightly cooler deep shadows, soft contrast
    lum = luma(srgb)[..., None]
    srgb = srgb + (np.array([0.012, 0.004, -0.012]) * np.clip(1 - np.abs(lum - 0.5) * 2, 0, 1)
                   + np.array([-0.006, 0.0, 0.010]) * np.clip(1 - lum * 4, 0, 1))
    yy, xx = np.mgrid[0:S.H, 0:S.W]
    r = np.sqrt(((xx - S.W / 2) / (S.W / 2)) ** 2 + ((yy - S.H / 2) / (S.H / 2)) ** 2)
    srgb *= (1 - 0.22 * np.clip(r - 0.45, 0, 1) ** 1.6)[..., None]
    # lens: tiny lateral chromatic aberration + MTF softness
    shift = 0.6
    M = lambda s: np.float32([[1 + s / S.W, 0, -s / 2], [0, 1 + s / S.H, -s / 2 * S.H / S.W]])
    srgb[..., 0] = cv2.warpAffine(srgb[..., 0], M(shift), (S.W, S.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    srgb[..., 2] = cv2.warpAffine(srgb[..., 2], M(-shift), (S.W, S.H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    srgb = cv2.GaussianBlur(srgb, (0, 0), 0.55)
    # film grain, stronger in the mid-tones, identical for room and people
    gr = RNG.normal(0, 1, (S.H, S.W)).astype(np.float32)
    gr = cv2.GaussianBlur(gr, (0, 0), 0.7) * 1.4
    lum = luma(srgb)
    srgb += (gr * 0.018 * (0.35 + np.sqrt(np.clip(lum * (1 - lum) * 4, 0, 1))))[..., None]
    out = (np.clip(srgb, 0, 1) * 255 + 0.5).astype(np.uint8)
    bgr = cv2.cvtColor(out, cv2.COLOR_RGB2BGR)
    cv2.imwrite(os.path.join(OUTD, name + ".png"), bgr)
    cv2.imwrite(os.path.join(OUTD, name + ".jpg"), bgr, [cv2.IMWRITE_JPEG_QUALITY, 93])
    # QC crops of every face at 2x
    crops = []
    for L in layers:
        fx, fy, fw, fh = L["face"]
        pad = int(fh * 0.6)
        c = bgr[max(0, fy - pad): fy + fh + pad, max(0, fx - pad): fx + fw + pad]
        crops.append(cv2.resize(c, (320, int(320 * c.shape[0] / c.shape[1]))))
    hmax = max(c.shape[0] for c in crops)
    crops = [cv2.copyMakeBorder(c, 0, hmax - c.shape[0], 0, 4, cv2.BORDER_CONSTANT) for c in crops]
    cv2.imwrite(os.path.join(DBG, name + "_faces.jpg"), np.hstack(crops), [cv2.IMWRITE_JPEG_QUALITY, 92])
    print("done", [(L["cfg"]["id"], L["face"]) for L in layers])


if __name__ == "__main__":
    S.set_camera(**{"cam": HERO_CAM["cam"]}, pitch_deg=HERO_CAM["pitch_deg"], hfov_deg=HERO_CAM["hfov_deg"])
    # soft frontal key from the audience side (a large warm bounce), so the reciter's face reads
    S.LIGHTS.append((np.array([0.9, 2.1, 0.6]), np.array([1.0, 0.80, 0.62]), 0.55))
    main()
