"""Convierte SJ_modelo_revit.json (exportado con el script de pyRevit, solo lectura) al mismo model_all.pkl que
genera extract_all.py desde el IFC: coordenadas locales de ejes (origen A-1/N-4, X a lo largo de los ejes N)."""
import collections, json, math, pickle, sys
import numpy as np

src = sys.argv[1] if len(sys.argv) > 1 else "SJ_modelo_revit.json"
J = json.load(open(src))
axes = {k: np.array(v, float) for k, v in J["grids"].items()}
dN = axes["N-1"][1] - axes["N-1"][0]
th = math.atan2(dN[1], dN[0])
c, s = math.cos(-th), math.sin(-th)
R = np.array([[c, -s], [s, c]])


def cross2(a, b):
    return a[0] * b[1] - a[1] * b[0]


def inter(a, b):
    p, r = a[0], a[1] - a[0]
    q, t = b[0], b[1] - b[0]
    return p + cross2(q - p, t) / cross2(r, t) * r


O = inter(axes["A-1"], axes["N-4"])
lv1 = J["levels"]["Nivel 1"]
dz = lv1["elev"] - lv1["elev_interna"]          # cotas referidas a la base del proyecto, como en el IFC


def L3(v):
    v = np.asarray(v, float)
    q = (R @ (v[:, :2] - O).T).T
    return np.column_stack([q, v[:, 2] + dz])


grids = {}
for k, P in axes.items():
    Q = (R @ (P - O).T).T
    grids[k] = {"dir": "v", "pos": float(Q[:, 0].mean())} if k.startswith("A") else {"dir": "u", "pos": float(Q[:, 1].mean())}
levels = {k: v["elev"] for k, v in J["levels"].items()}

elements = {}
for tag, e in J["elements"].items():
    com, tipo, cr = e["com"] or "", e["tipo"] or "", e["cat_revit"]
    if cr == "columna":
        cat = "columna"
    elif cr == "viga":
        cat = "viga"
    elif cr == "cimentacion" or tipo.startswith("ZR_") or tipo.startswith("CIM_ESC"):
        cat = "zapata"
    elif "ESCALERA" in com:
        cat = "escalera"
    elif "FALSO_PISO" in com:
        cat = "falsopiso"
    elif cr == "piso":
        cat = "losa"
    else:
        continue
    v = L3(e["v"]).astype(np.float32)
    elements[tag] = {"cls": cr, "cat": cat, "tipo": tipo, "com": com, "name": e["name"], "level": e["level"] or None,
                     "guid": tag, "psets": {"Revit": {"Volumen": e["vol"], "Material": e["material"]}},
                     "v": v, "f": np.asarray(e["f"], np.int32), "bbox": (v.min(0).tolist(), v.max(0).tolist())}

bars = []
for b in J["bars"]:
    if len(b["pl"]) < 2:
        continue
    p = (b["com"] or "").split("|")
    t = b["tipo"] or ""
    bars.append({"id": b["id"], "grp": p[0], "host": p[1] if len(p) > 1 else b["host"], "role": p[2] if len(p) > 2 else "",
                 "rest": p[3:], "tipo": t, "d": t.split("_")[1].replace("in", "") if "_" in t else "", "db": b["db"],
                 "L": b["L"], "segs": [None] * 6, "shape": b["forma"], "spacing": None, "nset": b["nset"],
                 "pl": L3(b["pl"]).astype(np.float32)})

pickle.dump({"grids": grids, "levels": levels, "theta_deg": math.degrees(th), "elements": elements, "bars": bars,
             "property": []}, open("model_all.pkl", "wb"))
print(len(elements), len(bars), collections.Counter(x["cat"] for x in elements.values()),
      collections.Counter(b["d"] for b in bars))
