"""Physically-projected majlis plate.

A tiny vectorised ray caster (NumPy) renders the room in *linear light*:
camera -> back wall / floor / cushion boxes, lit by point lights with inverse-square
falloff and Lambert shading, plus ambient occlusion terms and procedural PBR-ish albedo
textures (lime plaster, hand-knotted carpet, leather cushions, carved wooden lattice).
Everything is in metres so people can later be placed at real positions and get the
correct size and perspective.
"""
import numpy as np, cv2

W, H = 1920, 1080
CAM = np.array([0.0, 1.25, 0.0])           # camera position (m)
PITCH = np.radians(-3.5)                   # look slightly down
HFOV = np.radians(50.0)                    # ~40mm on Super35
ZW = 5.40                                  # back wall depth
SEAT_Y, SEAT_D = 0.14, 0.95                # floor mattress height / depth from wall
BACK_D, BACK_Y0, BACK_Y1 = 0.30, 0.14, 0.62  # back cushions against the wall
GAP = 0.78                                 # half-width of the central aisle (no cushions)
ROW_X = 3.6                                # cushions extend to +-ROW_X

LIGHTS = [  # position (m), colour (linear RGB), intensity
    (np.array([-1.55, 2.35, ZW - 0.75]), np.array([1.0, 0.58, 0.26]), 0.85),  # lantern left
    (np.array([1.55, 2.35, ZW - 0.75]), np.array([1.0, 0.58, 0.26]), 0.85),   # lantern right
    (np.array([0.0, 1.45, ZW - 0.10]), np.array([1.0, 0.66, 0.34]), 0.75),    # glow of the central arch
    (np.array([0.3, 3.3, 2.6]), np.array([1.0, 0.74, 0.48]), 1.35),           # brass chandelier (front fill)
    (np.array([-3.0, 1.8, 1.2]), np.array([0.90, 0.78, 0.62]), 0.55),         # soft bounce, camera left
]
AMBIENT = np.array([0.018, 0.013, 0.009])
CEIL_Y = 3.55

YAW = 0.0
_tan_h = np.tan(HFOV / 2); _tan_v = _tan_h * H / W
F_PX = (W / 2) / _tan_h                    # focal length in pixels


def set_camera(cam, pitch_deg, hfov_deg, yaw_deg=0.0):
    """Move the camera (used for close-ups). Updates the module-level projection constants."""
    global CAM, PITCH, HFOV, YAW, _tan_h, _tan_v, F_PX
    CAM = np.asarray(cam, float); PITCH = np.radians(pitch_deg); HFOV = np.radians(hfov_deg); YAW = np.radians(yaw_deg)
    _tan_h = np.tan(HFOV / 2); _tan_v = _tan_h * H / W; F_PX = (W / 2) / _tan_h


def _rot(v):  # camera->world rotation (pitch about x, then yaw about y)
    c, s = np.cos(PITCH), np.sin(PITCH)
    x, y, z = v[..., 0], v[..., 1], v[..., 2]
    y2, z2 = c * y + s * z, -s * y + c * z
    cy, sy = np.cos(YAW), np.sin(YAW)
    return np.stack([cy * x + sy * z2, y2, -sy * x + cy * z2], -1)


def project(p):
    """World point(s) -> pixel (x, y) and depth along view axis."""
    d = np.asarray(p, float) - CAM
    cy, sy = np.cos(YAW), np.sin(YAW)
    x0, z0 = cy * d[..., 0] - sy * d[..., 2], sy * d[..., 0] + cy * d[..., 2]
    c, s = np.cos(PITCH), np.sin(PITCH)
    x, y, z = x0, c * d[..., 1] - s * z0, s * d[..., 1] + c * z0
    return np.stack([W / 2 + F_PX * x / z, H / 2 - F_PX * y / z], -1), z


def noise(shape, scale, octaves=5, seed=0, persistence=0.55):
    rng = np.random.default_rng(seed)
    out = np.zeros(shape, np.float32); amp, tot = 1.0, 0.0
    for o in range(octaves):
        s = max(2, int(max(shape) / (scale / 2 ** o)))
        g = rng.random((max(2, int(s * shape[0] / max(shape))), max(2, int(s * shape[1] / max(shape))))).astype(np.float32)
        out += amp * cv2.resize(g, (shape[1], shape[0]), interpolation=cv2.INTER_CUBIC); tot += amp; amp *= persistence
    return out / tot


