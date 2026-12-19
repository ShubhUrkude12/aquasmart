"""AquaSmart backend (Flask) - v2: saved data, add/delete fields, more crops. Data is DEMO data.
Run:  pip install -r requirements.txt && python app.py   ->  http://127.0.0.1:5000
"""
import os, json, random, time
from datetime import datetime
from flask import Flask, jsonify, request, abort

app = Flask(__name__, static_folder="public", static_url_path="")

CROPS = {"Cotton": dict(kc=1.10, r=800, p=.60), "Soybean": dict(kc=1.05, r=600, p=.50),
         "Wheat": dict(kc=1.00, r=600, p=.50), "Tomato": dict(kc=1.15, r=500, p=.40),
         "Orange": dict(kc=.75, r=900, p=.50), "Sugarcane": dict(kc=1.15, r=900, p=.65),
         "Maize": dict(kc=1.10, r=600, p=.55), "Gram": dict(kc=1.00, r=500, p=.50),
         "Onion": dict(kc=1.05, r=400, p=.35)}
SOILS = {"Sandy": (18, 8), "Loam": (28, 14), "Clay": (38, 22)}   # (field capacity %, wilting point %)
SCEN = {"normal": dict(t=30, rain=[0, 12, 25, 0, 6, 18, 0]),
        "elnino": dict(t=35, rain=[0, 0, 3, 0, 0, 0, 2]),
        "heat":   dict(t=42, rain=[0] * 7)}

# ---- saved data: a JSON file. (On Vercel only /tmp is writable, so it may reset - use a real DB later) ----
DB = os.environ.get("AQUA_DB") or ("/tmp/aquasmart.json" if os.environ.get("VERCEL") else "aquasmart_data.json")
state = {"scenario": "elnino", "last": 0.0, "tick": 0}
FIELDS, LOG = [], []

def seed():
    random.seed(7); out = []
    for i, (n, v, c, s, a, m, au) in enumerate([
            ("North Plot", "Butibori", "Cotton", "Clay", 4, 27.0, False),
            ("Orange Grove", "Katol", "Orange", "Loam", 6, 21.5, True),
            ("River Field", "Hingna", "Soybean", "Loam", 3, 19.0, False),
            ("Tomato Shed", "Wardha", "Tomato", "Sandy", 1.5, 12.0, False)]):
        h, x = [], m + 6
        for k in range(24):
            x = max(5, x - random.uniform(.1, .5)); h.append(dict(i=k - 23, m=round(x, 1)))
        h[-1]["m"] = m
        out.append(dict(id=i, name=n, village=v, crop=c, soil=s, acres=a, moisture=m, auto=au, history=h))
    return out

def save():
    try:
        with open(DB, "w") as fh: json.dump(dict(fields=FIELDS, log=LOG, state=state), fh)
    except Exception: pass

def load():
    try:
        with open(DB) as fh: d = json.load(fh)
        FIELDS[:] = d["fields"]; LOG[:] = d["log"]; state.update(d["state"])
    except Exception:
        FIELDS[:] = seed(); save()
load()

def get(fid):
    f = next((x for x in FIELDS if x["id"] == int(fid)), None)
    return f or abort(404)

def et0(t): return max(1.5, .18 * t - .9)

def geom(f):
    c = CROPS[f["crop"]]; fc, wp = SOILS[f["soil"]]
    return c, fc, wp, (fc - wp) / 100 * c["r"]

def trigger(f):
    c, fc, wp, _ = geom(f); return round(wp + (1 - c["p"]) * (fc - wp), 1)

def status(f):
    t = trigger(f)
    return "critical" if f["moisture"] < t else "watch" if f["moisture"] < t + 3 else "ok"

def plan(f, sc):
    c, fc, wp, taw = geom(f); t, R = SCEN[sc]["t"], SCEN[sc]["rain"]
    def run(smart):
        W = min(taw, max(0, (f["moisture"] - wp) / 100 * c["r"])); rows = []; tot = 0
        for d in range(7):
            irr = 0
            if smart:
                if W / taw < 1 - c["p"] and R[d] < 5: irr = .9 * taw - W
            elif d % 2 == 0: irr = 35
            irr = round(irr); W = min(taw, W + irr); tot += irr
            e = et0(t) * c["kc"]; W = min(taw, max(0, W + R[d] * .8 - e))
            rows.append(dict(day=d + 1, rain=R[d], et=round(e, 1), moisture=round(wp + W / c["r"] * 100, 1), irrigate_mm=irr))
        return dict(total_mm=tot, days=rows)
    s, b = run(True), run(False)
    return dict(smart=s, traditional=b, saved_mm=max(0, b["total_mm"] - s["total_mm"]), trigger=trigger(f))

