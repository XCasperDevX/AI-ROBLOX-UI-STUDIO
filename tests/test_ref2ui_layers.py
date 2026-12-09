"""Funktionale Ebenen (ref2ui/layers.py): ein künstlicher Balken wird gemessen, neu gezeichnet und exportiert."""
import math

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from ref2ui import layers as L  # noqa: E402

W, H = 260, 56
SKEW, TOP, BOT, LEFT, RIGHT, BND = -0.2, 8.4, 47.6, 14.0, 250.0, 104.0
PX, PY = 5.1, 8.7


def synthetic_bar(ss=4):
    """Schräger Balken: dunkler Grund, farbige Füllung bis BND, versetztes Punktraster, heller Rahmen, dunkle Aussenlinie."""
    h, w = H * ss, W * ss
    y, x = (np.mgrid[0:h, 0:w].astype(np.float32) + 0.5) / ss
    n = math.hypot(1, SKEW)
    d = np.minimum.reduce([(x - (LEFT + SKEW * y)) / n, ((RIGHT + SKEW * y) - x) / n, y - TOP, BOT - y])
    ground = np.stack([28 + 0 * x, 18 + 0 * x, 44 + 0.02 * x], -1)
    shade = (1.0 - 0.25 * (y - TOP) / (BOT - TOP))[..., None]
    fill = np.stack([70 + 0.3 * x, 150 - 0.2 * x, 235 - 0.3 * x], -1) * shade
    db = (x - (BND + SKEW * y)) / n
    rgb = np.where((db < 0)[..., None], fill, ground)
    # Punkte: zwei gegeneinander versetzte Gitter, Stärke um die Grenze herum
    env = np.exp(-((x - BND) / 28.0) ** 2)
    dots = np.zeros_like(x)
    for ox, oy in ((0.0, 0.0), (PX / 2, PY / 2)):
        u = (x - ox + PX / 2) % PX - PX / 2
        v = (y - oy + PY / 2) % PY - PY / 2
        dots = np.maximum(dots, np.clip(1.6 - np.hypot(u, v), 0, 1))
    al = (0.55 * env * dots)[..., None]
    rgb = rgb * (1 - al) + np.where((db < 0)[..., None], 255.0, np.array([150.0, 110.0, 210.0])) * al
    line = np.clip(1 - np.abs(d - 1.5), 0, 1)[..., None] * 0.5            # helle Linie innen
    rgb = rgb * (1 - line) + np.array([190.0, 200.0, 240.0]) * line
    rgb = np.where((d < 0.5)[..., None], np.array([8.0, 6.0, 14.0]), rgb)  # dunkle Aussenlinie
    a = (d > -1.5).astype(np.float32)
    pm = np.dstack([rgb * a[..., None], a])
    small = cv2.resize(pm, (W, H), interpolation=cv2.INTER_AREA)
    out = np.dstack([small[..., :3] / np.maximum(small[..., 3:4], 1e-4), small[..., 3] * 255.0])
    return out.astype(np.float32)


@pytest.fixture(scope="module")
def model():
    return L.fit(synthetic_bar())


def test_geometry_and_value(model):
    q = model["quad"]
    assert abs(q["left"][1] - SKEW) < 0.03 and abs(q["right"][1] - SKEW) < 0.03
    assert q["top"][1] == 0.0 and abs(q["top"][0] - TOP) < 1.0
    a, k = model["boundary"]
    assert abs(k - SKEW) < 0.04 and abs(a - BND) < 1.5
    v = L.value_of(model)
    truth = ((BND + SKEW * H / 2) - (LEFT + SKEW * H / 2)) / (RIGHT - LEFT)
    assert abs(v - truth) < 0.02


def test_pattern_period(model):
    pat = model["pattern"]
    assert abs(pat["period"][0] - PX) < 0.03 and abs(pat["period"][1] - PY) < 0.05
    assert pat["tile"].max() == pytest.approx(1.0)


def test_redrawn_matches(model):
    tex = synthetic_bar()
    comp = L.composite(model)
    strict, _ = L.compare(comp, tex)
    soft, _ = L.compare(comp, tex, soft=1.0)
    assert strict["fidelity"] > 0.93, strict
    assert soft["fidelity"] > 0.98, soft


def test_value_moves_the_fill(model):
    y = H // 2
    lo, hi = L.composite(model, 0.2), L.composite(model, 0.8)
    x = int(LEFT + 0.5 * (RIGHT - LEFT))                                   # Mitte des Balkens
    assert lo[y, x, :3].max() < 90                                         # bei 0.2 dort dunkler Grund
    assert hi[y, x, 2] > 120                                               # bei 0.8 dort Füllung
    assert np.abs(L.composite(model, L.value_of(model)) - L.composite(model)).max() < 1e-3