def srgb_to_lin(c):
    c = np.clip(c, 0, 1); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0, 1); return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def arch_mask(x, y, cx, half, spring, top):
    """Pointed (two-centred) arch in wall coordinates."""
    inside_rect = (np.abs(x - cx) < half) & (y < spring)
    r = (top - spring) ** 2 / half / 2 + half / 2          # radius of each arc
    dx = np.abs(x - cx)
    centre = half - r                                     # arcs centred on the opposite side
    in_arc = (y >= spring) & ((dx - centre) ** 2 + (y - spring) ** 2 < r ** 2) & (dx < half)
    return inside_rect | in_arc


def lattice(u, v, cell):
    """Carved geometric lattice (8-point star grid). Returns 1 on wood, 0 on openings."""
    a = (u / cell) % 1 - 0.5; b = (v / cell) % 1 - 0.5
    d1 = np.abs(a) + np.abs(b); d2 = np.maximum(np.abs(a), np.abs(b))
    star = np.minimum(d1 * 0.78, d2)
    return ((star > 0.30) | (np.abs(a) > 0.46) | (np.abs(b) > 0.46)).astype(np.float32)


def render_plate():
    py, px = np.mgrid[0:H, 0:W].astype(np.float32)
    nx = (px + 0.5) / W * 2 - 1; ny = 1 - (py + 0.5) / H * 2
    d = _rot(np.stack([nx * _tan_h, ny * _tan_v, np.ones_like(nx)], -1))
    d /= np.linalg.norm(d, axis=-1, keepdims=True)

    t_best = np.full((H, W), np.inf, np.float32); kind = np.zeros((H, W), np.int8); normal = np.zeros((H, W, 3), np.float32)
    # back wall
    t = (ZW - CAM[2]) / d[..., 2]; ok = t > 0
    t_best[ok] = t[ok]; kind[ok] = 1; normal[ok] = (0, 0, -1)
    # ceiling
    t = (CEIL_Y - CAM[1]) / np.where(d[..., 1] > 1e-6, d[..., 1], 1e-6); ok = (d[..., 1] > 0) & (t < t_best)
    t_best[ok] = t[ok]; kind[ok] = 5; normal[ok] = (0, -1, 0)
    # floor
    t = (0 - CAM[1]) / np.where(d[..., 1] < -1e-6, d[..., 1], -1e-6); ok = (d[..., 1] < 0) & (t < t_best)
    t_best[ok] = t[ok]; kind[ok] = 2; normal[ok] = (0, 1, 0)

    def box(lo, hi, k):
        nonlocal t_best
        inv = 1 / np.where(np.abs(d) < 1e-9, 1e-9, d)
        t0 = (np.array(lo) - CAM) * inv; t1 = (np.array(hi) - CAM) * inv
        tmin = np.minimum(t0, t1); tmax = np.maximum(t0, t1)
        tn = tmin.max(-1); tf = tmax.min(-1)
        hit = (tf >= tn) & (tn > 0) & (tn < t_best)
        ax = tmin.argmax(-1)
        t_best = np.where(hit, tn, t_best); kind[hit] = k
        for i in range(3):
            n = np.zeros(3); n[i] = -np.sign(d[..., i][hit & (ax == i)]).mean() if (hit & (ax == i)).any() else 0
            sel = hit & (ax == i)
            nn = np.zeros((sel.sum(), 3), np.float32); nn[:, i] = -np.sign(d[..., i][sel]); normal[sel] = nn
    for sx in (-1, 1):
        x0, x1 = sorted((sx * GAP, sx * ROW_X))
        box([x0, 0, ZW - SEAT_D], [x1, SEAT_Y, ZW], 3)          # floor mattress
        box([x0, BACK_Y0, ZW - BACK_D], [x1, BACK_Y1, ZW], 4)   # back cushion

    P = CAM + d * t_best[..., None]
    X, Y, Z = P[..., 0], P[..., 1], P[..., 2]
    alb = np.zeros((H, W, 3), np.float32); emit = np.zeros((H, W, 3), np.float32); ao = np.ones((H, W), np.float32)
    rough = noise((H, W), 900, 6, 1)

    # ---- wall: lime plaster + arches + frieze
    m = kind == 1
    plaster = np.array([0.62, 0.46, 0.30])
    tex = (0.80 + 0.30 * noise((H, W), 320, 7, 2) + 0.10 * noise((H, W), 40, 3, 3) + 0.05 * noise((H, W), 6, 2, 9))         * (1 - 0.18 * np.clip((noise((H, W), 500, 4, 11) - 0.55) * 4, 0, 1))   # patches of age
    alb[m] = (plaster * tex[m, None])
    centre = arch_mask(X, Y, 0.0, 0.78, 1.95, 2.80)
    centre_in = arch_mask(X, Y, 0.0, 0.66, 1.92, 2.66)
    sides = [arch_mask(X, Y, sx, 0.56, 1.62, 2.24) for sx in (-2.25, 2.25)]
    sides_in = [arch_mask(X, Y, sx, 0.47, 1.58, 2.12) for sx in (-2.25, 2.25)]
    frame = centre & ~centre_in
    alb[m & frame] = np.array([0.50, 0.36, 0.22]) * tex[m & frame, None]
    # central arch: backlit carved screen = the light source of the room
    scr = m & centre_in
    lat = lattice(X, Y, 0.075)
    glow = np.clip(1.15 - np.abs(X) / 0.9, 0, 1) * np.clip((Y - 0.0) / 1.2, 0.25, 1.0)
    alb[scr] = np.array([0.22, 0.12, 0.05]) * (0.7 + 0.3 * tex[scr, None])
    emit[scr] = (np.array([1.0, 0.66, 0.30]) * 2.6 * (1 - lat[scr]) * glow[scr])[..., None] * np.ones(3) if False else \
        np.array([1.0, 0.66, 0.30])[None] * (1.35 * (1 - lat[scr]) * glow[scr] * (0.75 + 0.5 * rough[scr]))[:, None]
    ao[scr] *= 0.75
    for s_o, s_i in zip(sides, sides_in):
        fr = m & s_o & ~s_i; ni = m & s_i
        alb[fr] = np.array([0.50, 0.36, 0.22]) * tex[fr, None]
        wood = lattice(X, Y, 0.06)
        alb[ni] = np.where(wood[ni, None] > 0.5, np.array([0.20, 0.11, 0.05]), np.array([0.05, 0.03, 0.02])) * (0.8 + 0.3 * rough[ni, None])
        ao[ni] *= 0.55
    # painted geometric frieze band
    band = m & (Y > 3.02) & (Y < 3.16)
    alb[band] = np.where(lattice(X * 2, Y * 2, 0.14)[band, None] > 0.5, np.array([0.48, 0.20, 0.10]), np.array([0.70, 0.55, 0.30]))
    ao[m] *= 1 - 0.45 * np.exp(-np.maximum(Y[m] - BACK_Y1, 0) / 0.35) * (np.abs(X[m]) > GAP)   # behind cushions
    ao[m] *= 1 - 0.40 * np.exp(-Y[m] / 0.25)

    # ---- floor: hand-knotted carpet + aisle runner
    m = kind == 2
    u, v = X[m], Z[m]
    a = (u / 0.30) % 1 - 0.5; b = (v / 0.30) % 1 - 0.5
    dia = np.abs(a) + np.abs(b)
    base = np.array([0.36, 0.06, 0.04])
    col = np.where((dia < 0.38)[:, None], np.array([0.52, 0.12, 0.05]), base)
    col = np.where(((dia > 0.20) & (dia < 0.26))[:, None], np.array([0.68, 0.45, 0.14]), col)
    col = np.where((dia < 0.08)[:, None], np.array([0.10, 0.18, 0.14]), col)
    runner = np.abs(u) < 0.62
    rcol = np.where(((np.abs(u) > 0.52) | (((v / 0.3) % 1) < 0.08))[:, None], np.array([0.40, 0.12, 0.06]), np.array([0.62, 0.48, 0.30]))
    col = np.where(runner[:, None], rcol, col)
    fib = 0.78 + 0.30 * noise((H, W), 8, 2, 4)[m] + 0.12 * rough[m]
    alb[m] = col * fib[:, None]
    ao[m] *= 1 - 0.55 * np.exp(-(ZW - Z[m]) / 0.35)

    # ---- cushions: woven mattress + leather back cushions with tooled pattern
    for k, c1, c2 in ((3, np.array([0.33, 0.10, 0.05]), np.array([0.55, 0.36, 0.14])), (4, np.array([0.28, 0.10, 0.04]), np.array([0.58, 0.38, 0.16]))):
        m = kind == k
        uu = X[m]; vv = (Y[m] if k == 4 else Z[m])
        pat = lattice(uu, vv * 1.6, 0.11)
        stripe = ((uu / 0.85) % 1 < 0.02) | ((uu / 0.85) % 1 > 0.98)
        col = np.where((pat > 0.5)[:, None], c1, c2)
        col = np.where(stripe[:, None], np.array([0.07, 0.05, 0.03]), col)
        alb[m] = col * (0.85 + 0.25 * rough[m, None])
        if k == 4:   # puffy cushions: darker at top/bottom edges
            edge = np.minimum(Y[m] - BACK_Y0, BACK_Y1 - Y[m]) / (BACK_Y1 - BACK_Y0)
            ao[m] *= 0.55 + 0.45 * np.clip(edge * 4, 0, 1)
        else:
            ao[m] *= 0.75 + 0.25 * np.clip((ZW - Z[m] - BACK_D) / 0.4, 0, 1)

    # ---- ceiling: dark cedar boards and beams
    m = kind == 5
    beam = ((X[m] / 0.55) % 1) < 0.22
    alb[m] = np.where(beam[:, None], np.array([0.10, 0.055, 0.03]), np.array([0.20, 0.12, 0.06])) * (0.75 + 0.4 * rough[m, None])
    ao[m] *= 0.6

    return dict(alb=alb.astype(np.float32), ao=ao, emit=emit, P=P.astype(np.float32), normal=normal, kind=kind, t=t_best)


