"""Close-ups S05/S07/S09/S11/S13: each person in the same majlis, seen through a portrait lens.

Same physical room, lights and compositing as render_hero.py; the camera moves in front of
the person and the wall behind falls into real lens blur (disc bokeh from the depth map).
Usage: python tools/composite/render_closeups.py [person_id ...]
"""
import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(__file__))
import scene as S
import render_hero as R

FACE_PX = 430          # face-box height in the 1080p frame
SHOTS = {  # person -> (shot id, camera distance m, horizontal offset m, camera height m)
    "mohamed_mushri":      ("S05", 2.6, 0.10, 1.55),
    "ibrahim_niass":       ("S07", 2.4, -0.12, 1.00),
    "mohamedou_nahwi":     ("S09", 2.4, -0.10, 1.00),
    "mohamed_hafiz_nahwi": ("S11", 2.4, 0.10, 1.00),
    "khalil_nahwi":        ("S13", 2.4, 0.12, 1.00),
}


def main(only):
    for p in R.PEOPLE:
        if only and p["id"] not in only:
            continue
        shot, dist, dx, cam_y = SHOTS[p["id"]]
        cam = np.array([p["x"] + dx, cam_y, p["z"] - dist])
        aim = np.array([p["x"], p["y"] - 0.10, p["z"]])      # face sits a little above centre
        v = aim - cam
        yaw = np.degrees(np.arctan2(v[0], v[2]))
        pitch = np.degrees(np.arctan2(v[1], np.hypot(v[0], v[2])))
        f_px = FACE_PX * dist / R.FACE_REAL_H
        hfov = np.degrees(2 * np.arctan(S.W / 2 / f_px))
        S.set_camera(cam, pitch, hfov, yaw)
        R.FOCUS_Z, R.N_STOP = float(np.linalg.norm(np.array([p["x"], p["y"], p["z"]]) - cam)), 1.2
        q = dict(p, seated=False, keep=360 if p["id"] == "mohamed_mushri" else p["keep"])
        R.main([q], name=f"closeup_{shot}_{p['id']}")
        print(shot, p["id"], "hfov %.1f" % hfov)


if __name__ == "__main__":
    main(sys.argv[1:])