def test_export_layers_and_nodes(model):
    exp = L.export(model)
    roles = [lay["role"] for lay in exp["layers"]]
    assert roles == ["ground", "fill", "pattern", "frame"]
    for lay in exp["layers"]:
        assert lay["image"].dtype == np.uint8 and lay["image"].shape[2] == 4
        assert len(lay.get("color") or []) <= 20 and len(lay.get("transparency") or []) <= 20
    fill = exp["layers"][1]
    assert fill["slice"] and fill["image"].shape[1] < 80                   # 9-Slice: Mitte entfernt
    for lay in exp["layers"]:
        lay["file"] = type("F", (), {"name": lay["name"] + ".png"})()
        lay["px"] = [lay["image"].shape[1], lay["image"].shape[0]]
    nodes = L.nodes(exp, "bar", lambda lay: "asset-" + lay["name"].lower())
    assert [n["name"] for n in nodes] == ["Ground", "Fill", "DotsClip", "Frame"]
    f = nodes[1]
    assert f["properties"]["ScaleType"]["value"] == "Slice" and f["children"][0]["className"] == "UIGradient"
    assert f["attributes"]["RuiValueSpan"] > 0.5
    w_fill = f["properties"]["Size"]["value"][0] * W + f["properties"]["Size"]["value"][1]
    assert abs(w_fill - fill["rect"][2]) < 0.01
    clip = nodes[2]
    assert clip["properties"]["ClipsDescendants"] is True
    dots = clip["children"][0]
    assert dots["properties"]["ScaleType"]["value"] == "Tile"
    g = dots["children"][0]["properties"]
    assert g["Transparency"]["keypoints"][0]["time"] == 0 and g["Transparency"]["keypoints"][-1]["time"] == 1


def test_keypoints_follow_gamma_curve():
    x = np.linspace(0, 1, 200)
    vals = np.stack([40 + 200 * x ** 2, 200 - 150 * x, np.full_like(x, 90)], 1)
    kp = L.keypoints(vals, tol=1.5)
    assert 2 <= len(kp) <= 20 and kp[0][0] == 0.0 and kp[-1][0] == 1.0
    t = (np.arange(200) + 0.5) / 200
    est = L._gamma_interp(t, [k[0] for k in kp], np.array([k[1] for k in kp]))
    assert np.abs(est - vals).max() <= 2.5


def test_contact_sheet(tmp_path):
    from PIL import Image
    from ref2ui import contact
    ims = [("eins", Image.new("RGBA", (40, 20), (255, 0, 0, 128)), "40x20"), ("zwei", [Image.new("RGB", (10, 10)), None])]
    p = contact.sheet(ims, tmp_path / "bogen.png", title="Probe")
    with Image.open(p) as im:
        assert im.width > 300 and im.height > 100


def synthetic_capsule(w=200, h=26, value=0.6):
    """Balken mit runden Enden: dunkle Schiene, Füllung mit Verlauf, heller Glanzpunkt am Ende, Hintergrund rundum."""
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    yc, r, xa, xz = 12.5, 5.0, 8.0, 192.0
    cx = np.clip(x + 0.5, xa + r, xz - r)
    d = r - np.hypot(x + 0.5 - cx, y + 0.5 - yc)                 # innen positiv
    cov = np.clip(d + 0.5, 0, 1)[..., None]
    img = np.full((h, w, 3), 26.0, np.float32)
    shade = (1.0 - 0.35 * np.abs(y + 0.5 - yc) / r)[..., None]
    track = np.array([60.0, 30.0, 90.0]) * shade
    img = img * (1 - cov) + track * cov
    xb = xa + value * (xz - xa)
    t = ((x + 0.5 - xa) / (xb - xa)).clip(0, 1)[..., None]
    fill = (np.array([120.0, 60.0, 230.0]) * (1 - t) + np.array([240.0, 150.0, 250.0]) * t) * shade
    fc = cov * np.clip(xb - (x + 0.5) + 0.5, 0, 1)[..., None]
    img = img * (1 - fc) + fill * fc
    g = np.exp(-(((x + 0.5 - xb) / 3.0) ** 2 + ((y + 0.5 - yc) / 3.0) ** 2))[..., None]
    img = img * (1 - g) + 255.0 * g
    return np.dstack([img, np.full((h, w), 255.0, np.float32)]).astype(np.float32), xb


def test_capsule_bar_layers_and_value():
    tex, xb = synthetic_capsule()
    m = L.fit_bar(tex)
    assert m is not None and m["kind"] == "bar"
    assert abs(m["xb"] - xb) < 2.0
    assert abs(L.value_of(m) - 0.6) < 0.03
    strict, _ = L.compare(L.composite(m), tex)
    assert strict["fidelity"] > 0.97
    exp = L.export(m)
    roles = [lay["role"] for lay in exp["layers"]]
    assert roles[:2] == ["ground", "fill"] and "detail" in roles
    fill = next(lay for lay in exp["layers"] if lay["role"] == "fill")
    assert fill["slice"] and fill["color"] and fill["follow"]["span"] > 150
    # Wert ändern: Füllung und Glanzpunkt wandern, die Schiene bleibt
    lo, hi = L.composite(m, 0.25), L.composite(m, 0.9)
    xq = int(8 + 0.25 * 184)
    assert lo[12, xq + 12, :3].max() < 110 and hi[12, 150, 2] > 200
    assert hi[12, int(8 + 0.9 * 184), :3].min() > 200            # Glanzpunkt am neuen Ende
    nodes = L.nodes(exp, "bar", lambda lay: "asset-" + lay["name"])
    glint = next(n for n in nodes if n["name"] == "GlintClip")["children"][0]
    assert glint["attributes"]["RuiValueSpan"] > 0.8
    assert glint["properties"]["Size"]["value"][0] == 0           # feste Grösse, nur die Lage folgt dem Wert


def test_capsule_bar_needs_boundary():
    tex, _ = synthetic_capsule(value=0.6)
    tex[...] = tex[:, 180:181]                                    # nur noch Hintergrund: kein Balken messbar
    assert L.fit_bar(tex) is None
