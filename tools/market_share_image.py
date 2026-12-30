"""Make the social share picture for one month's market page.

Usage: python3 tools/market_share_image.py 2026-11
Writes static/img/market/<month>-share.png (1200x630) from content/market/<month>.json.
Needs Google Chrome (or Chromium) on the machine; Netlify's build does not run this.
The monthly market task runs it after adding the month's JSON and commits the picture.
"""
import html, importlib.util, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location("build", os.path.join(ROOT, "build.py"))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)
esc = html.escape


def change_text(c):
    mt = re.match(r"\s*(Up|Down)\s+([\d.]+%)", c)
    if mt:
        return ("\u25B2 " if mt.group(1) == "Up" else "\u25BC ") + mt.group(2)
    return c


def short_month(label):
    return label.split()[0][:3] + " " + label.split()[-1]


def page(m):
    st = {t["name"]: t for t in m["stats"]}
    sr = m.get("series") or {}
    price = st["Median sale price"]
    line = b._spark_dark(sr["median_price"], 460, 150) if sr.get("median_price") else ""
    supply = st.get("Months of supply")
    note = b.supply_note(supply["value"]) if supply else ""
    supply_sub = note.split(" (")[0].replace(" market", "") if note else supply["change"] if supply else ""
    boxes = ""
    for name, sub in (("Homes sold", None), ("Days on market", None), ("Months of supply", supply_sub)):
        t = st.get(name)
        if not t:
            continue
        boxes += (f'<div class="m"><div class="v">{esc(t["value"])}</div><div class="k">{esc(name)}</div>'
                  f'<div class="d">{esc(sub if sub is not None else change_text(t["change"]))}</div></div>')
    logo = open(os.path.join(ROOT, "static", "img", "logo.svg")).read()
    pc = change_text(price["change"])
    chip = f'{esc(pc)} <span>vs. {esc(short_month(m["compare_label"]))}</span>' if pc != price["change"] else esc(pc)
    return f'''<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Charis+SIL:wght@400;700&family=Inter:wght@400;500;600;700&display=swap">
<style>
body{{margin:0;width:1200px;height:630px;overflow:hidden;font-family:Inter,sans-serif}}
.c{{position:relative;width:1200px;height:630px;box-sizing:border-box;padding:48px 64px;color:#fff;
background:radial-gradient(700px 420px at 88% 0%,rgba(127,162,255,.40),transparent 60%),radial-gradient(500px 300px at 0% 100%,rgba(255,90,85,.18),transparent 60%),linear-gradient(155deg,#011E60 0%,#0B2A78 55%,#1B3C92 100%)}}
.c:before{{content:"";position:absolute;inset:0;background-image:radial-gradient(rgba(255,255,255,.10) 1px,transparent 1.3px);background-size:24px 24px;-webkit-mask-image:linear-gradient(90deg,transparent 30%,#000 100%)}}
.c:after{{content:"";position:absolute;left:0;right:0;top:0;height:8px;background:linear-gradient(90deg,#7FA2FF,#fff 60%,#FF5A55)}}
.top{{display:flex;justify-content:space-between;align-items:center;position:relative}}
.logo{{background:#fff;border-radius:16px;padding:12px 18px;display:flex}} .logo svg{{height:58px;width:auto}}
.kick{{font-size:18px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:#C9D3EA}} .kick b{{color:#FF8A86}}
h1{{font-family:"Charis SIL",serif;font-weight:400;font-size:46px;line-height:1.1;margin:30px 0 0;position:relative}}
.row{{display:grid;grid-template-columns:1fr 470px;gap:30px;margin-top:16px;position:relative;align-items:end}}
.lab{{font-size:20px;color:#AFC0E6}} .big{{font-size:92px;font-weight:700;letter-spacing:-.035em;line-height:1;margin:4px 0 12px}}
.chip{{display:inline-flex;gap:10px;align-items:center;background:rgba(255,255,255,.14);border-radius:12px;padding:10px 16px;font-size:22px;font-weight:600}} .chip span{{color:#C9D3EA;font-weight:400}}
.mini{{display:flex;gap:16px;margin-top:20px}}
.m{{background:rgba(255,255,255,.09);border:1px solid rgba(255,255,255,.14);border-radius:16px;padding:14px 18px;min-width:150px}}
.m .v{{font-size:34px;font-weight:700;letter-spacing:-.02em}} .m .k{{font-size:15px;color:#AFC0E6;margin-top:2px}}
.m .d{{font-size:15px;color:#fff;margin-top:6px;font-weight:600}}
.foot{{position:absolute;left:64px;right:64px;bottom:24px;display:flex;justify-content:space-between;font-size:16px;color:#AFC0E6}}
.foot b{{color:#fff;font-weight:600}}
</style></head><body><div class="c">
<div class="top"><div class="logo">{logo}</div><div class="kick">Market report &middot; <b>{esc(m["label"])}</b></div></div>
<h1>Greater Baton Rouge housing market</h1>
<div class="row"><div>
<div class="lab">Median sale price</div><div class="big">{esc(price["value"])}</div>
<div class="chip">{chip}</div>
<div class="mini">{boxes}</div></div>
<div style="padding-bottom:110px">{line}</div></div>
<div class="foot"><span>Public GBRAR data &middot; Greater Baton Rouge vs. {esc(m["compare_label"])}</span><b>gaspardandcorealestate.com</b></div>
</div></body></html>'''


def main(month):
    m = json.load(open(os.path.join(ROOT, "content", "market", f"{month}.json")))
    chrome = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None) or "/opt/pw-browsers/chromium"
    out = os.path.join(ROOT, "static", "img", "market", f"{month}-share.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        src = os.path.join(d, "share.html")
        open(src, "w").write(page(m))
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--hide-scrollbars", "--force-device-scale-factor=1",
                        "--window-size=1200,630", "--virtual-time-budget=5000", f"--screenshot={out}", "file://" + src],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(out)


if __name__ == "__main__":
    main(sys.argv[1])