def irradiance(P, normal, pos, col, inten):
    L = pos - P; dist2 = (L ** 2).sum(-1); L = L / np.sqrt(dist2)[..., None]
    ndl = np.clip((normal * L).sum(-1), 0, 1)
    return (inten * ndl / np.maximum(dist2, 0.05))[..., None] * col


def shade(g, visibility=None):
    """Combine albedo, lights (optionally shadowed: list of HxW visibility maps), AO and emission."""
    light = np.tile(AMBIENT, (H, W, 1)).astype(np.float32)
    for i, (pos, col, inten) in enumerate(LIGHTS):
        e = irradiance(g["P"], g["normal"], pos, col, inten)
        if visibility is not None:
            e = e * visibility[i][..., None]
        light += e
    return (g["alb"] * light * g["ao"][..., None] + g["emit"]).astype(np.float32)


def lantern_sprites(img):
    """Draw the two hanging brass lanterns (emissive glass + bloom) on the linear image."""
    for sx in (-1.55, 1.55):
        (cx, cy), z = project(np.array([sx, 2.35, ZW - 0.75]))
        s = F_PX / z
        top, _ = project(np.array([sx, CEIL_Y, ZW - 0.75]))
        cv2.line(img, (int(cx), int(top[1])), (int(cx), int(cy - 0.16 * s)), (0.05, 0.035, 0.02), max(1, int(0.012 * s)), cv2.LINE_AA)
        hw, hh = 0.11 * s, 0.17 * s
        body = np.array([[cx - hw * 0.7, cy - hh], [cx + hw * 0.7, cy - hh], [cx + hw, cy], [cx + hw * 0.6, cy + hh], [cx - hw * 0.6, cy + hh], [cx - hw, cy]], np.int32)
        cv2.fillConvexPoly(img, body, (0.10, 0.06, 0.025), cv2.LINE_AA)
        glass = ((body - [cx, cy]) * 0.78 + [cx, cy]).astype(np.int32)
        cv2.fillConvexPoly(img, glass, (2.4, 1.35, 0.55), cv2.LINE_AA)
        cv2.line(img, (int(cx), int(cy - hh * 0.78)), (int(cx), int(cy + hh * 0.78)), (0.12, 0.07, 0.03), max(1, int(0.01 * s)), cv2.LINE_AA)
        cv2.line(img, (int(cx - hw * 0.78), int(cy)), (int(cx + hw * 0.78), int(cy)), (0.12, 0.07, 0.03), max(1, int(0.01 * s)), cv2.LINE_AA)
    return img
