"""Stufe "fit": Render-Diff-Schleife.

Rendern -> mit dem Referenzbild vergleichen (dE je Pixel) -> Parameter nachjustieren -> bis der
Fehler nicht mehr sinkt (config.FIT_MIN_GAIN) oder FIT_MAX_ROUNDS erreicht ist.

Trick für Geschwindigkeit: gleichzeitige Störung. Pro Rendering wird EIN Parametertyp (z. B. "x")
bei ALLEN Bausteinen um +Schritt verändert, im nächsten um -Schritt. Jeder Baustein wird in seinem
eigenen Bereich (ROI) bewertet und übernimmt den besten der drei Werte. So braucht eine Runde nur
drei Renderings pro Parametertyp und Schrittweite statt drei pro Baustein.

Vor der Schleife wählt das Font-Matching die Schrift: alle Kandidaten aus config.FONT_CANDIDATES
werden gerendert, gewinnt der kleinste Fehler über alle Text-Bereiche.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np
from PIL import Image

from . import config
from .build import build_doc
from .imageops import srgb_to_lab, delta_e, box_mask, clip_box

PARAM_STEPS = {
    "x": (4, 2, 1), "y": (4, 2, 1), "w": (4, 2, 1), "h": (4, 2, 1),
    "ts": (4, 2, 1), "T": (0.1, 0.05), "L": (0.2, 0.1, 0.05), "corner": (4, 2), "stroke": (1,), "ratio": (0.02, 0.01),
}
# Texte: Farbe ist gemessen, die Schleife darf sie nur nachjustieren (sonst "löscht" sie Texte, deren Schrift
# nicht genau passt, indem sie sie in den Hintergrund abdunkelt)
TEXT_LIMITS = {"L": (-0.15, 0.15)}
# Geometrie und Textgrösse sind gemessen: die Schleife darf nur nahe am Startwert suchen
REL_LIMITS = {"ts": 0.25, "w": 0.12, "h": 0.12}
ABS_LIMITS = {"x": 8, "y": 8}
PARAM_LIMITS = {"L": (-0.9, 0.9), "T": (0.0, 0.98), "corner": (0, 400), "stroke": (0, 12), "ratio": (0.0, 1.0), "ts": (6, 200), "w": (2, 4000), "h": (2, 4000)}
# welche Parameter die Schleife je Art verändern darf
KIND_PARAMS = {
    "panel": ("x", "y", "w", "h", "T", "L", "corner", "stroke"),
    "text": ("x", "y", "ts", "stroke", "L"),
    "bar": ("x", "y", "w", "h", "ratio"),
    "divider": ("x", "y", "w", "h", "T"),
}


class Fitter:
    def __init__(self, renderer, workdir: Path, ref_rgb, scene, meas, slots, plate_url, ignore_mask, font):
        self.r = renderer
        self.dir = workdir
        self.ref = ref_rgb
        self.ref_lab = srgb_to_lab(ref_rgb)
        self.scene = scene
        self.meas = meas
        self.slots = slots
        self.plate_url = plate_url
        self.ignore = ignore_mask
        self.font = dict(font)
        self.W, self.H = scene["image"]["width"], scene["image"]["height"]
        self.nodes = [n for n in scene["nodes"] if n["kind"] in KIND_PARAMS]
        self.start = None
        self.renders = 0
        self.history = []

    # ---------------------------------------------------------- Rendering + Fehler
    def render(self, params, tag="fit"):
        doc = build_doc(self.scene, self.meas, params, self.slots, self.font, mode="fit", plate_preview=self.plate_url)
        dp = self.dir / f"{tag}.json"
        # eigener Dateiname je Rendering (Windows sperrt frisch gelesene Dateien gelegentlich)
        op = self.dir / f"{tag}-{self.renders % 16:02d}.png"
        dp.write_text(json.dumps(doc), encoding="utf8")
        self.r.render(dp, op, self.W, self.H)
        self.renders += 1
        with Image.open(op) as im:
            img = np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
        self.last_png = op
        return img

    def de(self, img):
        d = delta_e(self.ref_lab, srgb_to_lab(img))
        d[self.ignore] = 0
        return np.minimum(d, config.DE_CAP)

    def roi(self, p, pad=4):
        return clip_box((p["x"] - pad, p["y"] - pad, p["w"] + 2 * pad, p["h"] + 2 * pad), self.W, self.H)

    def node_losses(self, de, params):
        out = {}
        for n in self.nodes:
            x0, y0, x1, y1 = self.roi(params[n["id"]])
            sub = de[y0:y1, x0:x1]
            out[n["id"]] = float(sub.mean()) / config.DE_CAP if sub.size else 0.0
        return out

    def total(self, de, params):
        m = box_mask(de.shape, [[params[n["id"]][k] for k in ("x", "y", "w", "h")] for n in self.nodes], pad=4) & ~self.ignore
        return float(de[m].mean()) / config.DE_CAP

    # ---------------------------------------------------------- Font-Matching
    def match_font(self, params):
        """Jede Schrift-Rolle (Szenen-Feld font_role, sonst "default") bekommt den Kandidaten mit dem
        kleinsten Fehler in ihren Textbereichen. Ein Rendering je Kandidat genügt für alle Rollen."""
        texts = [n for n in self.nodes if n["kind"] == "text"]
        roles = {}
        for n in texts:
            roles.setdefault(n.get("font_role") or config.FONT_ROLE_DEFAULT, []).append(n)
        masks = {r: box_mask((self.H, self.W), [[params[n["id"]][k] for k in ("x", "y", "w", "h")] for n in ns], pad=4) & ~self.ignore
                 for r, ns in roles.items()}
        per_role = {r: [] for r in roles}
        # Referenz-Tinte: in der gemessenen Tintenbox (nur Glyphen, ohne Nachbarn)
        ref_ink = {}
        for n in texts:
            ink = (self.meas.get(n["id"]) or {}).get("ink")
            ref_ink[n["id"]] = self._ink(self.ref, {"x": ink[0], "y": ink[1], "w": ink[2], "h": ink[3]}, 2, 2) if ink else None
        # Kandidaten-Tinte: Texte allein, weiss auf leerem Grund (keine Panels, Bilder oder Nachbarn im Weg).
        # Texte, deren Suchbereiche sich überlappen, kommen in verschiedene Renderings.
        iso_meas = {n["id"]: {k: v for k, v in (self.meas.get(n["id"]) or {}).items() if k not in ("gradient", "stroke")} | {"color": "#FFFFFF"}
                    for n in texts}
        pads = {n["id"]: (0.6 * params[n["id"]]["w"] + 6, 0.5 * params[n["id"]]["h"] + 6) for n in texts}
        rois = {i: (params[i]["x"] - px, params[i]["y"] - py, params[i]["x"] + params[i]["w"] + px, params[i]["y"] + params[i]["h"] + py)
                for i, (px, py) in pads.items()}
        batches = []
        for n in texts:
            a = rois[n["id"]]
            for b in batches:
                if all(a[2] <= rois[j][0] or rois[j][2] <= a[0] or a[3] <= rois[j][1] or rois[j][3] <= a[1] for j in b):
                    b.append(n["id"])
                    break
            else:
                batches.append([n["id"]])
        byid = {n["id"]: n for n in texts}
        iso_scenes = [dict(self.scene, nodes=[dict(byid[i], parent=None) for i in b]) for b in batches]
        # Hinweis je Rolle: eine Familie oder eine Liste von Familien (z. B. alle Serifen)
        hints = {}
        for r, f in (self.scene.get("font_hints") or {}).items():
            fl = [x for x in ([f] if isinstance(f, str) else f) if x in config.FONT_WEIGHTS]
            if r in roles and fl:
                hints[r] = fl
        fams = config.font_candidates()
        if hints and all(r in hints for r in roles):  # alle Rollen festgelegt: nur diese Familien rendern
            fams = [f for f in fams if any(f in fl for fl in hints.values())]
        for fl in hints.values():
            for f in fl:
                if f not in fams:
                    fams.append(f)
        for fam in fams:
            for f in config.font_variants(fam):
                self.font = dict(f)
                img = self.render(params, "font")
                de = self.de(img)
                cand_ink = {}
                for sc in iso_scenes:
                    iso = self.render_doc(build_doc(sc, iso_meas, params, {}, self.font, mode="fit"), "font-iso")
                    for n in sc["nodes"]:
                        cand_ink[n["id"]] = self._ink(iso, params[n["id"]], *pads[n["id"]])
                for r, m in masks.items():
                    if r in hints and fam not in hints[r]:
                        continue
                    shapes = [self._shape_err(ref_ink[n["id"]], cand_ink[n["id"]]) for n in roles[r]]
                    shapes = [s for s in shapes if s is not None]
                    # Glyphform (Masken nach Ausrichtung) zählt, Pixel-Fehler nur als Gleichstand-Brecher
                    err = (float(np.mean(shapes)) * 20 if shapes else 0.0) + (float(de[m].mean()) * 0.05 if m.any() else 0.0)
                    per_role[r].append((err, config.font_label(f), f))
        best = {}
        for r in per_role:
            per_role[r].sort(key=lambda t: (t[0], t[1]))
            best[r] = dict(per_role[r][0][2])
        dflt = best.get(config.FONT_ROLE_DEFAULT) or next(iter(best.values()), {"family": "FredokaOne", "weight": "Regular"})
        self.font = dict(dflt)
        if len(best) > 1 or config.FONT_ROLE_DEFAULT not in best:
            self.font["roles"] = best
        main = config.FONT_ROLE_DEFAULT if config.FONT_ROLE_DEFAULT in per_role else next(iter(per_role), None)
        table = [dict(f, mean_de=round(e, 2)) for e, _, f in per_role.get(main, [])]
        if len(per_role) > 1:
            for r, lst in per_role.items():
                for e, _, f in lst[:5]:
                    table.append(dict(f, mean_de=round(e, 2), role=r))
        return self.font, table

    def render_doc(self, doc, tag):
        dp = self.dir / f"{tag}.json"
        op = self.dir / f"{tag}-{self.renders % 16:02d}.png"
        dp.write_text(json.dumps(doc), encoding="utf8")
        self.r.render(dp, op, self.W, self.H)
        self.renders += 1
        with Image.open(op) as im:
            return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0

    def _ink(self, img, p, padx=4, pady=4):
        """Weiche Tinte eines Texts (0..1): Abstand zum Rand-Median der Box, normiert auf die kräftigsten
        Glyph-Pixel. Weich statt Schwelle, damit unscharfe/JPEG-Referenzen nicht fetter wirken als sie sind."""
        x0, y0, x1, y1 = clip_box((p["x"] - padx, p["y"] - pady, p["w"] + 2 * padx, p["h"] + 2 * pady), self.W, self.H)
        sub = img[y0:y1, x0:x1]
        if sub.shape[0] < 6 or sub.shape[1] < 6:
            return None
        ring = np.ones(sub.shape[:2], bool)
        ring[2:-2, 2:-2] = False
        bg = np.median(sub[ring], 0)
        d = delta_e(srgb_to_lab(sub), srgb_to_lab(np.broadcast_to(bg, sub.shape).astype(np.float32)))
        top = np.percentile(d, 98)
        if top < 10:
            return None
        soft = np.clip(d / top, 0, 1)
        ys, xs = np.nonzero(soft > 0.3)
        if len(xs) < 8:
            return None
        return soft[ys.min():ys.max() + 1, xs.min():xs.max() + 1]

    @staticmethod
    def _shape_err(a, b):
        """1 - IoU der Glyph-Masken (b auf Grösse von a skaliert) + Strafe für anderes Seitenverhältnis.
        Die Referenz ist oft unscharf (JPEG, Skalierung) und wirkt dadurch fetter: die Kandidaten-Maske wird
        mit mehreren Unschärfen verglichen, der beste Wert zählt (sonst gewinnen fette Schriften)."""
        if a is None or b is None:
            return None
        import cv2
        bb = cv2.resize(b.astype(np.float32), (a.shape[1], a.shape[0]), interpolation=cv2.INTER_AREA)
        aa = a.astype(np.float32)
        aa = aa / (aa.max() + 1e-6)
        iou = 0.0
        for sg in (0.0, 0.7, 1.2, 1.8):
            bf = cv2.GaussianBlur(bb, (0, 0), sg) if sg else bb
            bf = bf / (bf.max() + 1e-6)
            inter, union = np.minimum(aa, bf).sum(), np.maximum(aa, bf).sum()
            iou = max(iou, inter / union if union else 0.0)
        asp = abs(np.log((b.shape[1] / b.shape[0]) / (a.shape[1] / a.shape[0])))
        return float(1 - iou + 0.5 * asp)

    # ---------------------------------------------------------- Schleife
    def run(self, params, kinds=None, rounds=None, log=print):
        rng = random.Random(config.FIT_SEED)
        params = json.loads(json.dumps(params))
        self.start = json.loads(json.dumps(params))
        img = self.render(params)
        de = self.de(img)
        cur_total = self.total(de, params)
        start_total = cur_total
        names = list(PARAM_STEPS)
        for rnd in range(rounds or config.FIT_MAX_ROUNDS):
            order = names[:]
            rng.shuffle(order)
            before = cur_total
            for pn in order:
                for step in PARAM_STEPS[pn]:
                    targets = [n for n in self.nodes if pn in KIND_PARAMS[n["kind"]] and (kinds is None or n["kind"] in kinds)
                               and pn in params[n["id"]]]
                    if not targets:
                        continue
                    base_l = self.node_losses(de, params)
                    cand = {}
                    for sgn in (+1, -1):
                        trial = json.loads(json.dumps(params))
                        for n in targets:
                            trial[n["id"]][pn] = self._near(n["id"], pn, self._clamp(pn, trial[n["id"]][pn] + sgn * step, n["kind"]))
                        tde = self.de(self.render(trial))
                        cand[sgn] = (trial, self.node_losses(tde, trial))
                    changed = 0
                    for n in targets:
                        i = n["id"]
                        best_s, best_l = 0, base_l[i]
                        for sgn in (+1, -1):
                            l = cand[sgn][1][i]
                            if l < best_l - 1e-5:
                                best_s, best_l = sgn, l
                        if best_s:
                            params[i][pn] = cand[best_s][0][i][pn]
                            changed += 1
                    if changed:
                        de = self.de(self.render(params))
                        cur_total = self.total(de, params)
            gain = before - cur_total
            self.history.append({"round": rnd + 1, "loss": round(cur_total, 5), "renders": self.renders})
            log(f"  Runde {rnd + 1}: Fehler {cur_total:.4f} (Gewinn {gain:.4f}, {self.renders} Renderings)")
            if gain < config.FIT_MIN_GAIN:
                break
        return params, {"start": round(start_total, 5), "end": round(cur_total, 5), "history": self.history}

    def _near(self, nid, pn, v):
        """Wert in der Nähe des gemessenen Startwerts halten (sonst schrumpft die Schleife z. B. schwer
        passende Texte auf Minigrösse oder zieht Flächen über ihre Nachbarn)."""
        s = (self.start or {}).get(nid, {}).get(pn)
        if s is None:
            return v
        if pn in REL_LIMITS:
            d = max(2.0, abs(s) * REL_LIMITS[pn])
        elif pn in ABS_LIMITS:
            d = ABS_LIMITS[pn]
        else:
            return v
        return type(v)(min(s + d, max(s - d, v)))

    @staticmethod
    def _clamp(pn, v, kind=None):
        lo, hi = (TEXT_LIMITS if kind == "text" and pn in TEXT_LIMITS else PARAM_LIMITS).get(pn, (-1e9, 1e9))
        v = min(hi, max(lo, v))
        return round(v, 3) if isinstance(v, float) else v