def irrigate(f, mm, by):
    c, fc, wp, _ = geom(f)
    f["moisture"] = round(min(fc, f["moisture"] + mm / c["r"] * 100), 1)
    LOG.insert(0, dict(time=datetime.now().strftime("%H:%M:%S"), field=f["name"], mm=mm,
                       litres=round(mm * 4046.86 * f["acres"]), by=by))
    del LOG[50:]

def tick():
    """Demo sensor clock: 1 tick (~4 s) = 1 day of drying."""
    if time.time() - state["last"] < 3.5: return
    state["last"] = time.time(); state["tick"] += 1
    sc = SCEN[state["scenario"]]
    for f in FIELDS:
        c, fc, wp, taw = geom(f)
        f["moisture"] = round(max(wp, f["moisture"] - et0(sc["t"]) * c["kc"] / c["r"] * 100 + random.uniform(-.15, .15)), 1)
        if f["auto"] and f["moisture"] < trigger(f):
            irrigate(f, round(.9 * taw - (f["moisture"] - wp) / 100 * c["r"]), "auto")
        f["history"].append(dict(i=state["tick"], m=f["moisture"])); del f["history"][:-40]
    save()

def pub(f):
    return {k: f[k] for k in ("id", "name", "village", "crop", "soil", "acres", "moisture", "auto")} | \
           dict(trigger=trigger(f), status=status(f))

@app.get("/")
def index(): return app.send_static_file("index.html")

@app.get("/api/meta")
def meta(): return jsonify(crops=list(CROPS), soils=list(SOILS))

@app.get("/api/fields")
def fields(): tick(); return jsonify(scenario=state["scenario"], fields=[pub(f) for f in FIELDS])

@app.post("/api/fields")
def add_field():
    d = request.json or {}
    if d.get("crop") not in CROPS or d.get("soil") not in SOILS: return jsonify(error="bad crop/soil"), 400
    try: ac = max(.1, min(500, float(d.get("acres", 1)))); mo = max(5, min(45, float(d.get("moisture", 20))))
    except (TypeError, ValueError): return jsonify(error="bad number"), 400
    f = dict(id=max([x["id"] for x in FIELDS], default=-1) + 1, name=(d.get("name") or "My field")[:30],
             village=(d.get("village") or "")[:30], crop=d["crop"], soil=d["soil"], acres=ac, moisture=mo, auto=False,
             history=[dict(i=state["tick"], m=mo)])
    FIELDS.append(f); save(); return jsonify(pub(f))

@app.delete("/api/fields/<int:fid>")
def del_field(fid): FIELDS.remove(get(fid)); save(); return jsonify(ok=True)

@app.get("/api/fields/<int:fid>")
def field(fid):
    f = get(fid); return jsonify(pub(f) | dict(history=f["history"], plan=plan(f, state["scenario"])))

@app.post("/api/scenario")
def scenario():
    s = (request.json or {}).get("scenario")
    if s not in SCEN: return jsonify(error="unknown scenario"), 400
    state["scenario"] = s; save(); return jsonify(ok=True)

@app.post("/api/irrigate")
def irr():
    d = request.json or {}; f = get(d["field_id"]); irrigate(f, float(d.get("mm", 20)), "manual"); save(); return jsonify(pub(f))

@app.post("/api/auto")
def auto():
    d = request.json or {}; f = get(d["field_id"]); f["auto"] = bool(d.get("on")); save(); return jsonify(pub(f))

@app.post("/api/sensor")   # real ESP32: POST {"field_id":0,"moisture":23.4}
def sensor():
    d = request.json or {}; f = get(d["field_id"])
    f["moisture"] = max(0, min(60, float(d["moisture"]))); f["history"].append(dict(i=state["tick"], m=f["moisture"])); del f["history"][:-40]
    save(); return jsonify(ok=True)

@app.post("/api/reset")
def reset(): FIELDS[:] = seed(); LOG.clear(); save(); return jsonify(ok=True)

@app.get("/api/log")
def log(): return jsonify(LOG)

@app.get("/api/summary")
def summary():
    P = [(f, plan(f, state["scenario"])) for f in FIELDS]
    smart = sum(p["smart"]["total_mm"] * f["acres"] for f, p in P); trad = sum(p["traditional"]["total_mm"] * f["acres"] for f, p in P)
    return jsonify(smart_kl=round(smart * 4.04686), trad_kl=round(trad * 4.04686), saved_kl=round((trad - smart) * 4.04686),
                   saved_pct=round((trad - smart) / trad * 100) if trad else 0,
                   critical=sum(status(f) == "critical" for f in FIELDS), fields=len(FIELDS))

if __name__ == "__main__":
    app.run(debug=True, port=5000)
