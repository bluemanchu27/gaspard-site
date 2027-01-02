import re
#!/usr/bin/env python3
"""Builds the Gaspard & Co Real Estate website.

Reads the content files in content/ and writes the finished site to dist/.
Uses only Python's standard library, so Netlify can run it with no setup.

  python3 build.py              # build for the live site (Netlify runs this)
  python3 build.py --preview    # one-file-per-page preview with photos built in
"""
import base64, html, json, os, re, shutil, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
STATIC = os.path.join(ROOT, "static")
OUT = os.path.join(ROOT, "dist")
PREVIEW = "--preview" in sys.argv

esc = html.escape


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def slugify(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def last_first(name):
    parts = name.split(" ", 1)
    return (parts[1] if len(parts) > 1 else parts[0], parts[0])


def digits(phone):
    return re.sub(r"\D", "", phone or "")


# ---------------------------------------------------------------- content
SITE = load(os.path.join(CONTENT, "site.json"))
LANDING = load(os.path.join(CONTENT, "gaspard-team-landing.json"))
FAQ_PATH = os.path.join(CONTENT, "faq.json")
FAQ = load(FAQ_PATH) if os.path.exists(FAQ_PATH) else {"groups": []}

AGENTS = []
for fn in sorted(os.listdir(os.path.join(CONTENT, "agents"))):
    if fn.endswith(".json"):
        a = load(os.path.join(CONTENT, "agents", fn))
        if a.get("hidden"):
            continue
        a["slug"] = slugify(a["name"])
        AGENTS.append(a)
AGENTS.sort(key=lambda a: last_first(a["name"]))
BY_SLUG = {a["slug"]: a for a in AGENTS}

TEAMS = []
for fn in sorted(os.listdir(os.path.join(CONTENT, "teams"))):
    if fn.endswith(".json"):
        t = load(os.path.join(CONTENT, "teams", fn))
        t["slug"] = fn[:-5]
        t["members"] = sorted([a for a in AGENTS if a.get("team") == t["slug"]], key=lambda a: (not a.get("team_lead"), last_first(a["name"])))  # team lead first, then A-Z
        TEAMS.append(t)
TEAMS.sort(key=lambda t: t.get("order", 99))
TEAM_NAME = {t["slug"]: t["name"] for t in TEAMS}

MARKET = []  # monthly market reports, newest first (content/market/YYYY-MM.json)
_mdir = os.path.join(CONTENT, "market")
if os.path.isdir(_mdir):
    MARKET = sorted((load(os.path.join(_mdir, fn)) for fn in os.listdir(_mdir) if fn.endswith(".json")),
                    key=lambda m: m["month"], reverse=True)

COMPANY = esc(SITE["company"])
OFFICE = esc(SITE["office_phone"])
FULL_ADDRESS = SITE["address"] + (" " + SITE["postal_code"] if SITE.get("postal_code") else "")
CSS = open(os.path.join(STATIC, "style.css"), encoding="utf-8").read()
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Charis+SIL:ital,wght@0,400;0,700;1,400&amp;family=Inter:wght@300;400;500;600&amp;display=swap">')


# ---------------------------------------------------------------- links
def url(path):
    """Site link. Live site: clean /agents/name/ style. Preview: relative file links."""
    return "/" + path if not PREVIEW else path


def page_url(path):
    if PREVIEW:  # preview pages are flat files side by side
        return "index.html" if path == "" else path.replace("/", "--") + ".html"
    return url("") if path == "" else url(path + "/")


def img(src):
    return src if not PREVIEW else src.lstrip("/")


# ---------------------------------------------------------------- shared parts
BASE = (SITE.get("site_url") or "https://gaspardandcorealestate.com").rstrip("/")
ORG_ID = BASE + "/#organization"


def ld_script(data):
    return '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + '</script>'


LOUISIANA = {"@type": "State", "name": "Louisiana", "containedInPlace": {"@type": "Country", "name": "United States"}}


def area_ld():
    """Parishes and towns served, each town tied to its parish so same-named places elsewhere can't be confused."""
    groups = SITE.get("service_areas") or [{"parish": n, "towns": []} for n in SITE.get("area_served", [])]
    out = []
    for g in groups:
        parish = {"@type": "AdministrativeArea", "name": g["parish"] + ", Louisiana", "containedInPlace": LOUISIANA}
        out.append(parish)
        for t in g.get("towns", []):
            out.append({"@type": "City", "name": t + ", Louisiana",
                        "containedInPlace": {"@type": "AdministrativeArea", "name": g["parish"] + ", Louisiana"}})
    return out


def parishes_sentence():
    names = [g["parish"].replace(" Parish", "") for g in SITE.get("service_areas", [])]
    if not names:
        return ""
    return (", ".join(names[:-1]) + " and " + names[-1]) if len(names) > 1 else names[0]


def areas_html():
    groups = SITE.get("service_areas", [])
    if not groups:
        return ""
    rows = "".join(f'<li><strong>{esc(g["parish"])}</strong><span>{esc(", ".join(g["towns"]))}</span></li>' for g in groups)
    return ('<section class="block rule" style="max-width:720px" id="areas" aria-labelledby="ar"><h2 id="ar" style="font-size:32px">Areas we serve</h2>'
            f'<p class="lede" style="font-size:17px">{esc(SITE.get("areas_intro", ""))}</p>'
            f'<ul class="areas">{rows}</ul></section>')


def org_ld():
    street, _, rest = SITE["address"].partition(",")
    parts = [x.strip() for x in rest.split(",")]
    addr = {"@type": "PostalAddress", "streetAddress": street.strip(),
            "addressLocality": parts[0] if parts else "", "addressRegion": parts[1] if len(parts) > 1 else "LA",
            "addressCountry": "US"}
    if SITE.get("postal_code"):
        addr["postalCode"] = SITE["postal_code"]
    org = {"@context": "https://schema.org", "@type": "RealEstateAgent", "@id": ORG_ID,
           "name": SITE["company"], "legalName": SITE.get("legal_name", ""), "url": BASE + "/",
           "logo": BASE + "/img/logo.svg", "image": BASE + "/img/office-sketch.jpg",
           "telephone": "+1-" + SITE["office_phone"], "email": SITE["office_email"], "address": addr,
           "foundingDate": "2026",
           "identifier": {"@type": "PropertyValue", "propertyID": "Louisiana Real Estate Commission brokerage license",
                          "value": SITE.get("brokerage_license", "")},
           "areaServed": area_ld()}
    if SITE.get("opening_hours"):
        org["openingHours"] = SITE["opening_hours"]
    if SITE.get("same_as"):
        org["sameAs"] = SITE["same_as"]
    return ld_script(org)


def agent_ld(a):
    slug = a["slug"]
    p = {"@context": "https://schema.org", "@type": "Person", "name": a["name"],
         "jobTitle": "Owner and REALTOR®" if slug == "scott-gaspard" else "REALTOR®",
         "url": f"{BASE}/agents/{slug}/", "image": BASE + (a.get("page_photo") or a["photo"]),
         "worksFor": {"@type": "RealEstateAgent", "@id": ORG_ID, "name": SITE["company"]},
         "telephone": "+1-" + (a.get("mobile") or SITE["office_phone"])}
    if a.get("email"):
        p["email"] = a["email"]
    links = [l["url"] for l in a.get("review_links", []) if l.get("url", "").strip()]
    if links:
        p["sameAs"] = links
    return ld_script(p)


def head(title, desc, canonical="", noindex=False, image="/img/office-sketch.jpg"):
    """Page head. Live site adds canonical, social preview (Open Graph) tags and, for private pages, noindex."""
    meta = ""
    if not PREVIEW:
        if noindex:
            meta += '<meta name="robots" content="noindex">\n'
        if canonical:
            meta += f'<link rel="canonical" href="{canonical}">\n'
        og_url = f'<meta property="og:url" content="{canonical}">\n' if canonical else ""
        meta += (f'<meta property="og:type" content="website">\n<meta property="og:site_name" content="{COMPANY}">\n'
                 f'<meta property="og:title" content="{title}">\n<meta property="og:description" content="{desc}">\n{og_url}'
                 f'<meta property="og:image" content="{BASE}{image}">\n<meta name="twitter:card" content="summary_large_image">\n')
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'<title>{title}</title>\n<meta name="description" content="{desc}">\n' + meta +
            f'<link rel="icon" href="{img("/img/logo.svg")}">\n{FONTS}\n'
            f'<link rel="stylesheet" href="{url("style.css")}">\n</head>\n<body>\n')


def header(current):
    def nav(path, label, key):
        cur = ' aria-current="page"' if key == current else ''
        return f'<a href="{page_url(path)}"{cur}>{label}</a>'
    search = nav("search", "Search", "search") if SITE.get("idx_embed", "").strip() else ""
    return (f'<header class="site"><div class="wrap"><a class="logo" href="{page_url("")}">'
            f'<img src="{img("/img/logo.svg")}" alt="{COMPANY}" width="360" height="223"></a>'
            f'<nav aria-label="Main">{search}{nav("agents", "Agents", "agents")}{nav("areas", "Areas", "areas")}{nav("market", "Market", "market")}{nav("about", "About", "about")}'
            f'<a href="tel:{digits(SITE["office_phone"])}">Call</a></nav></div></header>\n')


def footer():
    email = esc(SITE["office_email"])
    return (f'<footer class="site"><div class="wrap"><img src="{img("/img/logo.svg")}" alt="{COMPANY}" width="360" height="223" loading="lazy">'
            f'<div class="cols"><div><strong style="font-weight:600;color:var(--ink)">Office</strong><a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a></div>'
            f'<div><strong style="font-weight:600;color:var(--ink)">Email</strong><a href="mailto:{email}" style="overflow-wrap:anywhere">{email}</a></div>'
            f'<div><strong style="font-weight:600;color:var(--ink)">Address</strong><span>{esc(FULL_ADDRESS)}</span></div></div>'
            + (f'<p class="fine" style="color:var(--body)">Serving {esc(parishes_sentence())} parishes, Louisiana.</p>' if SITE.get("service_areas") else '')
            + f'<p class="fine">{esc(SITE["legal_name"])}. Licensed by the Louisiana Real Estate Commission, brokerage license {esc(SITE["brokerage_license"])}. '
            f'Equal Housing Opportunity. <a href="{page_url("privacy")}" style="color:inherit">Privacy</a></p>'
            + (f'<p class="fine"><a href="{page_url("agent-portal")}" rel="nofollow">Agent login</a></p>' if portal_live() else '')
            + '</div></footer>\n')


def portal_live():
    """The footer's Agent login link shows only when the portal is actually on the site."""
    return bool(PORTAL) and (PREVIEW or bool(PORTAL_LOGINS))


# Remembers which ad or link brought a visitor (utm_source / utm_campaign / utm_content) for this visit,
# and copies it into every hidden "source" field, so each form submission shows where it came from.
SOURCE_JS = ('<script>(function(){try{var q=new URLSearchParams(location.search),k="gc_src",'
             'v=["utm_source","utm_campaign","utm_content"].map(function(n){return q.get(n)}).filter(Boolean).join(" ");'
             'if(v)sessionStorage.setItem(k,v);else v=sessionStorage.getItem(k)||"";'
             'if(v)document.querySelectorAll(\'input[name="source"]\').forEach(function(i){i.value=v})}catch(e){}})();</script>\n')


def tail():
    return SOURCE_JS + "</body>\n</html>\n"


def card(a, sub=""):
    rl = f'<span class="rl">{esc(sub)}</span>' if sub else ''
    return (f'<a class="person" href="{page_url("agents/" + a["slug"])}"><span class="ph">'
            f'<img src="{img(a["photo"])}" alt="{esc(a["name"])}" loading="lazy" width="400" height="500"></span>'
            f'<span class="nm">{esc(a["name"])}</span>{rl}</a>')


def paragraphs(text):
    return "".join(f"<p>{esc(p.strip())}</p>" for p in re.split(r"\n\s*\n", text or "") if p.strip())


# ---------------------------------------------------------------- pages

def sign_svg():
    """Office sign over the sketch: starts unlit, the street lamps warm up, then the sign switches on bright."""
    logo = open(os.path.join(STATIC, "img", "logo.svg"), encoding="utf-8").read()
    paths = re.findall(r'<path[^>]*fill="([^"]+)"[^>]*d="([^"]+)"', logo)
    navy, red = [], []
    for i, (fill, d) in enumerate(paths):
        cls = "r" if fill.startswith("rgb(67") else "n"
        el = f'<path class="{cls}" d="{d}"/>'
        (red if cls == "r" else navy).append(el)
    outer = "M409 146 L619 168.5 L619 274.5 L408 256.5 Z"
    inner = "M418.75 150 L616.25 171.25 L616.25 268.75 L417.5 252.5 Z"
    return ('<svg class="sign" viewBox="0 0 949 924" aria-hidden="true" focusable="false">'
            '<defs><filter id="bloom" x="-60%" y="-90%" width="220%" height="280%"><feGaussianBlur stdDeviation="26"/></filter>'
            '<filter id="bloom2" x="-30%" y="-40%" width="160%" height="180%"><feGaussianBlur stdDeviation="9"/></filter>'
            '<radialGradient id="lampglow"><stop offset="0" stop-color="#FFC24A" stop-opacity="1"/><stop offset=".45" stop-color="#FFD27A" stop-opacity=".75"/>'
            '<stop offset="1" stop-color="#FFE3A6" stop-opacity="0"/></radialGradient></defs>'
            '<g class="lamps"><ellipse class="lamp l1" cx="78" cy="150" rx="78" ry="88" fill="url(#lampglow)"/>'
            '<ellipse class="lamp l2" cx="332" cy="172" rx="70" ry="80" fill="url(#lampglow)"/></g>'
            f'<path class="bloom wide" d="{outer}" filter="url(#bloom)"/><path class="bloom tight" d="{outer}" filter="url(#bloom2)"/>'
            f'<path class="face" d="{inner}"/>'
            f'<path class="frame f1" d="{outer}"/><path class="frame f2" d="{inner}"/>'
            '<g class="letters" transform="matrix(0.45 0.04275 -0.0055 0.45 437.26 152.1)">' + "".join(navy) + "".join(red) + '</g>'
            f'<path class="shade" d="{inner}"/></svg>')


def faq_html():
    groups = [g for g in FAQ.get("groups", []) if g.get("items")]
    if not groups:
        return ""
    out = ('<section class="faq" id="faq" aria-labelledby="fq"><div class="wrap"><div class="head"><h2 id="fq">'
           f'{esc(FAQ.get("heading", "Frequently asked questions"))}</h2></div>')
    if FAQ.get("intro"):
        out += f'<p class="lede">{esc(FAQ["intro"])}</p>'
    out += '<div class="faq-groups">'
    ld = []
    for g in groups:
        out += f'<div class="faq-group"><h3>{esc(g["name"])}</h3>'
        for it in g["items"]:
            out += f'<details><summary>{esc(it["q"])}</summary><p>{esc(it["a"])}</p></details>'
            ld.append({"@type": "Question", "name": it["q"], "acceptedAnswer": {"@type": "Answer", "text": it["a"]}})
        out += '</div>'
    out += '</div></div></section>'
    data = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": ld}, ensure_ascii=False).replace("</", "<\\/")
    return out + f'<script type="application/ld+json">{data}</script>'


def home():
    # All agents, A-Z (Scott, 20 Oct 2026: nobody left out). Set "home_preview" in site.json to show a hand-picked list instead.
    preview = AGENTS if SITE.get("home_show_all", True) else [BY_SLUG[x] for x in SITE.get("home_preview", []) if x in BY_SLUG]
    s = head(f"{COMPANY} | Baton Rouge Real Estate Agents", f"{COMPANY}, local real estate agents serving Greater Baton Rouge. Founded in 2026.", f"{BASE}/")
    s += header("home")
    s += ('<main><div class="wrap"><section class="hero">'
          '<div class="sketch-wrap"><script>try{if(sessionStorage.getItem("signSeen"))document.documentElement.classList.add("sign-seen");else sessionStorage.setItem("signSeen","1")}catch(e){}</script>'
          f'<img class="sketch" src="{img("/img/office-sketch-blank.jpg")}" alt="Drawing of the {COMPANY} office on Jones Creek Road, with the Gaspard &amp; Co Real Estate sign" width="949" height="924">'
          + sign_svg() + '</div>'
          f'<div class="copy"><p class="eyebrow tagline">{esc(SITE["home_eyebrow"])}</p>'
          f'<h1>{esc(SITE["home_headline"])}</h1><p>{esc(SITE["home_subline"])}</p>'
          f'<div class="actions"><a class="call" href="tel:{digits(SITE["office_phone"])}">Talk to an agent'
          f'<span style="font-weight:400;font-size:14px;opacity:.9">Call {OFFICE}</span></a>'
          f'<a class="arrow" href="{page_url("agents")}">See our agents</a></div></div></section></div>'
          + home_market_band() + signup_box("company-market-report", "Gaspard &amp; Co Real Estate") +
          f'<div class="wrap"><section class="block rule" aria-labelledby="ag"><div class="head"><h2 id="ag">Our agents</h2><a class="arrow" href="{page_url("agents")}">See all</a></div>'
          '<div class="grid all">'
          + "".join(card(a) for a in preview) +
          f'</div><p style="margin:32px 0 0"><a class="arrow" href="{page_url("agents")}">Meet all of our agents</a></p></section></div>' + home_areas_band() +
          '<section class="about" aria-labelledby="ab"><div class="wrap"><div class="inner"><span class="eyebrow">About the company</span>'
          f'<h2 id="ab">{COMPANY}</h2><p>{esc(SITE["company_story"])}</p></div></div></section>' + faq_html() + org_ld() + '</main>\n')
    return s + footer() + tail()


def home_market_band():
    """Warm light band with the latest market numbers (only when color mode is on and a report exists)."""
    if not SITE.get("home_color", True) or not MARKET:
        return ""
    m = MARKET[0]
    keep = [m["stats"][i] for i in (0, 1, 4)]
    tiles = "".join(f'<div class="hb-t"><div class="hb-n">{esc(t["name"])}</div><div class="hb-v">{esc(t["value"])}</div><div class="hb-c">{esc(t["change"])}</div></div>' for t in keep)
    return ('<style>.hb{background:#F7F3EC;color:var(--ink);padding:44px 0;border-top:1px solid #ECE5D8;border-bottom:1px solid #ECE5D8}.hb h2{font-size:clamp(28px,3.4vw,38px);margin-top:10px}'
            '.hb-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin-top:24px}'
            '.hb-t{background:#fff;border-top:3px solid var(--red);padding:16px 18px}.hb-n{font-size:13px;color:var(--muted)}'
            '.hb-v{font-family:var(--serif);font-size:34px;margin:4px 0;color:var(--navy)}.hb-c{font-size:14px;color:var(--muted)}.hb a.arrow{margin-top:22px}</style>'
            f'<section class="hb" aria-labelledby="hbh"><div class="wrap"><span class="eyebrow">Market report · {esc(m["label"])}</span>'
            f'<h2 id="hbh">The Greater Baton Rouge market this month</h2><div class="hb-g">{tiles}</div>'
            f'<a class="arrow" href="{BASE}/market/{m["month"]}/">Read the full {esc(m["label"])} report</a></div></section>')


def home_areas_band():
    """Tinted band with area guide cards (only when color mode is on and guides exist)."""
    if not SITE.get("home_color", True) or not AREAS:
        return ""
    cards = "".join(f'<a class="ha-c" href="{BASE}/areas/{a["slug"]}/"><span class="ha-k">{esc(a["parish"])}</span>'
                    f'<span class="ha-h">{esc(a["name"])}</span><span class="ha-a">Area guide</span></a>' for a in AREAS)
    return ('<style>.ha{background:var(--tint);padding:48px 0;margin-top:56px}.ha h2{font-size:clamp(28px,3.4vw,38px);margin-top:10px}'
            '.ha-g{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:22px}'
            '.ha-c{display:flex;flex-direction:column;gap:6px;background:#fff;border-top:4px solid var(--red);padding:20px;text-decoration:none;color:var(--ink)}'
            '.ha-c:hover{border-top-color:var(--navy)}.ha-k{font-size:12px;font-weight:600;letter-spacing:.14em;text-transform:uppercase;color:var(--red)}'
            '.ha-h{font-family:var(--serif);font-size:28px}.ha-a{font-size:14px;color:var(--muted)}</style>'
            f'<section class="ha" aria-labelledby="hah"><div class="wrap"><span class="eyebrow">Greater Baton Rouge</span>'
            f'<h2 id="hah">Area guides</h2><div class="ha-g">{cards}</div></div></section>')


def agents_page():
    s = head(f"Baton Rouge Real Estate Agents | {COMPANY}", f"Meet the local REALTORS® of {COMPANY}, serving buyers and sellers across Greater Baton Rouge.", f"{BASE}/agents/")
    s += header("agents")
    s += ('<main><div class="wrap"><section class="block"><span class="eyebrow">Our agents</span>'
          '<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">Meet our agents</h1>'
          '<div class="grid wide">' + "".join(card(a) for a in AGENTS) + '</div></section>')
    if TEAMS:
        s += '<section class="block rule" aria-labelledby="tt"><div class="head"><h2 id="tt">Our teams</h2></div><div class="teams">'
        for t in TEAMS:
            link = page_url("teams/" + t["slug"])
            pic = (f'<a href="{link}"><img class="group" src="{img(t["photo"])}" alt="{esc(t.get("photo_caption", t["name"]))}" loading="lazy"></a>'
                   if t.get("photo") else '<div class="placeholder">Team photo coming soon</div>')
            s += (f'<div class="team"><h3 class="label">{esc(t["name"])}</h3>{pic}'
                  f'<p style="margin:16px 0 0;display:flex;flex-wrap:wrap;gap:8px 28px"><a class="arrow" href="{link}">Meet the team</a>' + team_full_link(t) + '</p></div>')
        s += '</div></section>'
    s += '</div></main>\n'
    return s + footer() + tail()


SHOW_TEAM_LINKS = False  # Kenny-only launch: team and team-member "full page" links wait until every agent's page is ready


def team_full_link(t):
    """Each team card gets the same second link: the team's own website, or the team's page on this site."""
    if not SHOW_TEAM_LINKS:
        return ""
    if t.get("website", "").strip():
        return f'<a class="arrow" href="{esc(t["website"])}" target="_blank" rel="noopener">Visit the team\'s website</a>'
    if t["slug"] == LANDING_TEAM:
        return f'<a class="arrow" href="{page_url("gaspard-team")}">Visit the team\'s page</a>'
    return ""


def team_page(t):
    lead = next((a for a in t["members"] if a.get("team_lead")), None)
    # The Gaspard Team's main page is the /gaspard-team/ landing page; this directory entry points search engines there.
    main_page = LANDING_TEAM == t["slug"]
    canonical = BASE + ("/gaspard-team/" if main_page else f"/teams/{t['slug']}/")
    s = head(f"{esc(t['name'])} | {COMPANY}", f"{esc(t['name'])} at {COMPANY}.", canonical)
    s += header("agents")
    s += (f'<main><div class="wrap"><p class="back"><a class="arrow" href="{page_url("agents")}" style="font-size:14px">All agents</a></p>'
          f'<section class="block" style="padding-top:24px"><span class="eyebrow">Our teams</span>'
          f'<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">{esc(t["name"])}</h1>')
    if lead:
        s += f'<p class="lede">Led by <a href="{page_url("agents/" + lead["slug"])}">{esc(lead["name"])}</a></p>'
    if t.get("photo"):
        cap = esc(t.get("photo_caption", ""))
        s += (f'<div class="team" style="margin-top:28px"><img class="group" src="{img(t["photo"])}" alt="{cap}">'
              + (f'<p class="cap">{cap}, left to right</p>' if cap else '') + '</div>')
    s += '<div class="grid">' + "".join(card(a, "REALTOR® / Team Lead" if a.get("team_lead") else "") for a in t["members"]) + '</div></section></div></main>\n'
    return s + footer() + tail()


def curly(q):
    """Wrap a review in curly quotes unless it already has them."""
    q = q.strip()
    if q[:1] in "\u201c\"": return q
    return "\u201c" + q + "\u201d"

def reviews_html(a):
    quotes = [r for r in a.get("reviews", []) if r.get("quote", "").strip() and not r.get("pending")]  # pending = client hasn't OK'd it
    links = [l for l in a.get("review_links", []) if l.get("url", "").strip()]
    if not quotes and not links:
        return ""
    out = '<section class="reviews" aria-label="Client reviews"><h2>What clients say</h2>'
    for r in quotes:
        who = esc(r.get("client", ""))
        if r.get("detail"):
            who += " · " + esc(r["detail"])
        out += f'<blockquote><p>{esc(curly(r["quote"]))}</p><footer>{who}</footer></blockquote>'
    if links:
        out += '<div class="rlinks">' + "".join(
            f'<a class="arrow" href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l.get("label") or "Read more reviews")}</a>' for l in links) + '</div>'
    return out + '</section>'


def agent_page(a):
    name = esc(a["name"])
    team = TEAM_NAME.get(a.get("team", ""), "")
    bio = paragraphs(a.get("bio", "")) or '<p class="soon">Bio coming soon.</p>'
    photo = a.get("page_photo") or a["photo"]
    mobile = a.get("mobile", "")
    rows = ""
    if mobile:
        rows += f'<div><span>Mobile</span><span>{esc(mobile)}</span></div>'
    if a.get("email"):
        e = esc(a["email"])
        rows += f'<div><span>Email</span><span style="overflow-wrap:anywhere"><a href="mailto:{e}">{e}</a></span></div>'
    rows += f'<div><span>Office</span><span>{OFFICE}</span></div>'
    callnum = mobile or SITE["office_phone"]
    fp, fp_label, fp_out = full_page(a)
    fp_link = (f'<p class="fullpage"><a class="arrow" href="{fp}"' + (' target="_blank" rel="noopener"' if fp_out else '') + f'>{fp_label}</a></p>') if fp else ''
    s = head(f"{name}, REALTOR® in Baton Rouge | {COMPANY}", f"{name}, REALTOR® with {COMPANY}, helping buyers and sellers across Greater Baton Rouge.", f"{BASE}/agents/{a['slug']}/")
    s += header("agents")
    s += (f'<main><div class="wrap"><p class="back"><a class="arrow" href="{page_url("agents")}" style="font-size:14px">All agents</a></p>'
          f'<article class="agent"><div class="photo"><img src="{img(photo)}" alt="{name}"></div>'
          f'<div class="info"><span class="eyebrow">{esc(team) if team else "REALTOR®"}</span><h1>{name}</h1>'
          f'<a class="call" href="tel:{digits(callnum)}">Call {esc(callnum)}</a>' + fp_link +
          f'<div class="meta">{rows}</div><div class="bio">{bio}</div>{reviews_html(a)}</div></article></div>' + agent_ld(a) + '</main>\n')
    return s + footer() + tail()


def about_page():
    s = head(f"About | {COMPANY}", f"About {COMPANY}, a Baton Rouge real estate company at 6624 Jones Creek Rd.", f"{BASE}/about/")
    s += header("about")
    s += ('<main><div class="wrap"><section class="block" style="max-width:720px"><span class="eyebrow">About the company</span>'
          f'<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">{COMPANY}</h1>'
          f'<p class="lede" style="font-size:20px;line-height:1.7;margin-top:22px">{esc(SITE["company_story"])}</p></section>' + areas_html() +
          '<section class="block rule" style="max-width:720px"><h2 style="font-size:32px">Visit or call</h2>'
          '<div class="agent" style="padding:20px 0 0;display:block"><div class="meta">'
          f'<div><span>Office</span><span>{esc(FULL_ADDRESS)}</span></div>'
          f'<div><span>Phone</span><span><a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a></span></div>'
          f'<div><span>Email</span><span style="overflow-wrap:anywhere"><a href="mailto:{esc(SITE["office_email"])}">{esc(SITE["office_email"])}</a></span></div>'
          '</div></div></section>'
          '<section class="block rule" style="max-width:720px" id="contact"><h2 style="font-size:32px">Send us a message</h2>'
          '<p class="lede" style="font-size:17px">Tell us what you need and the right agent will get back to you.</p>'
          f'<form class="cform" id="cc" name="company-contact" method="POST" action="{page_url("thanks")}" data-netlify="true" netlify-honeypot="company" novalidate>'
          '<input type="hidden" name="form-name" value="company-contact">'
          '<input type="hidden" name="source" value="">'
          '<label class="hp">Leave this empty<input name="company" tabindex="-1" autocomplete="off"></label>'
          '<label for="cc-name">Name<input id="cc-name" name="name" autocomplete="name"></label>'
          '<label for="cc-phone">Phone<input id="cc-phone" name="phone" type="tel" autocomplete="tel"></label>'
          '<label for="cc-email">Email (optional)<input id="cc-email" name="email" type="email" autocomplete="email"></label>'
          '<label for="cc-need">I\'m looking to<select id="cc-need" name="need"><option>Sell</option><option>Buy</option><option>Buy and sell</option><option>Talk about joining Gaspard &amp; Co Real Estate</option><option>Something else</option></select></label>'
          '<label for="cc-msg">Message<textarea id="cc-msg" name="message"></textarea></label>'
          '<p class="err" id="cc-err" hidden>Please add your name and phone number.</p>'
          '<button type="submit">Send message</button></form>' + '<p style="font-size:12px;color:var(--muted);margin:10px 0 0"><a href="' + page_url("privacy") + '" style="color:inherit">Privacy</a></p>'
          '<script>(function(){var f=document.getElementById("cc");f.addEventListener("submit",function(e){var ok=["cc-name","cc-phone"].every(function(i){return document.getElementById(i).value.trim()!==""});document.getElementById("cc-err").hidden=ok;if(!ok)e.preventDefault();});})();</script>'
          '</section></div>' + org_ld() + '</main>\n')
    return s + footer() + tail()


def search_page():
    embed = SITE.get("idx_embed", "").strip()
    s = head(f"Search Homes | {COMPANY}", f"Search homes for sale with {COMPANY}.")
    s += header("search")
    s += '<main><div class="wrap"><section class="block"><span class="eyebrow">Search homes</span>'
    if embed:
        s += f'<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">Homes for sale</h1><div style="margin-top:28px">{embed}</div>'
    else:
        s += ('<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">Home search is coming soon</h1>'
              '<p class="lede">In the meantime, call the office and an agent will send you homes that fit what you want.</p>'
              f'<p style="margin-top:24px"><a class="call" href="tel:{digits(SITE["office_phone"])}">Call {OFFICE}</a></p>')
    s += '</section></div></main>\n'
    return s + footer() + tail()


# ---------------------------------------------------------------- agent portal (members only)
PORTAL_PATH = os.path.join(CONTENT, "portal.json")
PORTAL = load(PORTAL_PATH) if os.path.exists(PORTAL_PATH) else None
if PORTAL and not PORTAL.get("enabled", False):  # switched off: never publish the portal
    PORTAL = None
PORTAL_FILES = os.path.join(ROOT, "portal-files")
# Logins live only in the Netlify environment variable AGENT_PORTAL_LOGINS, never in this repository.
# Format: one "username:password" pair per agent, separated by spaces.
PORTAL_LOGINS = " ".join(os.environ.get("AGENT_PORTAL_LOGINS", "").split())


def portal_page():
    p = PORTAL
    s = head(f"Agent Portal | {COMPANY}", "Members only.", noindex=True)
    s = s.replace("</head>", '<meta name="robots" content="noindex, nofollow">\n</head>', 1)
    s += header("")
    s += ('<main><div class="wrap"><section class="block" style="max-width:820px"><span class="eyebrow">Agents only</span>'
          '<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">Agent portal</h1>'
          f'<p class="lede">{esc(p.get("intro", ""))}</p></section>')
    for sec in p.get("sections", []):
        s += f'<section class="block rule portal" style="max-width:820px"><h2>{esc(sec["title"])}</h2><ul class="formlist">'
        for it in sec.get("items", []):
            f = (it.get("file") or "").strip()
            if f and os.path.exists(os.path.join(PORTAL_FILES, f)):
                ext = f.rsplit(".", 1)[-1].upper() if "." in f else "FILE"
                s += (f'<li><a href="{url("agent-portal/files/" + f)}" download>{esc(it["title"])}</a>'
                      f'<span class="ext">{esc(ext)}</span></li>')
            else:
                s += f'<li class="soon"><span>{esc(it["title"])}</span><span class="ext">Coming soon</span></li>'
        s += '</ul></section>'
    s += f'<section class="block rule" style="max-width:820px"><p style="margin:0">{esc(p.get("contact", ""))}</p></section></div></main>\n'
    return s + footer() + tail()


def privacy_page():
    s = head(f"Privacy | {COMPANY}", "How Gaspard & Co Real Estate uses information from this website.")
    s += header("")
    s += ('<main><div class="wrap"><section class="block" style="max-width:640px">'
          '<h1 style="font-size:clamp(34px,5vw,48px)">Privacy</h1>'
          f'<p>{COMPANY} uses Google Analytics to understand how people find and use this website, such as which pages are visited '
          'and whether someone taps a phone number. Google Analytics uses cookies and collects information like your general location, '
          'device and the pages you view. It does not give us your name. You can learn more or opt out at '
          '<a href="https://tools.google.com/dlpage/gaoptout" rel="nofollow">tools.google.com/dlpage/gaoptout</a>.</p>'
          '<p>When you send us a form, we receive the name, phone, email and message you enter, and use them to reply to you and stay in touch. '
          'We do not sell your information. You can unsubscribe from our marketing emails at any time.</p>'
          '<p>When you open a page from a link in one of our emails, we can see that you opened it and how far you got.</p>'
          f'<p>Questions? Call the office at <a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a>.</p>'
          '</section></div></main>\n')
    return s + footer() + tail()


def thanks_page():
    s = head(f"Thank you | {COMPANY}", "Thanks for reaching out.", noindex=True)
    s += header("")
    s += ('<main><div class="wrap"><section class="block" style="max-width:640px"><span class="eyebrow">Message received</span>'
          '<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">Thank you.</h1>'
          '<p class="lede">We got your message and will be in touch soon. If you need us sooner, give the office a call.</p>'
          f'<p style="margin-top:24px"><a class="call" href="tel:{digits(SITE["office_phone"])}">Call {OFFICE}</a></p>'
          f'<p style="margin-top:28px"><a class="arrow" href="{page_url("")}">Back to the home page</a></p></section></div></main>\n')
    return s + footer() + tail()


SIGNUP_CSS = ('<style>.mr{background:var(--tint,#F5F5F2);padding:48px 0}.mr .box{background:#fff;border-top:4px solid #AD0908;padding:28px 24px;max-width:560px;margin:0 auto}'
              '.mr .mr-eye{font-size:12px;font-weight:700;letter-spacing:.16em;text-transform:uppercase;color:#AD0908}'
              '.mr h2{color:#011E60;font-size:clamp(26px,3.4vw,34px);line-height:1.12;margin:10px 0 8px}.mr p.mr-sub{margin:0 0 6px;font-size:16px}'
              '.mr form{display:flex;flex-direction:column;gap:12px;margin-top:10px}'
              '.mr label{font-size:13px;font-weight:500;color:#141414;display:flex;flex-direction:column;gap:6px}'
              '.mr input{font:inherit;font-weight:400;font-size:16px;color:#141414;background:#fff;border:1px solid #CFCFCA;padding:12px;width:100%;border-radius:0;box-sizing:border-box}'
              '.mr .mr-hint{font-size:13px;color:#6B6B68;margin-top:-4px}.mr .mr-err{font-size:13px;color:#AD0908}'
              '.mr button{font:inherit;font-weight:600;font-size:16px;background:#011E60;color:#fff;border:0;min-height:52px;cursor:pointer}'
              '.mr .mr-fine{font-size:13px;color:#6B6B68;margin:4px 0 0}.mr .hp{position:absolute;left:-9999px}</style>')


def signup_box(form_name, sender):
    """Monthly subdivision market report sign-up (Scott approved the wording Dec 18, 2026).
    form_name: Netlify form name. sender: who the email comes from, shown in the fine print."""
    p = form_name
    return (f'<section class="mr" id="report" aria-labelledby="{p}-h">' + SIGNUP_CSS + '<div class="wrap"><div class="box">'
            '<span class="mr-eye">Free monthly report</span>'
            f'<h2 id="{p}-h">Your subdivision\'s market report, every month</h2>'
            '<p class="mr-sub">How homes in your neighborhood are selling. One short email a month.</p>'
            f'<form id="{p}" name="{form_name}" method="POST" action="{page_url("thanks-report")}" data-netlify="true" netlify-honeypot="company" novalidate>'
            f'<input type="hidden" name="form-name" value="{form_name}">'
            '<label class="hp">Leave this empty<input name="company" tabindex="-1" autocomplete="off"></label>'
            f'<input type="hidden" name="source" id="{p}-src" value="">'
            f'<label for="{p}-name">Name<input id="{p}-name" name="name" autocomplete="name"></label>'
            f'<label for="{p}-email">Email<input id="{p}-email" name="email" type="email" autocomplete="email"></label>'
            f'<label for="{p}-sub">Your subdivision<input id="{p}-sub" name="subdivision" list="{p}-list" autocomplete="off"></label>'
            f'<datalist id="{p}-list"></datalist>'
            '<span class="mr-hint">Not sure? Leave it blank and we\'ll send the area report.</span>'
            f'<span class="mr-err" id="{p}-err" hidden>Enter your name and email.</span>'
            '<button type="submit">Send me the report</button>' + '<p style="font-size:12px;color:var(--muted);margin:10px 0 0"><a href="' + page_url("privacy") + '" style="color:inherit">Privacy</a></p>'
            f'<p class="mr-fine">You\'ll get one market email a month from {sender}. Unsubscribe anytime.</p>'
            '</form></div></div></section>'
            '<script>(function(){var p="' + p + '",f=document.getElementById(p),s=document.getElementById(p+"-sub"),l=document.getElementById(p+"-list"),done=false;'
            # load subdivision suggestions only when the box is used
            's.addEventListener("focus",function(){if(done)return;done=true;fetch("' + img("/subdivisions.json") + '").then(function(r){return r.json()}).then(function(a){'
            'l.innerHTML=a.map(function(n){var o=document.createElement("option");o.value=n;return o.outerHTML}).join("")}).catch(function(){})});'
            'f.addEventListener("submit",function(e){var n=document.getElementById(p+"-name").value.trim(),m=document.getElementById(p+"-email").value.trim();'
            'var ok=n!==""&&/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(m);document.getElementById(p+"-err").hidden=ok;if(!ok)e.preventDefault();});})();</script>')


def thanks_report_page():
    s = head(f"You're signed up | {COMPANY}", "Thanks for signing up for the monthly market report.", noindex=True)
    s += header("")
    s += ('<main><div class="wrap"><section class="block" style="max-width:640px"><span class="eyebrow">Monthly market report</span>'
          '<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">You\'re signed up.</h1>'
          '<p class="lede">Your first report will arrive with our next monthly update. Want numbers on your own home sooner? Give the office a call.</p>'
          f'<p style="margin-top:24px"><a class="call" href="tel:{digits(SITE["office_phone"])}">Call {OFFICE}</a></p>'
          f'<p style="margin-top:28px"><a class="arrow" href="{page_url("")}">Back to the home page</a></p></section></div></main>\n')
    return s + footer() + tail()


LANDING_TEAM = "gaspard-team"


def team_ld(team):
    """Structured data for the Gaspard Team landing page: the team, its agents and the brokerage it belongs to."""
    page = BASE + "/gaspard-team/"
    street, _, rest = SITE["address"].partition(",")
    parts = [x.strip() for x in rest.split(",")]
    addr = {"@type": "PostalAddress", "streetAddress": street.strip(), "addressLocality": parts[0] if parts else "",
            "addressRegion": parts[1] if len(parts) > 1 else "LA", "postalCode": SITE.get("postal_code", ""), "addressCountry": "US"}
    members = [{"@type": "Person", "name": a["name"], "url": f"{BASE}/agents/{a['slug']}/",
                "jobTitle": "REALTOR®, Team Lead" if a.get("team_lead") else "REALTOR®",
                "image": BASE + (a.get("page_photo") or a["photo"]),
                "worksFor": {"@id": ORG_ID}} for a in (team["members"] if team else [])]
    data = {"@context": "https://schema.org", "@graph": [
        {"@type": "RealEstateAgent", "@id": page + "#team", "name": team["name"] if team else "The Gaspard Team",
         "url": page, "image": BASE + (team.get("photo") if team and team.get("photo") else "/img/gaspard-team.jpg"),
         "description": f"The Gaspard Team at {SITE['company']} helps buyers and sellers in Baton Rouge, Denham Springs and the surrounding parishes.",
         "telephone": "+1-" + LANDING["cell"], "address": addr, "areaServed": area_ld(),
         "parentOrganization": {"@id": ORG_ID}, "employee": members,
         "sameAs": [u for u in [LANDING.get("zillow_url", "")] + SITE.get("team_same_as", []) if u.strip()]},
        {"@type": "WebPage", "@id": page + "#webpage", "url": page, "name": f"{team['name'] if team else 'The Gaspard Team'} | {SITE['company']}",
         "about": {"@id": page + "#team"}, "isPartOf": {"@type": "WebSite", "url": BASE + "/", "name": SITE["company"]}}]}
    return org_ld() + "\n" + ld_script(data)


def landing_page():
    L = LANDING
    tpl = open(os.path.join(ROOT, "templates", "gaspard-team.html"), encoding="utf-8").read()
    quotes = [r for r in L.get("reviews", []) if r.get("quote", "").strip()]
    if quotes:
        rv = "".join(f'<blockquote{" style=\"grid-column:1/-1\"" if r.get("wide") else ""}><p>{esc(r["quote"])}</p><footer>{esc(r.get("client", ""))}'
                     + (f' · {esc(r["detail"])}' if r.get("detail") else '') + '</footer></blockquote>' for r in quotes)
    else:
        rv = ""
    video = ""
    if L.get("video_url", "").strip():
        video = (f'<section class="rule" aria-label="Team video"><span class="eyebrow">Get to know us</span>'
                 f'<p style="margin-top:14px"><a class="more" href="{esc(L["video_url"])}" target="_blank" rel="noopener">Watch our team video</a></p></section>')
    team = next((t for t in TEAMS if t["slug"] == "gaspard-team"), None)
    people = ""
    for a in (team["members"] if team else []):
        role = "REALTOR® / Team Lead" if a.get("team_lead") else "REALTOR®"
        bio = "".join(f"<p>{esc(x.strip())}</p>" for x in a.get("bio", "").split("\n\n") if x.strip())
        people += (f'<article class="member"><img src="{img(a["photo"])}" alt="{esc(a["name"])}">'
                   f'<div class="mb"><div class="nm">{esc(a["name"])}</div><div class="rl">{role}</div>'
                   + (f'<div class="bio">{bio}</div>' if bio else '') + '</div></article>')
    why = ""
    W = L.get("why") or {}
    if W.get("blocks"):
        items = ""
        for i, w in enumerate(W["blocks"], 1):
            q = ""
            if w.get("quote", "").strip():
                cite = " · ".join(esc(x) for x in (w.get("client", ""), w.get("place", ""), w.get("year", "")) if x)
                q = f'<blockquote><p>“{esc(w["quote"])}”</p><footer>{cite}</footer></blockquote>'
            items += (f'<div class="why-item"><span class="why-n" aria-hidden="true">{i:02d}</span>'
                      f'<h3>{esc(w["heading"])}</h3><p>{esc(w.get("text", ""))}</p>{q}</div>')
        more = ""
        if W.get("more"):
            for r in W["more"]:
                cite = " · ".join(esc(x) for x in (r.get("client", ""), r.get("place", ""), r.get("source", "")) if x)
                more += f'<blockquote><p>“{esc(r["quote"])}”</p><footer>{cite}</footer></blockquote>'
            more = f'<div class="why-more"><h3>{esc(W.get("more_heading", ""))}</h3><div class="why-more-q">{more}</div></div>'
        why = (f'<section id="why" class="rule" aria-labelledby="wy"><span class="eyebrow">In our clients\' words</span>'
               f'<h2 id="wy" style="font-size:clamp(30px,4vw,40px);margin-top:10px">{esc(W.get("heading", ""))}</h2>'
               f'<p class="why-intro">{re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(W.get("intro", "")))}</p>'
               f'<p class="why-src"><span aria-hidden="true" style="letter-spacing:2px;color:var(--ink)">★★★★★</span> {esc(W.get("source", ""))}</p>'
               f'<div class="why">{items}</div>'
               f'{more}'
               f'<div class="why-links"><a class="more" href="{esc(L.get("zillow_url", ""))}" target="_blank" rel="noopener">Read more reviews on Zillow</a><a class="more" href="{esc(L.get("google_url", ""))}" target="_blank" rel="noopener">Read more reviews on Google</a></div>'
               f'<p class="why-cta">{esc(W.get("cta_lead", ""))} <a href="#value">{esc(W.get("cta_link", ""))}</a></p>'
               f'<p class="fine" style="margin:14px 0 0">{esc(W.get("footnote", ""))}</p></section>')
    rep = {
        "{{WHY}}": why,
        "{{CELL}}": digits(L["cell"]),
        "{{RATING}}": esc(L.get("rating_line", "")),
        "{{REVIEWS}}": rv,
        "{{ZILLOW}}": esc(L.get("zillow_url", "")),
        "{{GOOGLE}}": esc(L.get("google_url", "")),
        "{{HEADLINE}}": esc(L.get("headline", "")),
        "{{INTRO}}": esc(L.get("intro", "")),
        "{{VIDEO}}": video,
        "{{SIGNUP}}": signup_box("gaspard-team-market-report", "The Gaspard Team at Gaspard &amp; Co Real Estate"),
        "{{PEOPLE}}": people,
        "{{IMG}}": img("/img/").rstrip("/"),
        "{{THANKS}}": page_url("thanks"),
        "{{PRIVACY}}": page_url("privacy"),
        "{{OFFICE}}": OFFICE,
        "{{ADDRESS}}": esc(FULL_ADDRESS),
        "{{LEGAL}}": esc(SITE["legal_name"]),
        "{{LICENSE}}": esc(SITE["brokerage_license"]),
        "{{HOME}}": page_url(""),
        "{{SOURCEJS}}": SOURCE_JS,
        "{{HEADEXTRA}}": ("" if PREVIEW else f'<link rel="canonical" href="{BASE}/gaspard-team/">\n') + team_ld(team),
    }
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    if not quotes:
        tpl = re.sub(r'\s*<div class="reviews">\s*</div>', "", tpl)
    return tpl


def first_name(a):
    return a["name"].split(" ", 1)[0]


def full_page(a):
    """The one 'full page' link each agent's profile gets: their own landing page, or their team's page or website."""
    first = esc(first_name(a))
    if a.get("landing_page"):
        return page_url(a["slug"]), f"See {first}'s full page", False
    if not SHOW_TEAM_LINKS:
        return "", "", False
    t = next((t for t in TEAMS if t["slug"] == a.get("team")), None)
    if t and t.get("website", "").strip():
        return esc(t["website"]), "Visit the team's website", True
    if t and t["slug"] == LANDING_TEAM:
        return page_url("gaspard-team"), ("Visit Scott's page" if a["slug"] == "scott-gaspard" else "Visit the team's page"), False
    return "", "", False


def vcard(a):
    """'Save my contact' card: name, numbers, email, company and a small photo, so a client can add the agent to their phone in one tap."""
    first, last = (a["name"].split(" ", 1) + [""])[:2]
    def v(x):
        return str(x).replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
    lines = ["BEGIN:VCARD", "VERSION:3.0", f"N:{v(last)};{v(first)};;;", f"FN:{v(a['name'])}",
             f"ORG:{v(SITE['company'])}", f"TITLE:{v(a.get('title') or 'REALTOR')}"]
    if a.get("mobile"):
        lines.append(f"TEL;TYPE=CELL,VOICE:{a['mobile']}")
    lines.append(f"TEL;TYPE=WORK,VOICE:{SITE['office_phone']}")
    if a.get("email"):
        lines.append(f"EMAIL;TYPE=INTERNET:{a['email']}")
    lines.append(f"ADR;TYPE=WORK:;;{v(SITE['address'].split(',')[0])};Baton Rouge;LA;{SITE.get('postal_code', '')};USA")
    lines.append(f"URL:{BASE}/{a['slug']}/")
    pic = os.path.join(STATIC, a["photo"].lstrip("/"))  # the small site headshot (standard library only, Netlify has no image tools)
    if os.path.exists(pic) and os.path.getsize(pic) < 60000:
        lines.append("PHOTO;ENCODING=b;TYPE=JPEG:" + base64.b64encode(open(pic, "rb").read()).decode())
    lines.append("END:VCARD")
    return "\r\n".join(lines) + "\r\n"


def agent_landing_page(a):
    """One shared layout for every agent's own page (mirrors the Gaspard Team page, without the team's credentials).
    Sections with no content (highlights, review, bio) are simply left out, so a new agent's page still looks finished."""
    tpl = open(os.path.join(ROOT, "templates", "agent-landing.html"), encoding="utf-8").read()
    name, first = esc(a["name"]), esc(first_name(a))
    cell = a.get("mobile") or SITE["office_phone"]
    jump = ""
    why = ""
    hl = [h for h in a.get("highlights", []) if h.get("heading", "").strip()]
    if hl:
        items = "".join(f'<div class="why-item"><h3>{esc(h["heading"])}</h3><p>{esc(h.get("text", ""))}</p></div>' for h in hl)
        why = (f'<section id="why" class="rule" aria-labelledby="wy"><span class="eyebrow">Why clients choose {first}</span>'
               f'<h2 id="wy" style="font-size:clamp(30px,4vw,40px);margin-top:10px">{esc(a.get("highlights_heading", "") or "What " + first_name(a) + " brings to your move")}</h2>'
               f'<div class="why">{items}</div></section>')
        jump += f'<a href="#why">Why {first}</a>'
    # "pending": true = the client hasn't OK'd it yet; shown only in previews, never on the live site
    quotes = [r for r in a.get("reviews", []) if r.get("quote", "").strip() and (PREVIEW or not r.get("pending"))][:3]
    rv = ""
    if quotes:
        bq = ""
        for n, r in enumerate(quotes):
            who = " · ".join(esc(x) for x in (r.get("client", ""), r.get("detail", "")) if x.strip()) or "Client"
            tag = '<span class="pend">Client OK pending</span>' if r.get("pending") else ''
            who = who.replace("Zillow review", '<span style="white-space:nowrap">Zillow review</span>')
            bq += f'<blockquote class="{"q1" if n == 0 else "q2"}"><p>{esc(curly(r["quote"]))}</p><footer>{who}{tag}</footer></blockquote>'
        rv = (f'<section id="reviews" class="rule" aria-labelledby="rw"><span class="eyebrow">In a client\'s words</span>'
              f'<h2 id="rw" style="font-size:clamp(30px,4vw,40px);margin-top:10px">What clients say</h2><div class="bigq">{bq}</div>'
              f'<p class="why-cta">Thinking about selling? <a href="#value">Find out what your home is worth.</a></p></section>')
        jump += '<a href="#reviews">Reviews</a>'
    meet = ""
    if a.get("bio", "").strip():
        meet = (f'<section id="meet" class="rule" aria-labelledby="mt"><div class="meet2"><div><span class="eyebrow">Meet {first}</span>'
                f'<h2 id="mt">{name}</h2></div>'
                f'<div class="meet">{paragraphs(a.get("landing_bio") or a["bio"])}</div></div></section>')
        jump += f'<a href="#meet">Meet {first}</a>'
    rep = {
        "{{NAME}}": name, "{{FIRST}}": first, "{{SLUG}}": a["slug"], "{{VCF}}": ("#" if PREVIEW else f"/{a['slug']}/{a['slug']}.vcf"), "{{OFFICEDIGITS}}": digits(SITE["office_phone"]), "{{OGIMAGE}}": a.get("landing_photo") or a.get("page_photo") or a["photo"],
        "{{ROLE}}": esc(a.get("title") or "REALTOR®"),
        "{{HEADLINE}}": " ".join(f'<span style="display:inline-block">{p}</span>' for p in re.split(r"(?<=[.?!]) ", esc(a.get("headline") or "Ready to buy or sell? I'm a call away."))),  # each sentence starts its own line when the line is full
        "{{INTRO}}": esc(a.get("intro") or "I'll walk you through every step, from the first conversation to closing day."),
        "{{PHOTO}}": img(a.get("landing_photo") or a.get("page_photo") or a["photo"]),  # landing_photo: optional color headshot for the agent's own page; profiles stay black and white
        "{{CELL}}": digits(cell), "{{CELLTEXT}}": esc(cell),
        "{{JUMP}}": jump, "{{WHY}}": why, "{{REVIEWS}}": rv, "{{MEET}}": meet,
        "{{IMG}}": img("/img/").rstrip("/"), "{{THANKS}}": page_url("thanks"), "{{OFFICE}}": OFFICE,
        "{{ADDRESS}}": esc(FULL_ADDRESS), "{{ADDRESS_BR}}": esc(FULL_ADDRESS).replace(", ", "<br>", 1), "{{LEGAL}}": esc(SITE["legal_name"]), "{{LICENSE}}": esc(SITE["brokerage_license"]),
        "{{HOME}}": page_url(""), "{{SOURCEJS}}": SOURCE_JS,
        "{{HEADEXTRA}}": ("" if PREVIEW else f'<link rel="canonical" href="{BASE}/{a["slug"]}/">\n') + org_ld() + "\n" + agent_ld(a),
    }
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    return tpl


# ---------------------------------------------------------------- write
def inline_assets(s):
    def rep(m):
        path = os.path.join(STATIC, m.group(2))
        ext = path.rsplit(".", 1)[1].lower()
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "svg": "image/svg+xml", "webp": "image/webp"}[ext]
        with open(path, "rb") as f:
            return m.group(1) + f"data:{mime};base64," + base64.b64encode(f.read()).decode() + '"'
    s = re.sub(r'((?:src|href)=")(img/[^"]+)"', rep, s)
    s = s.replace('<link rel="stylesheet" href="style.css">', "<style>" + CSS + "</style>")
    return s


def use_webp(s):
    """Point <img> tags at the smaller .webp copy of a photo when one exists."""
    def rep(m):
        name = m.group(3)
        if os.path.exists(os.path.join(STATIC, "img", name + ".webp")):
            return f'{m.group(1)}{m.group(2)}{name}.webp"'
        return m.group(0)
    return re.sub(r'(src=")([^"]*?img/)([^"/]+)\.jpe?g"', rep, s)


_VER = {}


def add_versions(s):
    """Add ?v=<content hash> to image URLs so browsers fetch a photo again as soon as it changes."""
    import hashlib
    def rep(m):
        name = m.group(3)
        f = os.path.join(STATIC, "img", name)
        if not os.path.exists(f):
            return m.group(0)
        if name not in _VER:
            _VER[name] = hashlib.md5(open(f, "rb").read()).hexdigest()[:8]
        return f'{m.group(1)}{m.group(2)}{name}?v={_VER[name]}"'
    return re.sub(r'((?:src|href)=")(/img/)([^"?/]+)"', rep, s)


def google_tag(path, s):
    """Google Analytics tag on every public page (not the agent portal, not previews)."""
    gid = SITE.get("google_analytics_id", "").strip()
    if not gid or PREVIEW or not path.endswith(".html") or path.startswith("agent-portal"):
        return s
    tag = (f'<!-- Google tag (gtag.js) -->\n<script async src="https://www.googletagmanager.com/gtag/js?id={gid}"></script>\n'
           "<script>\n  window.dataLayer = window.dataLayer || [];\n  function gtag(){dataLayer.push(arguments);}\n"
           f"  gtag('js', new Date());\n\n  gtag('config', '{gid}');\n</script>\n")
    return s.replace("</head>", tag + "</head>", 1).replace("</body>", GA_EVENTS + "</body>", 1)


# Counts call and email taps, and finished form sends (on the thank-you page), as Google Analytics events.
# Nothing visible changes. Event names: call_click, email_click, lead_<form name> (e.g. lead_home_value).
GA_EVENTS = ("<script>(function(){if(typeof gtag!=='function')return;"
             "document.addEventListener('click',function(e){var a=e.target.closest&&e.target.closest('a[href^=\"tel:\"],a[href^=\"mailto:\"]');"
             "if(!a)return;gtag('event',a.getAttribute('href').indexOf('tel:')===0?'call_click':'email_click',{link_page:location.pathname});});"
             "document.addEventListener('submit',function(e){var n=e.target&&e.target.querySelector&&e.target.querySelector('input[name=\"form-name\"]');"
             "if(n&&!e.defaultPrevented){try{sessionStorage.setItem('gc_form',n.value)}catch(x){}}});"
             "if(/\\/thanks\\/?$/.test(location.pathname)){try{var f=sessionStorage.getItem('gc_form');"
             "if(f){sessionStorage.removeItem('gc_form');gtag('event','lead_'+f.replace(/[^a-z0-9]+/gi,'_').toLowerCase());}}catch(x){}}"
             "})();</script>\n")


# Bing Webmaster Tools site ownership check (home page only, invisible).
BING_VERIFY = '<meta name="msvalidate.01" content="89B83DAA62C91A5C2F8E22A0E898E8DB" />\n'


def write(path, s):
    s = use_webp(s)
    if path == "index.html" and not PREVIEW:
        s = s.replace("</head>", BING_VERIFY + "</head>", 1)
    s = google_tag(path, s)
    if not PREVIEW:
        s = add_versions(s)
    if PREVIEW:
        if path.endswith("/index.html"):
            path = path[:-len("/index.html")].replace("/", "--") + ".html"
        s = inline_assets(s)
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(s)



AREAS = []  # area guide pages (content/areas/*.json)
_adir = os.path.join(CONTENT, "areas")
if os.path.isdir(_adir):
    AREAS = sorted((load(os.path.join(_adir, fn)) for fn in os.listdir(_adir) if fn.endswith(".json")),
                   key=lambda a: a.get("order", 99))

MAG_CSS = ('<style>'
    '.mag-hero{background:var(--navy);color:#fff;padding:56px 0 48px}'
    '.mag-hero .eyebrow{color:#C9D3EA}.mag-hero h1{color:#fff;font-size:clamp(36px,5.4vw,60px);margin-top:14px;max-width:18ch}'
    '.mag-hero .dek{font-family:var(--serif);font-size:clamp(19px,2.2vw,23px);line-height:1.5;color:#E6EAF4;max-width:40ch;margin-top:18px}'
    '.mag-hero .upd{font-size:13px;color:#C9D3EA;margin-top:22px;letter-spacing:.04em}'
    '.mag-photo{margin:-28px 0 0;position:relative}.mag-photo img{width:100%;aspect-ratio:16/7;object-fit:cover;border-radius:4px}'
    '.mag-photo figcaption{font-size:13px;color:var(--muted);margin-top:8px}'
    '.mag-photo .ph{aspect-ratio:16/7;border-radius:4px;background:linear-gradient(135deg,#E8ECF5,#F5F5F2);display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:15px;border:1px dashed #B8C2D9}'
    '.mag-body{max-width:760px;margin:0 auto}'
    '.mag-sec{padding:44px 0 0}.mag-sec h2{font-size:clamp(26px,3vw,34px)}'
    '.mag-kicker{display:inline-block;font-size:12px;font-weight:600;letter-spacing:.16em;text-transform:uppercase;color:var(--red);margin-bottom:10px}'
    '.mk-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:12px;margin:26px 0 8px}'
    '.mk-tile{background:var(--tint);border-top:3px solid var(--navy);padding:16px 16px 14px}'
    '.mk-tile.lead{background:var(--navy);border-top-color:var(--red)}.mk-tile.lead .mk-n,.mk-tile.lead .mk-c{color:#C9D3EA}.mk-tile.lead .mk-v{color:#fff}'
    '.mk-n{font-size:13px;color:var(--muted);letter-spacing:.02em}.mk-v{font-family:var(--serif);font-size:32px;color:var(--ink);margin:4px 0 2px}.mk-c{font-size:14px;color:var(--body)}'
    '.mag-pull{font-family:var(--serif);font-size:clamp(21px,2.6vw,26px);line-height:1.45;color:var(--ink);border-left:4px solid var(--red);padding:4px 0 4px 22px;margin:30px 0}'
    '.mag-chart{margin:26px 0 6px;background:#fff;border:1px solid var(--line);padding:18px 18px 10px;border-radius:4px}'
    '.mag-chart h3{font-family:var(--sans);font-size:15px;font-weight:600;color:var(--ink)}.mag-chart p{font-size:13px;color:var(--muted);margin:2px 0 6px}'
    '.mag-chart svg{width:100%;height:auto;display:block}'
    '.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin-top:20px;padding:0;list-style:none}'
    '.facts li{background:var(--tint);padding:16px 18px;border-radius:4px;font-size:16px;line-height:1.55}'
    '.facts li strong{display:block;font-weight:600;color:var(--navy);font-size:13px;letter-spacing:.08em;text-transform:uppercase;margin-bottom:4px}'
    '.callout{background:#FBF3F3;border-left:4px solid var(--red);padding:18px 22px;margin-top:22px;font-size:16px;line-height:1.6}'
    '.tips{margin-top:18px;padding-left:20px}.tips li{margin:8px 0}.soon{color:var(--muted);font-style:italic}'
    '.mk-table{width:100%;border-collapse:collapse;margin-top:16px;font-size:16px}'
    '.mk-table th{text-align:left;font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:600;padding:8px 6px;border-bottom:2px solid var(--navy)}'
    '.mk-table td{padding:12px 6px;border-bottom:1px solid var(--line)}'
    '.mag-links{list-style:none;padding:0;margin-top:14px}.mag-links li{margin:10px 0}'
    '.mag-cta{background:var(--navy);color:#fff;margin-top:52px;padding:40px 0}.mag-cta h2{color:#fff;font-size:clamp(26px,3vw,34px)}'
    '.mag-cta p{color:#E6EAF4;font-size:18px;margin-top:10px}.mag-cta a{color:#fff}'
    '.mag-cta .btn{display:inline-block;margin-top:18px;background:var(--red);color:#fff;text-decoration:none;padding:12px 22px;border-radius:3px;font-weight:500}'
    '.mk-src{font-size:13px;color:var(--muted);margin-top:26px;line-height:1.55}'
    '.area-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px;margin-top:28px}'
    '.area-card{display:block;text-decoration:none;background:var(--tint);border-top:3px solid var(--navy);padding:20px}'
    '.fav-h{font-size:20px;margin-top:26px}.favs{list-style:none;padding:0;margin:10px 0 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}'
    '.favs li{background:var(--tint);border-left:3px solid var(--red);padding:16px 18px}.favs strong{color:var(--navy);font-weight:600;font-size:18px}.favs a{color:inherit}'
    '.favs span{display:block;font-size:16px;color:var(--body);margin-top:4px}.favs small{display:block;font-size:14px;color:var(--body);margin-top:6px}'
    '.area-card h3{font-size:26px}.area-card p{font-size:15px;color:var(--body);margin-top:6px}'
    '</style>')


def line_chart(labels, values, fmt, label, color="#011E60"):
    """Hand-drawn SVG line chart: navy line, red dot on the latest value, light grid, first/last/peak labels."""
    W, H, L, R, T, B = 720, 260, 64, 24, 20, 36
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.15 or 1
    lo, hi = lo - pad, hi + pad
    n = len(values)
    X = lambda i: L + i * (W - L - R) / (n - 1)
    Y = lambda v: T + (hi - v) * (H - T - B) / (hi - lo)
    out = f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{esc(label)}">'
    for k in range(4):
        v = lo + (hi - lo) * (k + 0.5) / 4
        out += (f'<line x1="{L}" x2="{W-R}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" stroke="#E3E3DF"/>'
                f'<text x="{L-10}" y="{Y(v)+4:.1f}" text-anchor="end" font-size="12" fill="#6B6B68">{esc(fmt(v))}</text>')
    pts = " ".join(f"{X(i):.1f},{Y(v):.1f}" for i, v in enumerate(values))
    area = f"{X(0):.1f},{H-B} " + pts + f" {X(n-1):.1f},{H-B}"
    gid = "g-" + re.sub(r"[^a-z]+", "-", label.lower()).strip("-")
    Pa = [(X(i), Y(v)) for i, v in enumerate(values)]
    da = f"M{Pa[0][0]:.1f},{H-B} L{Pa[0][0]:.1f},{Pa[0][1]:.1f}"
    for i in range(n - 1):
        p0, p1, p2, p3 = Pa[max(i - 1, 0)], Pa[i], Pa[i + 1], Pa[min(i + 2, n - 1)]
        ya, yb = min(p1[1], p2[1]), max(p1[1], p2[1])
        y1 = min(max(p1[1] + (p2[1] - p0[1]) / 6, ya), yb)
        y2 = min(max(p2[1] - (p3[1] - p1[1]) / 6, ya), yb)
        da += (f" C{p1[0] + (p2[0] - p0[0]) / 6:.1f},{y1:.1f} "
               f"{p2[0] - (p3[0] - p1[0]) / 6:.1f},{y2:.1f} {p2[0]:.1f},{p2[1]:.1f}")
    da += f" L{Pa[-1][0]:.1f},{H-B} Z"
    out += (f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{color}" stop-opacity=".22"/>'
            f'<stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs><path d="{da}" fill="url(#{gid})"/>')
    P = [(X(i), Y(v)) for i, v in enumerate(values)]
    d = f"M{P[0][0]:.1f},{P[0][1]:.1f}"
    for i in range(n - 1):  # Catmull-Rom to Bezier for a smooth line
        p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, n - 1)]
        ya, yb = min(p1[1], p2[1]), max(p1[1], p2[1])
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, min(max(p1[1] + (p2[1] - p0[1]) / 6, ya), yb))
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, min(max(p2[1] - (p3[1] - p1[1]) / 6, ya), yb))
        d += f" C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    out += f'<path d="{d}" fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round"/>'
    peak = values.index(max(values))
    for i in sorted({0, peak, n - 1}):
        last = i == n - 1
        out += f'<circle cx="{X(i):.1f}" cy="{Y(values[i]):.1f}" r="{6 if last else 4}" fill="{"#AD0908" if last else color}"/>'
        anchor = "end" if last else ("start" if i == 0 else "middle")
        out += (f'<text x="{X(i):.1f}" y="{Y(values[i])-12:.1f}" text-anchor="{anchor}" font-size="14" font-weight="600" '
                f'fill="{"#AD0908" if last else "#141414"}">{esc(fmt(values[i]))}</text>')
    for i in (0, n // 2, n - 1):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        out += f'<text x="{X(i):.1f}" y="{H-12}" text-anchor="{anchor}" font-size="12" fill="#6B6B68">{esc(labels[i])}</text>'
    return out + '</svg>'


def _smooth(P):
    """Smooth path through points; control points clamped so it never overshoots the data."""
    d = f"M{P[0][0]:.1f},{P[0][1]:.1f}"
    n = len(P)
    for i in range(n - 1):
        p0, p1, p2, p3 = P[max(i - 1, 0)], P[i], P[i + 1], P[min(i + 2, n - 1)]
        ya, yb = min(p1[1], p2[1]), max(p1[1], p2[1])
        y1 = min(max(p1[1] + (p2[1] - p0[1]) / 6, ya), yb)
        y2 = min(max(p2[1] - (p3[1] - p1[1]) / 6, ya), yb)
        d += f" C{p1[0] + (p2[0] - p0[0]) / 6:.1f},{y1:.1f} {p2[0] - (p3[0] - p1[0]) / 6:.1f},{y2:.1f} {p2[0]:.1f},{p2[1]:.1f}"
    return d


def _mon(lbl):
    return lbl.split()[0][:3]


def price_feature(labels, values):
    """Dark feature card: glowing price line, every month dotted, latest in red."""
    W, H, L, R, T, B = 600, 230, 18, 18, 34, 34
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.25 or 1
    lo2, hi2 = lo - pad, hi + pad
    n = len(values)
    X = lambda i: L + i * (W - L - R) / (n - 1)
    Y = lambda v: T + (hi2 - v) * (H - T - B) / (hi2 - lo2)
    P = [(X(i), Y(v)) for i, v in enumerate(values)]
    d = _smooth(P)
    out = (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Median sale price by month, {esc(labels[0])} to {esc(labels[-1])}">'
           '<defs><linearGradient id="pf-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7FA2FF" stop-opacity=".45"/>'
           '<stop offset="1" stop-color="#7FA2FF" stop-opacity="0"/></linearGradient>'
           '<linearGradient id="pf-line" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#9DB6FF"/><stop offset=".75" stop-color="#fff"/><stop offset="1" stop-color="#FF8A86"/></linearGradient>'
           '<filter id="pf-glow" x="-10%" y="-30%" width="120%" height="160%"><feGaussianBlur stdDeviation="4"/></filter></defs>')
    out += f'<path d="{d} L{P[-1][0]:.1f},{H-B} L{P[0][0]:.1f},{H-B} Z" fill="url(#pf-fill)"/>'
    out += f'<path d="{d}" fill="none" stroke="#7FA2FF" stroke-width="8" opacity=".55" filter="url(#pf-glow)"/>'
    out += f'<path d="{d}" fill="none" stroke="url(#pf-line)" stroke-width="3.5" stroke-linecap="round"/>'
    peak = values.index(hi)
    low = values.index(lo)
    for i, (x, y) in enumerate(P):
        if i == n - 1:
            out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="13" fill="#FF5A55" opacity=".25"/><circle cx="{x:.1f}" cy="{y:.1f}" r="6.5" fill="#FF5A55" stroke="#fff" stroke-width="2.5"/>'
        else:
            out += f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#fff" opacity=".85"/>'
    for i, tag in ((peak, "High"), (low, "Low")):
        if i in (n - 1,):
            continue
        x, y = P[i]
        ty = y - 14 if tag == "High" else y + 22
        anchor = "start" if i == 0 else "middle"
        out += f'<text x="{x:.1f}" y="{ty:.1f}" text-anchor="{anchor}" font-size="16" font-weight="600" fill="#fff">{tag} {esc(money(values[i]))}</text>'
    for i in range(n):
        anchor = "start" if i == 0 else ("end" if i == n - 1 else "middle")
        out += f'<text x="{X(i):.1f}" y="{H-8}" text-anchor="{anchor}" font-size="15" fill="{"#fff" if i == n - 1 else "#9FB0D6"}" font-weight="{600 if i == n - 1 else 400}">{esc(_mon(labels[i]))}</text>'
    return out + '</svg>'


def sold_bars(labels, values):
    """Rounded monthly bars: gradient blue, busiest month labeled, latest month red, dashed 12-month average."""
    W, H, L, R, T, B = 600, 260, 6, 6, 34, 38
    n = len(values)
    hi = max(values) * 1.12
    slot = (W - L - R) / n
    bw = slot * 0.62
    Y = lambda v: T + (hi - v) * (H - T - B) / hi
    avg = sum(values) / n
    peak = values.index(max(values))
    out = (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Homes sold by month, {esc(labels[0])} to {esc(labels[-1])}">'
           '<defs><linearGradient id="sb-g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3F5FA8"/><stop offset="1" stop-color="#A9BBE6"/></linearGradient>'
           '<linearGradient id="sb-pk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#011E60"/><stop offset="1" stop-color="#3F5FA8"/></linearGradient>'
           '<linearGradient id="sb-r" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#AD0908"/><stop offset="1" stop-color="#E0605C"/></linearGradient></defs>')
    for i, v in enumerate(values):
        x = L + i * slot + (slot - bw) / 2
        y = Y(v)
        fill = "url(#sb-r)" if i == n - 1 else ("url(#sb-pk)" if i == peak else "url(#sb-g)")
        out += f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{H-B-y:.1f}" rx="{min(8, bw/2):.1f}" fill="{fill}"/>'
        strong = i in (peak, n - 1)
        col = "#AD0908" if i == n - 1 else ("#011E60" if i == peak else "#6B7280")
        out += f'<text x="{x+bw/2:.1f}" y="{y-7:.1f}" text-anchor="middle" font-size="{17 if strong else 14}" font-weight="{700 if strong else 500}" fill="{col}">{v:,}</text>'
        out += f'<text x="{x+bw/2:.1f}" y="{H-8}" text-anchor="middle" font-size="15" fill="{"#AD0908" if i == n - 1 else "#6B6B68"}" font-weight="{600 if i == n - 1 else 400}">{esc(_mon(labels[i]))}</text>'
    ya = Y(avg)
    out += f'<line x1="{L}" x2="{W-R}" y1="{ya:.1f}" y2="{ya:.1f}" stroke="#C99A2E" stroke-width="1.5" stroke-dasharray="5 5"/>'
    return out + '</svg>', round(avg)



def spark_line(values, w=132, h=40, dark=False):
    """Mini version of the price card: smooth gradient line, soft fill, red latest dot."""
    if dark:
        return _spark_dark(values, w, h)
    lo, hi = min(values), max(values)
    rng = (hi - lo) or 1
    n = len(values)
    P = [(i * (w - 10) / (n - 1) + 4, h - 6 - (v - lo) * (h - 14) / rng) for i, v in enumerate(values)]
    d = _smooth(P)
    return (f'<svg class="spk" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
            '<defs><linearGradient id="sl-f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3F5FA8" stop-opacity=".25"/><stop offset="1" stop-color="#3F5FA8" stop-opacity="0"/></linearGradient>'
            '<linearGradient id="sl-l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#7FA2FF"/><stop offset=".7" stop-color="#011E60"/><stop offset="1" stop-color="#AD0908"/></linearGradient></defs>'
            f'<path d="{d} L{P[-1][0]:.1f},{h} L{P[0][0]:.1f},{h} Z" fill="url(#sl-f)"/>'
            f'<path d="{d}" fill="none" stroke="url(#sl-l)" stroke-width="2.5" stroke-linecap="round"/>'
            f'<circle cx="{P[-1][0]:.1f}" cy="{P[-1][1]:.1f}" r="7" fill="#AD0908" opacity=".18"/><circle cx="{P[-1][0]:.1f}" cy="{P[-1][1]:.1f}" r="3.5" fill="#AD0908"/></svg>')


def _spark_dark(values, w, h):
    lo, hi = min(values), max(values)
    rng = (hi - lo) or 1
    n = len(values)
    P = [(i * (w - 12) / (n - 1) + 4, h - 6 - (v - lo) * (h - 14) / rng) for i, v in enumerate(values)]
    d = _smooth(P)
    return (f'<svg class="spk" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
            '<defs><linearGradient id="sd-l" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#9DB6FF"/><stop offset=".75" stop-color="#fff"/><stop offset="1" stop-color="#FF8A86"/></linearGradient>'
            '<linearGradient id="sd-f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7FA2FF" stop-opacity=".4"/><stop offset="1" stop-color="#7FA2FF" stop-opacity="0"/></linearGradient></defs>'
            f'<path d="{d} L{P[-1][0]:.1f},{h} L{P[0][0]:.1f},{h} Z" fill="url(#sd-f)"/>'
            f'<path d="{d}" fill="none" stroke="url(#sd-l)" stroke-width="2.5" stroke-linecap="round"/>'
            f'<circle cx="{P[-1][0]:.1f}" cy="{P[-1][1]:.1f}" r="7" fill="#FF5A55" opacity=".3"/><circle cx="{P[-1][0]:.1f}" cy="{P[-1][1]:.1f}" r="3.5" fill="#FF5A55" stroke="#fff" stroke-width="1.5"/></svg>')


def mini_compare(now, then, now_lbl, then_lbl, color):
    """Two thin bars: this month vs a year ago."""
    hi = max(now, then) or 1
    row = lambda lbl, v, c, bold: (f'<div class="mc-r"><span>{esc(lbl)}</span><i style="width:{v/hi*100:.0f}%;background:{c}"></i>'
                                   f'<b style="font-weight:{700 if bold else 500}">{v:g}</b></div>')
    return '<div class="mc">' + row(now_lbl, now, color, True) + row(then_lbl, then, "#D9D6CE", False) + '</div>'


def mini_gauge(value):
    try:
        v = float(str(value).replace(",", ""))
    except ValueError:
        return ""
    if v > 6:
        return ""
    return (f'<div class="mg"><div class="mg-b"><span></span><span></span><span></span><i style="left:{min(v/8,1)*100:.1f}%"></i></div>'
            '<div class="mg-l"><span>Seller-leaning</span><span>Balanced</span></div></div>')


def spark_bars(values, w=132, h=40):
    """Mini version of the homes-sold bars: blue bars, busiest navy, latest red."""
    n = len(values)
    hi = max(values)
    slot = w / n
    bw = slot * 0.6
    peak = values.index(hi)
    out = f'<svg class="spk" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
    for i, v in enumerate(values):
        bh = max(3, v / hi * (h - 4))
        col = "#AD0908" if i == n - 1 else ("#011E60" if i == peak else "#9FB3E0")
        out += f'<rect x="{i*slot+(slot-bw)/2:.1f}" y="{h-bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="2" fill="{col}"/>'
    return out + '</svg>'


def money(v):
    return f"${v/1000:,.0f}K" if v < 1_000_000 else f"${v/1_000_000:.2f}M"


def market_charts(m):
    sr = m.get("series") or {}
    out = ""
    if sr.get("median_price"):
        out += ('<figure class="mag-chart" id="price-trend"><h3>Median sale price, last 12 months</h3><p>Greater Baton Rouge, by month</p>'
                + line_chart(sr["months"], sr["median_price"], money, "Median sale price by month") + '</figure>')
    if sr.get("homes_sold"):
        out += ('<figure class="mag-chart" id="sales-trend"><h3>Homes sold, last 12 months</h3><p>Greater Baton Rouge, by month</p>'
                + line_chart(sr["months"], sr["homes_sold"], lambda v: f"{v:,.0f}", "Homes sold by month") + '</figure>')
    return out


def cta_band(text):
    return ('<section class="mag-cta"><div class="wrap"><div class="mag-body">'
            f'<h2>{esc(text)}</h2><p>Call {COMPANY} at <a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a>. '
            f'We\'ll put the right local agent on it.</p><a class="btn" href="{BASE}/agents/">Find an agent</a></div></div></section>')


def spark(values, w=132, h=34):
    """Tiny trend line for the Quick read card."""
    lo, hi = min(values), max(values)
    rng = (hi - lo) or 1
    n = len(values)
    pts = " ".join(f"{i*(w-6)/(n-1)+3:.1f},{h-4-(v-lo)*(h-10)/rng:.1f}" for i, v in enumerate(values))
    lx, ly = pts.split()[-1].split(",")
    return (f'<svg class="spk" viewBox="0 0 {w} {h}" width="{w}" height="{h}" aria-hidden="true">'
            f'<polyline points="{pts}" fill="none" stroke="#011E60" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" opacity=".85"/>'
            f'<circle cx="{lx}" cy="{ly}" r="3.2" fill="#AD0908"/></svg>')


def nice_date(d):
    try:
        y, mo, dd = (int(x) for x in d.split("-"))
        return f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][mo-1]} {dd}, {y}"
    except Exception:
        return d


def chip(change, compare_short):
    """'Up 7.0% from a year ago' -> arrow chip; anything else shown as written."""
    mt = re.match(r"(Up|Down)\s+([\d.]+%)", change or "")
    if mt:
        arrow = "&#9650;" if mt.group(1) == "Up" else "&#9660;"
        return f'<span class="chip">{arrow} {mt.group(2)} <span>vs. {esc(compare_short)}</span></span>'
    return f'<span class="chip plain">{esc(change)}</span>' if change else ""


def supply_note(value):
    """Label months of supply only when seller-leaning or balanced (Scott's rule); above 6, number only."""
    try:
        v = float(value)
    except ValueError:
        return ""
    return "Seller's market (under 4)" if v < 4 else ("Balanced market (4 to 6)" if v <= 6 else "")


def supply_gauge(value):
    """Months-of-supply bar: under 4 and 4 to 6 are labeled; above 6 shows only the marker (Scott's rule)."""
    try:
        v = float(value)
    except ValueError:
        return ""
    if v > 6:
        return ""
    pos = max(0.0, min(v, 8.0)) / 8.0 * 100
    return (f'<div class="gauge" aria-hidden="true"><div class="g-bar"><span class="g-s"></span><span class="g-b"></span><span class="g-o"></span>'
            f'<i style="left:{pos:.1f}%"></i></div><div class="g-lab"><span>Seller-leaning</span><span>Balanced</span><span></span></div></div>')


MK_CSS = ('<style>'
  'main.mk{background:#fff}'
  '.mk .wrap{max-width:1160px}'
  '.mk-top{background:linear-gradient(180deg,#F6F3EC 0%,#FBFAF7 62%,#fff 100%);border-bottom:1px solid var(--line);padding:56px 0 52px}'
  '.mk-grid{display:grid;gap:40px;align-items:start}@media(min-width:960px){.mk-grid{grid-template-columns:1.15fr .85fr;gap:56px}}'
  '.mk-kick{display:flex;align-items:center;gap:10px;font-size:12px;font-weight:600;letter-spacing:.18em;text-transform:uppercase;color:var(--navy)}'
  '.mk-kick i{width:8px;height:8px;border-radius:50%;background:var(--red);display:inline-block}'
  '.mk-kick b{font-weight:600;color:var(--muted)}'
  '.mk h1{color:var(--navy);font-size:clamp(38px,5.2vw,64px);line-height:1.04;margin-top:18px;letter-spacing:-.01em}'
  '.mk h1 span{display:block;color:var(--ink);opacity:.55}'
  '.mk-dek{font-family:var(--serif);font-size:clamp(18px,2vw,21px);line-height:1.55;color:var(--body);max-width:40ch;margin:20px 0 0}'
  '.mk-meta{font-size:13px;color:var(--muted);margin-top:22px;font-variant-numeric:tabular-nums}'
  '.mk-jump{display:flex;flex-wrap:wrap;gap:8px;margin-top:26px}'
  '.mk-jump a{font-size:13px;font-weight:500;text-decoration:none;color:var(--navy);border:1px solid #D9DCE6;background:#fff;border-radius:999px;padding:7px 14px}'
  '.mk-jump a:hover{border-color:var(--navy)}'
  '.qr{background:#fff;border:1px solid #E4E2DC;border-radius:16px;box-shadow:0 18px 40px -24px rgba(1,30,96,.35);padding:22px 24px}'
  '.qr h2{font-family:var(--sans);font-size:12px;font-weight:600;letter-spacing:.18em;text-transform:uppercase;color:var(--navy);display:flex;justify-content:space-between;margin:0 0 6px}'
  '.qr h2 span{color:var(--muted);letter-spacing:.08em}'
  '.qr-row{display:grid;grid-template-columns:1fr auto;gap:2px 14px;align-items:center;padding:14px 0;border-top:1px solid #EEECE7}'
  '.qr-row:first-of-type{border-top:0}'
  '.qr-l{font-size:13px;color:var(--muted)}.qr-v{font-family:var(--serif);font-size:28px;color:var(--navy);line-height:1.1;font-variant-numeric:tabular-nums}'
  '.qr-row .spk{grid-row:span 2;align-self:center}.qr-n{font-size:13px;color:var(--body)}'
  '.chip{white-space:nowrap;display:inline-block;font-size:12px;font-weight:500;color:var(--navy);background:#EEF1F8;border-radius:999px;padding:3px 9px;font-variant-numeric:tabular-nums}'
  '.chip span{color:var(--muted);font-weight:400}.chip.plain{color:var(--body);background:#F3F2EE}'
  '.qr-src{font-size:12px;color:var(--muted);margin:12px 0 0;border-top:1px solid #EEECE7;padding-top:12px}'
  '.mk-body{padding-top:56px;padding-bottom:24px}'
  '.mk-sec{margin:0 0 56px}.mk-label{font-size:12px;font-weight:600;letter-spacing:.18em;text-transform:uppercase;color:var(--red)}'
  '.mk-sec>h2{font-size:clamp(26px,3vw,34px);color:var(--ink);margin:10px 0 22px}'
  '.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px}'
  '.kpi{border:1px solid #E7E5DF;border-radius:14px;padding:18px 18px 16px;background:#fff}'
  '.kpi .k{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}'
  '.kpi .v{font-family:var(--serif);font-size:34px;color:var(--navy);margin:8px 0 10px;font-variant-numeric:tabular-nums}'
  '.mk-lead{font-family:var(--serif);font-size:clamp(19px,2.1vw,23px);line-height:1.6;color:var(--ink);max-width:62ch;margin:30px 0 0}'
  '.charts{display:grid;gap:16px}@media(min-width:900px){.charts{grid-template-columns:1fr 1fr}}'
  '.chart{border:1px solid #E7E5DF;border-radius:14px;padding:20px 20px 10px;margin:0;background:#fff}'
  '.chart h3{font-family:var(--sans);font-size:15px;font-weight:600;color:var(--ink)}.chart p{font-size:13px;color:var(--muted);margin:2px 0 8px}'
  '.chart svg{width:100%;height:auto}'
  '.mk table{width:100%;border-collapse:collapse;font-size:15px}.mk th{text-align:left;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);font-weight:500;padding:10px 0;border-bottom:1px solid var(--line)}'
  '.mk td{padding:12px 0;border-bottom:1px solid #EEECE7;font-variant-numeric:tabular-nums}'
  '.mk-src{font-size:13px;color:var(--muted);max-width:80ch;line-height:1.6}'
  '.mk-more{display:flex;gap:26px;flex-wrap:wrap;margin-top:14px;font-size:14px}'
  '.mk-top{position:relative;overflow:hidden}''.mk-top:before{content:"";position:absolute;inset:0;background-image:radial-gradient(rgba(1,30,96,.11) 1px,transparent 1.2px);background-size:22px 22px;-webkit-mask-image:linear-gradient(90deg,transparent 0%,#000 55%,#000 100%);mask-image:linear-gradient(90deg,transparent 0%,#000 55%,#000 100%);pointer-events:none}''.mk-top .wrap{position:relative}''.mk-top:after{content:"";position:absolute;left:0;right:0;top:0;height:4px;background:linear-gradient(90deg,var(--navy),#3F5FA8 60%,var(--red))}''.kpi.lead{background:linear-gradient(145deg,#011E60 0%,#1E3F8C 100%);border-color:transparent;box-shadow:0 18px 36px -22px rgba(1,30,96,.6)}''.kpi.lead .k{color:#C9D3EA}.kpi.lead .v{color:#fff}.kpi.lead .chip{background:rgba(255,255,255,.14);color:#fff}.kpi.lead .chip span{color:#C9D3EA}''@media(min-width:900px){.kpis{grid-template-columns:1.4fr 1fr 1fr 1fr 1fr}}''.kpi{transition:transform .2s}.kpi:hover{transform:translateY(-2px)}''.gauge{grid-column:1/-1;margin-top:8px}.g-bar{position:relative;display:grid;grid-template-columns:4fr 2fr 2fr;height:8px;border-radius:99px;overflow:visible}''.g-s{background:#F3D9D8;border-radius:99px 0 0 99px}.g-b{background:#CDD7EE}.g-o{background:#ECEAE4;border-radius:0 99px 99px 0}''.g-bar i{position:absolute;top:50%;width:16px;height:16px;margin:-8px 0 0 -8px;border-radius:50%;background:#fff;border:3px solid var(--navy);box-shadow:0 2px 6px rgba(1,30,96,.3)}''.g-lab{display:grid;grid-template-columns:4fr 2fr 2fr;font-size:11px;color:var(--muted);margin-top:6px}''.mk-lead{position:relative;padding-left:22px;border-left:3px solid var(--red)}''.chart{background:linear-gradient(180deg,#fff 0%,#FBFAF7 100%)}''.mk-top{background:radial-gradient(900px 420px at 92% 8%,rgba(63,95,168,.16),transparent 60%),radial-gradient(700px 360px at 8% 100%,rgba(173,9,8,.08),transparent 60%),linear-gradient(180deg,#F6F3EC 0%,#FBFAF7 70%,#fff 100%)}''.kpi{border-top:4px solid var(--c,#011E60)}.kpi:nth-child(2){--c:#AD0908}.kpi:nth-child(3){--c:#C99A2E}.kpi:nth-child(4){--c:#3F5FA8}.kpi:nth-child(5){--c:#2F7D74}''.kpi .v{color:var(--c,#011E60)}.kpi.lead{border-top:0}''#trends{background:linear-gradient(180deg,#F3F5FA,#FBFAF7);margin-left:-28px;margin-right:-28px;padding:32px 28px;border-radius:20px}''.qr{border-top:4px solid transparent;background:linear-gradient(#fff,#fff) padding-box,linear-gradient(90deg,#011E60,#3F5FA8,#AD0908) border-box}''.mk .qr-v,.mk .kpi .v{font-family:var(--sans);font-weight:600;letter-spacing:-.025em}''.mk .qr-v{font-size:28px}.mk .kpi .v{font-size:36px}''.mk .kpi{border-radius:20px;border:1px solid #ECEAE5;border-top:1px solid #ECEAE5;box-shadow:0 1px 2px rgba(16,24,40,.04),0 8px 24px -16px rgba(16,24,40,.18)}''.mk .kpi .k{display:flex;align-items:center;gap:8px;text-transform:none;letter-spacing:0;font-size:13px;font-weight:500}''.mk .kpi .k:before{content:"";width:8px;height:8px;border-radius:50%;background:var(--c,#011E60)}''.mk .kpi.lead{border:0;border-radius:20px}.mk .kpi.lead .k:before{background:#fff}''.mk .qr{border-radius:24px;padding:24px 26px;box-shadow:0 30px 60px -30px rgba(1,30,96,.45)}''.mk .chart{border-radius:20px;border:1px solid #ECEAE5;background:#fff;box-shadow:0 8px 24px -18px rgba(16,24,40,.2)}''#trends{border-radius:28px}''.mk .chip{border-radius:8px;padding:4px 8px}''.mk h1{font-weight:500;letter-spacing:-.02em}''.mk-sec>h2{letter-spacing:-.01em}''.mk-jump a{background:rgba(255,255,255,.7);backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}''.mk .chart.pf{background:radial-gradient(500px 260px at 85% 0%,rgba(127,162,255,.28),transparent 60%),linear-gradient(160deg,#011E60 0%,#0B2A78 60%,#1B3C92 100%);border:0;color:#fff;box-shadow:0 30px 60px -30px rgba(1,30,96,.6)}''.mk .chart.pf h3{color:#fff}.mk .chart.pf p{color:#AFC0E6}''.pf-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:6px}''.pf-now{text-align:right;line-height:1}.pf-now b{display:block;font-family:var(--sans);font-size:30px;font-weight:600;letter-spacing:-.02em;color:#fff}.pf-now span{font-size:12px;color:#FF8A86;font-weight:600;letter-spacing:.06em;text-transform:uppercase}''.mk .chart.pf .pf-foot{font-size:12px;color:#AFC0E6;margin:6px 0 4px}''.sb-key{display:flex;align-items:center;gap:8px;font-size:12px;color:#6B6B68;white-space:nowrap}.sb-key i{width:18px;border-top:2px dashed #C99A2E}''.mk .kpi.lead{background:radial-gradient(320px 180px at 90% 0%,rgba(127,162,255,.35),transparent 60%),linear-gradient(160deg,#011E60 0%,#0B2A78 60%,#1B3C92 100%);box-shadow:0 24px 48px -26px rgba(1,30,96,.65)}''.mk .kpi.lead .k:before{background:#FF5A55;box-shadow:0 0 0 4px rgba(255,90,85,.25)}''.mk .qr h2{display:flex;justify-content:space-between}.mk .qr h2 span{color:#AD0908}''.mk-jump a:hover{background:var(--navy);color:#fff}''.mk-lead{background:linear-gradient(90deg,#F3F5FA,transparent);padding:18px 22px;border-radius:0 16px 16px 0}''.mk .kpi{position:relative;overflow:hidden;padding-top:22px;background:linear-gradient(160deg,color-mix(in srgb,var(--c) 11%,#fff) 0%,#fff 70%);border:1px solid color-mix(in srgb,var(--c) 18%,#fff)}''.mk .kpi:after{content:"";position:absolute;right:-40px;bottom:-40px;width:130px;height:130px;border-radius:50%;background:radial-gradient(circle,color-mix(in srgb,var(--c) 16%,transparent),transparent 70%);pointer-events:none}''.mk .kpi:before{content:"";position:absolute;left:0;right:0;top:0;height:4px;background:linear-gradient(90deg,var(--c),color-mix(in srgb,var(--c) 40%,#fff))}''.kpi-i{position:absolute;top:16px;right:16px;width:34px;height:34px;border-radius:11px;display:grid;place-items:center;color:var(--c,#011E60);background:color-mix(in srgb,var(--c,#011E60) 13%,#fff)}''.mk .kpi .k{padding-right:40px}''.kpi-m{margin-top:12px;opacity:.95}.kpi-m svg{display:block}''.mk .kpi.lead{--c:#FF5A55}.mk .kpi.lead:before{background:linear-gradient(90deg,#FF5A55,#7FA2FF)}.mk .kpi.lead:after{background:radial-gradient(circle,rgba(127,162,255,.35),transparent 70%)}''.mk .kpi.lead .kpi-i{background:rgba(255,255,255,.14);color:#fff}''.mk .kpi.lead{background:radial-gradient(320px 180px at 90% 0%,rgba(127,162,255,.35),transparent 60%),linear-gradient(160deg,#011E60 0%,#0B2A78 60%,#1B3C92 100%);border:0}''.mk .kpi:hover{transform:translateY(-3px);box-shadow:0 18px 36px -22px color-mix(in srgb,var(--c) 60%,transparent)}''.mk .kpi .k{padding-right:38px;font-size:12.5px;white-space:nowrap}''.mc{display:grid;gap:6px}.mc-r{display:grid;grid-template-columns:62px 1fr 28px;white-space:nowrap;align-items:center;gap:8px;font-size:11px;color:#6B6B68}.mc-r i{display:block;height:7px;border-radius:99px}.mc-r b{color:#141414;text-align:right}''.mg-b{position:relative;display:grid;grid-template-columns:4fr 2fr 2fr;height:7px;border-radius:99px}.mg-b span:nth-child(1){background:#F3D9D8;border-radius:99px 0 0 99px}.mg-b span:nth-child(2){background:#BFE0DA}.mg-b span:nth-child(3){background:#ECEAE4;border-radius:0 99px 99px 0}''.mg-b i{position:absolute;top:50%;width:13px;height:13px;margin:-6.5px 0 0 -6.5px;border-radius:50%;background:#fff;border:3px solid #2F7D74}.mg-l{display:grid;grid-template-columns:4fr 4fr;font-size:10.5px;color:#6B6B68;margin-top:5px}''@media(max-width:899px){.mk .kpis{grid-template-columns:1fr 1fr;gap:12px}.mk .kpi.lead{grid-column:1/-1}}''@media(max-width:340px){.mk .kpis{grid-template-columns:1fr}}''.mk .kpi{min-width:0}.mk .kpi .k{white-space:normal;line-height:1.3}.mk .kpi .k:before{flex:none}''.mk .kpi .v{font-size:clamp(26px,7.5vw,36px);overflow-wrap:anywhere}.mk .kpi.lead .v{font-size:clamp(32px,10vw,40px)}''.kpi-m svg{max-width:100%;height:auto}''.mg-l{display:flex;justify-content:space-between;gap:8px}''@media(max-width:600px){.pf-head{flex-wrap:wrap}.sb-key{order:3;width:100%}}''@media(max-width:899px){.mk .kpi{padding:18px 16px 16px}.kpi-i{top:12px;right:12px;width:30px;height:30px;border-radius:10px}.kpi-i svg{width:16px;height:16px}.mk .kpi .k{padding-right:34px;font-size:12.5px}.mc-r{grid-template-columns:56px 1fr 24px;gap:6px}.mk .chip{font-size:12px}}''</style>')


def market_page(m):
    url = f"{BASE}/market/{m['month']}/"
    title = f"Baton Rouge Housing Market: {m['label']}"
    s = head(f"{title} | {COMPANY}",
             f"Greater Baton Rouge home sales for {m['label']}: median price, homes sold, days on market and supply, from {COMPANY}.", url,
             image=(f"/img/market/{m['month']}-share.png" if os.path.exists(os.path.join(STATIC, "img", "market", f"{m['month']}-share.png")) else "/img/office-sketch.jpg"))
    s += header("market")
    st = {t["name"]: t for t in m["stats"]}
    sr = m.get("series") or {}
    cmp_short = m["compare_label"].replace("January", "Jan").replace("February", "Feb").replace("March", "Mar").replace("April", "Apr").replace("August", "Aug").replace("September", "Sep").replace("October", "Oct").replace("November", "Nov").replace("December", "Dec")
    # Quick read card: built only from the month's numbers
    rows = ""
    for name, key in (("Median sale price", "median_price"), ("Homes sold", "homes_sold")):
        if name in st:
            t = st[name]
            rows += (f'<div class="qr-row"><div class="qr-l">{esc(name)}</div>{(spark_line if key == "median_price" else spark_bars)(sr[key]) if sr.get(key) else "<span></span>"}'
                     f'<div class="qr-v">{esc(t["value"])}</div><div></div><div>{chip(t["change"], cmp_short)}</div></div>')
    if "Months of supply" in st:
        t = st["Months of supply"]; note = supply_note(t["value"])
        rows += (f'<div class="qr-row"><div class="qr-l">Months of supply</div><span></span><div class="qr-v">{esc(t["value"])}</div><div></div>'
                 f'<div class="qr-n">{esc(note) if note else esc(t["change"])}</div>{supply_gauge(t["value"])}</div>')
    if "Days on market" in st:
        t = st["Days on market"]
        rows += (f'<div class="qr-row"><div class="qr-l">Days on market</div><span></span><div class="qr-v">{esc(t["value"])}</div><div></div>'
                 f'<div class="qr-n">{esc(t["change"])}</div></div>')
    card = (f'<aside class="qr" aria-labelledby="qrh"><h2 id="qrh">Quick read <span>{esc(m["label"])}</span></h2>{rows}'
            f'<p class="qr-src">Greater Baton Rouge vs. {esc(m["compare_label"])}. Public GBRAR data.</p></aside>')
    jumps = [("numbers", "The numbers")] + ([("trends", "12-month trends")] if sr else []) + ([("by-parish", "By parish")] if m.get("parishes") else []) + [("source", "Source")]
    jump = '<nav class="mk-jump" aria-label="On this page">' + "".join(f'<a href="#{i}">{esc(n)}</a>' for i, n in jumps) + '</nav>'
    ICON = {
        "Median sale price": '<path d="M12 3v18M16.5 7.5c0-1.7-2-3-4.5-3s-4.5 1.3-4.5 3 2 2.6 4.5 3 4.5 1.3 4.5 3-2 3-4.5 3-4.5-1.3-4.5-3"/>',
        "Homes sold": '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6h-6v6H4a1 1 0 0 1-1-1z"/><path d="M9 13l2 2 4-4"/>',
        "Days on market": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
        "Homes for sale": '<path d="M5 21V4M5 5h13l-2.5 4L18 13H5"/>',
        "Months of supply": '<rect x="3.5" y="5" width="17" height="15" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    }
    def kpi_card(i, t):
        ic = ICON.get(t["name"], "")
        icon = f'<span class="kpi-i"><svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ic}</svg></span>' if ic else ""
        mini = ""
        if t["name"] == "Median sale price" and sr.get("median_price"):
            mini = '<div class="kpi-m">' + spark_line(sr["median_price"], 170, 38, dark=True) + '</div>'
        elif t["name"] == "Homes sold" and sr.get("homes_sold"):
            mini = '<div class="kpi-m">' + spark_bars(sr["homes_sold"], 120, 30) + '</div>'
        elif t["name"] == "Days on market":
            mt = re.match(r"\s*([\d,.]+)\s+a year ago", t["change"])
            if mt:
                mini = '<div class="kpi-m">' + mini_compare(float(t["value"].replace(",", "")), float(mt.group(1).replace(",", "")), "Now", "Year ago", "#C99A2E") + '</div>'
        elif t["name"] == "Months of supply":
            mg = mini_gauge(t["value"])
            if mg:
                mini = '<div class="kpi-m">' + mg + '</div>'
        top_chip = "" if (t["name"] == "Days on market" and mini) else chip(t["change"], cmp_short)
        return (f'<div class="kpi{" lead" if i == 0 else ""}">{icon}<div class="k">{esc(t["name"])}</div><div class="v">{esc(t["value"])}</div>'
                f'{top_chip}{mini}</div>')
    kpis = "".join(kpi_card(i, t) for i, t in enumerate(m["stats"]))
    charts = ""
    if sr.get("median_price"):
        mp = sr["median_price"]
        charts += ('<figure class="chart pf"><div class="pf-head"><div><h3>Median sale price</h3><p>Greater Baton Rouge, last 12 months</p></div>'
                   f'<div class="pf-now"><b>{esc(money(mp[-1]))}</b><span>{esc(_mon(sr["months"][-1]))}</span></div></div>'
                   + price_feature(sr["months"], mp)
                   + f'<p class="pf-foot">12-month range {esc(money(min(mp)))} to {esc(money(max(mp)))}</p></figure>')
    if sr.get("homes_sold"):
        svg, avg = sold_bars(sr["months"], sr["homes_sold"])
        charts += ('<figure class="chart sb"><div class="pf-head"><div><h3>Homes sold</h3><p>Greater Baton Rouge, last 12 months</p></div>'
                   f'<div class="sb-key"><i></i>12-month average {avg:,}</div></div>' + svg + '</figure>')
    prow = "".join(f'<tr><td>{esc(p["name"])}</td><td>{esc(p["median"])} ({esc(p["median_change"])})</td><td>{esc(p["sold"])}</td></tr>' for p in m.get("parishes", []))
    parish = (f'<section class="mk-sec" id="by-parish"><span class="mk-label">By parish</span><h2>Parish by parish</h2>'
              f'<table><thead><tr><th>Parish</th><th>Median sale price</th><th>Homes sold</th></tr></thead><tbody>{prow}</tbody></table></section>') if prow else ""
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "datePublished": m["published"],
          "url": url, "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID},
          "about": "Greater Baton Rouge housing market", "isBasedOn": m.get("source_url", "")}
    s += (MAG_CSS + MK_CSS + '<main class="mk">'
          f'<section class="mk-top"><div class="wrap"><div class="mk-grid"><div>'
          f'<div class="mk-kick"><i></i>Market report <b>· {esc(m["label"])}</b></div>'
          f'<h1>Greater Baton Rouge housing market <span>{esc(m["label"])}</span></h1>'
          f'<p class="mk-dek">How {esc(m["label"])} compared with {esc(m["compare_label"])} across {esc(m["area"])}.</p>'
          f'<p class="mk-meta">Published {esc(nice_date(m["published"]))} by {COMPANY}</p>{jump}</div>{card}</div></div></section>'
          '<div class="wrap mk-body">'
          f'<section class="mk-sec" id="numbers"><span class="mk-label">The numbers</span><h2>{esc(m["label"])} at a glance</h2>'
          f'<div class="kpis">{kpis}</div><p class="mk-lead">{esc(m["summary"])}</p></section>'
          + (f'<section class="mk-sec" id="trends"><span class="mk-label">12-month trends</span><h2>How the year moved</h2><div class="charts">{charts}</div></section>' if charts else "")
          + parish +
          f'<section class="mk-sec" id="source"><p class="mk-src">{esc(m["source"])}'
          + (f' <a href="{esc(m["source_url"])}" rel="noopener" target="_blank">See the GBRAR report</a>.' if m.get("source_url") else "")
          + f' Published by {COMPANY}, {esc(FULL_ADDRESS)}, {OFFICE}.</p>'
          f'<div class="mk-more"><a class="arrow" href="{BASE}/market/">All monthly market reports</a><a class="arrow" href="{BASE}/areas/">Area guides</a></div></section>'
          '</div>' + cta_band("What does this mean for your home?") + ld_script(ld) + '</main>\n')
    return s + footer() + tail()


def market_index():
    s = head(f"Baton Rouge Housing Market Reports | {COMPANY}", f"Monthly Greater Baton Rouge housing market reports from {COMPANY}.", f"{BASE}/market/")
    s += header("market")
    items = "".join(f'<a class="area-card" href="{BASE}/market/{m["month"]}/"><h3>{esc(m["label"])}</h3>'
                    f'<p>{esc(m["stats"][0]["name"])}: {esc(m["stats"][0]["value"])}</p></a>' for m in MARKET)
    s += (MAG_CSS + '<main><section class="mag-hero"><div class="wrap"><span class="eyebrow">Market reports</span>'
          '<h1>Greater Baton Rouge housing market</h1><p class="dek">Each month: median price, homes sold, days on market and supply, from public GBRAR data.</p></div></section>'
          f'<div class="wrap"><div class="mag-body"><div class="area-cards">{items}</div></div></div></main>\n')
    return s + footer() + tail()


def area_page(a):
    url = f"{BASE}/areas/{a['slug']}/"
    m = MARKET[0] if MARKET else None
    s = head(f"{a['name']}, Louisiana Real Estate Guide | {COMPANY}",
             f"Living in and buying or selling a home in {a['name']}, {a['parish']}: location, roads, local services and the latest market numbers, from {COMPANY}.", url)
    s += header("areas")
    if a.get("photo"):
        photo = (f'<figure class="mag-photo"><img src="{esc(a["photo"])}" alt="{esc(a.get("photo_alt", a["name"]))}">'
                 + (f'<figcaption>{esc(a["photo_credit"])}</figcaption>' if a.get("photo_credit") else "") + '</figure>')
    else:
        photo = ""  # no placeholder on the live site; the photo spot appears once our own photo is added
    facts = ""
    for f in a.get("facts", []):
        k, _, v = f.partition(": ")
        facts += f'<li><strong>{esc(k)}</strong>{esc(v)}</li>' if v else f'<li>{esc(f)}</li>'
    tips = "".join(f"<li>{esc(t)}</li>" for t in a.get("local_tips", []))
    tips_html = f'<ul class="tips">{tips}</ul>' if tips else ""
    snap = ""
    if m:
        par = next((p for p in m.get("parishes", []) if p["name"] == a.get("market_parish")), None)
        tiles = ""
        if par:
            tiles += (f'<div class="mk-tile lead"><div class="mk-n">{esc(par["name"])} median price</div><div class="mk-v">{esc(par["median"])}</div>'
                      f'<div class="mk-c">{esc(par["median_change"])} from a year ago</div></div>'
                      f'<div class="mk-tile"><div class="mk-n">{esc(par["name"])} homes sold</div><div class="mk-v">{esc(par["sold"].split(" ")[0])}</div>'
                      f'<div class="mk-c">{esc(m["label"])}</div></div>')
        g = m["stats"]
        tiles += (f'<div class="mk-tile{"" if par else " lead"}"><div class="mk-n">Greater Baton Rouge median</div><div class="mk-v">{esc(g[0]["value"])}</div><div class="mk-c">{esc(g[0]["change"])}</div></div>'
                  f'<div class="mk-tile"><div class="mk-n">Months of supply</div><div class="mk-v">{esc(g[4]["value"])}</div><div class="mk-c">Balanced is 4 to 6</div></div>')
        note = "" if par else f'<p class="mk-src">GBRAR does not publish public monthly numbers for {esc(a["parish"])}, so this shows the Greater Baton Rouge market.</p>'
        sr = m.get("series") or {}
        chart = ""
        if sr.get("median_price"):
            chart = ('<figure class="mag-chart"><h3>Greater Baton Rouge median sale price</h3><p>Last 12 months</p>'
                     + line_chart(sr["months"], sr["median_price"], money, "Median sale price by month") + '</figure>')
        snap = (f'<section class="mag-sec"><span class="mag-kicker">Market snapshot · {esc(m["label"])}</span><h2>What homes are selling for</h2>'
                f'<div class="mk-tiles">{tiles}</div>{note}{chart}'
                f'<p class="mk-src">{esc(m["source"])} <a class="arrow" href="{BASE}/market/{m["month"]}/">Full {esc(m["label"])} report</a></p></section>')
    links = "".join(f'<li><a class="arrow" href="{esc(l["url"])}" rel="noopener" target="_blank">{esc(l["label"])}</a></li>' for l in a.get("links", []))
    qs = a.get("questions", [])
    qa = "".join(f'<div class="qa"><h3>{esc(q["q"])}</h3><p>{esc(q["a"])}</p>'
                 + (f'<a class="arrow" href="{esc(q["link"]["url"])}" rel="noopener" target="_blank">{esc(q["link"]["label"])}</a>' if q.get("link") else "")
                 + '</div>' for q in qs)
    qa_html = (f'<section class="mag-sec"><span class="mag-kicker">Local questions</span><h2>What people ask about {esc(a["name"])}</h2>{qa}</section>'
               + ld_script({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
                   {"@type": "Question", "name": q["q"], "acceptedAnswer": {"@type": "Answer", "text": q["a"]}} for q in qs]})) if qs else ""
    callout = f'<div class="callout">{esc(a["status"])}</div>' if a.get("status") else ""
    fav, fav_html = a.get("favorites") or {}, ""
    if fav.get("places"):
        groups = {}
        for p in fav["places"]:
            name = esc(p["name"])
            if p.get("url"):
                name = f'<a href="{esc(p["url"])}" rel="noopener" target="_blank">{name}</a>'
            groups.setdefault(p["kind"], []).append(
                f'<li><strong>{name}</strong>'
                + (f'<span>{esc(p["about"])}</span>' if p.get("about") else "")
                + (f'<span>&ldquo;{esc(p["quote"])}&rdquo;</span>' if p.get("quote") else "")
                + f'<small>{esc(p["address"])}</small></li>')
        fav_html = ('<section class="mag-sec"><span class="mag-kicker">Local favorites</span>'
                    f'<h2>{"Coffee and food picks" if not fav.get("by") else esc(fav["by"].split()[0]) + "’s coffee and food picks"}</h2>'
                    + "".join(f'<h3 class="fav-h">{esc(k)}</h3><ul class="favs">{"".join(v)}</ul>' for k, v in groups.items())
                    + f'<p class="mk-src">Checked {esc(fav["checked"])}. Hours can change, so call ahead.</p></section>')
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": f"{a['name']}, Louisiana real estate guide",
          "url": url, "dateModified": (m["published"] if m else None), "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID},
          "about": {"@type": "Place", "name": f"{a['name']}, Louisiana", "containedInPlace": {"@type": "AdministrativeArea", "name": a["parish"]}}}
    s += (MAG_CSS + '<main>'
          f'<section class="mag-hero"><div class="wrap"><span class="eyebrow">Area guide · {esc(a["parish"])}</span>'
          f'<h1>{esc(a["name"])}</h1><p class="dek">{esc(a["summary"])}</p>'
          + (f'<p class="upd">Updated {esc(m["published"])} by {COMPANY}</p>' if m else "") + '</div></section>'
          f'<div class="wrap"><div class="mag-body">{photo}'
          f'<section class="mag-sec"><span class="mag-kicker">At a glance</span><h2>Getting to know {esc(a["name"])}</h2><ul class="facts">{facts}</ul>{callout}</section>'
          + fav_html + qa_html + snap +
          (f'<section class="mag-sec"><span class="mag-kicker">Local know-how</span><h2>What our agents know about {esc(a["name"])}</h2>{tips_html}</section>' if tips_html else "") +
          f'<section class="mag-sec"><span class="mag-kicker">Official sources</span><h2>Check it yourself</h2><ul class="mag-links">{links}</ul></section>'
          f'<p class="mk-src">Published by {COMPANY}, {esc(FULL_ADDRESS)}, {OFFICE}. Facts are from the official sources above and public GBRAR reports; confirm details for any specific property.</p>'
          '</div></div>' + cta_band(f"Buying or selling in {a['name']}?") + ld_script(ld) + '</main>\n')
    return s + footer() + tail()


def first_sentence(text):
    """First sentence of a summary; the period in "St. George" is not a sentence end."""
    return re.split(r"(?<!\bSt)\. ", text, maxsplit=1)[0].rstrip(".") + "."


def areas_index():
    s = head(f"Area Guides: Greater Baton Rouge | {COMPANY}", f"Guides to the areas {COMPANY} serves around Baton Rouge.", f"{BASE}/areas/")
    s += header("areas")
    cards = "".join(f'<a class="area-card" href="{BASE}/areas/{a["slug"]}/"><span class="mag-kicker">{esc(a["parish"])}</span>'
                    f'<h3>{esc(a["name"])}</h3><p>{esc(first_sentence(a["summary"]))}</p></a>' for a in AREAS)
    s += (MAG_CSS + '<main><section class="mag-hero"><div class="wrap"><span class="eyebrow">Area guides</span>'
          '<h1>All across Greater Baton Rouge</h1><p class="dek">We sell in Baton Rouge, Prairieville, Gonzales, Denham Springs, Zachary, Central and more.</p></div></section>'
          f'<div class="wrap"><div class="mag-body">{areas_html()}<h2 style="margin-top:44px">Local guides</h2><div class="area-cards">{cards}</div></div></div></main>\n')
    return s + footer() + tail()

def llms_txt(base):
    """Plain-text guide for AI assistants (llms.txt): who we are and which page answers what."""
    co = SITE["company"]
    L = []
    L.append(f"# {co}\n")
    L.append(f"> {co} is a real estate brokerage in Baton Rouge, Louisiana, founded in 2026. "
             f"Its local REALTORS help people buy and sell homes across Greater Baton Rouge.\n")
    L.append("## Contact")
    L.append(f"- Office: {SITE['address']} {SITE.get('postal_code', '')}".rstrip())
    L.append(f"- Phone: {SITE['office_phone']}")
    L.append(f"- Email: {SITE['office_email']}")
    if SITE.get("opening_hours"):
        days = {"Mo": "Monday", "Tu": "Tuesday", "We": "Wednesday", "Th": "Thursday", "Fr": "Friday", "Sa": "Saturday", "Su": "Sunday"}
        def hours(h):
            m = re.match(r"(\w\w)(?:-(\w\w))? (\d\d):(\d\d)-(\d\d):(\d\d)", h)
            if not m:
                return h
            d = days.get(m[1], m[1]) + (" to " + days.get(m[2], m[2]) if m[2] else "")
            t = lambda hh, mm: f"{int(hh) % 12 or 12}{':' + mm if mm != '00' else ''} {'AM' if int(hh) < 12 else 'PM'}"
            return f"{d}, {t(m[3], m[4])} to {t(m[5], m[6])}"
        L.append("- Hours: " + "; ".join(hours(h) for h in SITE["opening_hours"]))
    L.append(f"- Louisiana Real Estate Commission brokerage license: {SITE['brokerage_license']}")
    L.append(f"- Legal name: {SITE['legal_name']}\n")
    L.append("## Service area")
    for a in SITE.get("service_areas", []):
        L.append(f"- {a['parish']}: " + ", ".join(a.get("towns", [])))
    L.append("")
    L.append("## Find an agent")
    L.append(f"- [All agents]({base}/agents/): every agent at {co}, A to Z, with phone numbers")
    for t in TEAMS:
        url = f"{base}/gaspard-team/" if t["slug"] == LANDING_TEAM else f"{base}/teams/{t['slug']}/"
        names = ", ".join(m["name"] for m in t["members"])
        L.append(f"- [{t['name']}]({url}): a team at {co}" + (f" ({names})" if names else ""))
    for a in AGENTS:
        team = TEAM_NAME.get(a.get("team", ""), "")
        L.append(f"- [{a['name']}]({base}/agents/{a['slug']}/): REALTOR®" + (f", {team}" if team else "")
                 + (f", mobile {a['mobile']}" if a.get("mobile") else ""))
    L.append("")
    L.append("## Buying and selling questions")
    L.append(f"- [Frequently asked questions]({base}/#faq): buying, selling, Louisiana rules, working with us")
    L.append(f"- [About {co}]({base}/about/)")
    if MARKET:
        L.append(f"- [Monthly housing market reports]({base}/market/): Greater Baton Rouge median price, homes sold, days on market and supply, from public GBRAR data")
    if AREAS:
        L.append("")
        L.append("## Area guides")
        for x in AREAS:
            L.append(f"- [{x['name']}]({base}/areas/{x['slug']}/): {x['parish']}")
    if SITE.get("idx_embed", "").strip():
        L.append(f"- [Search homes for sale]({base}/search/)")
    L.append("")
    return "\n".join(L) + "\n"

# ---------------------------------------------------------------- café sign pages (/sell, /buy, /ask, /unsubscribe, /drawing)
# The A-frame sign next to Cafe Verdino has two QR codes: the selling side opens /sell, the buying side opens /buy.
# Each page has one short form. Sign-ups go to the company's CRM through the "farm" function (not Netlify Forms),
# and the report email is sent from there. These pages are left out of the sitemap and are not indexed.
FARM_URL = "https://dghhshflvogqxwjkrkev.supabase.co/functions/v1/farm"
PRICE_RANGES = [("0-200", "Under $200,000"), ("200-250", "$200,000 to $250,000"), ("250-300", "$250,000 to $300,000"),
                ("300-350", "$300,000 to $350,000"), ("350-450", "$350,000 to $450,000"), ("450-600", "$450,000 to $600,000"),
                ("600-up", "$600,000 and up")]
SELL_CONSENT = ("Yes, email me my neighborhood report (usually within one business day) and once a month from Gaspard & Co Real Estate. "
                "Unsubscribe anytime.")
BUY_CONSENT = ("Yes, email me the buyer guide now and a market update with a buying tip once a month from Gaspard & Co Real Estate. "
               "Unsubscribe anytime.")

SIGN_CSS = ('<style>.sg [hidden]{display:none!important}.nm{display:grid;grid-template-columns:1fr 1fr;gap:10px}'
            'body.sg{background:#fff;padding-top:78px}'
            '.sg-bar{position:fixed;top:0;left:0;right:0;z-index:20;height:78px;background:#fff;border-bottom:1.5px solid var(--navy);box-shadow:0 4px 14px rgba(1,30,96,.08)}'
            '.sg-bar .in{max-width:560px;margin:0 auto;height:100%;display:flex;align-items:center;justify-content:space-between;padding:0 16px}'
            '.sg-bar img{height:62px;width:auto}'
            '.sg-bar a.sg-call{border:2px solid var(--navy);color:var(--navy);font-weight:800;font-size:15px;border-radius:999px;padding:8px 13px;text-decoration:none;white-space:nowrap}'
            '.sg main{max-width:560px;margin:0 auto;padding:22px 22px 30px}'
            '.sg .eb{font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--navy)}'
            '.sg h1{font-weight:700;color:var(--navy);font-size:clamp(27px,7.4vw,40px);line-height:1.08;margin:6px 0 4px}.sg h1 em{font-style:normal;color:var(--red)}'
            '.sg h2{font-weight:700;color:var(--navy);font-size:22px;line-height:1.15;margin:28px 0 6px;padding-top:20px;border-top:1px solid var(--line)}'
            '.sg p{font-size:15px;line-height:1.5;margin:0 0 8px;color:var(--body)}.sg .m{color:var(--muted)}'
            '.fact{margin-top:16px;border:1.5px solid var(--line);border-radius:12px;padding:16px}'
            '.fact .q{font-size:16px;line-height:1.4;color:var(--ink);font-weight:500;margin:0}.fact .q b{color:var(--navy);font-weight:700}'
            '.spark{display:flex;align-items:flex-end;gap:4px;height:70px;margin-top:14px}.spark i{flex:1;background:#D6DBE8;border-radius:3px 3px 0 0}.spark i.on{background:var(--navy)}'
            '.spk{display:flex;justify-content:space-between;font-size:11px;color:var(--muted);margin-top:4px}'
            '.gauge{position:relative;height:12px;border-radius:6px;margin:22px 0 6px;background:linear-gradient(90deg,#F3D0CF 0 50%,#D6DBE8 50% 75%,#CFE3D3 75%)}'
            '.gauge b{position:absolute;top:-7px;width:4px;height:26px;background:var(--navy);border-radius:2px}'
            '.gk{display:flex;font-size:11px;color:var(--muted)}.gk span{flex:4}.gk span+span{flex:2;text-align:center}.gk span:last-child{flex:2;text-align:right}'
            '.sg p.src{font-size:11px;color:var(--muted);margin-top:10px;line-height:1.4}'
            '.pk{margin-top:12px;border:1px solid var(--line);border-radius:12px;overflow:hidden;box-shadow:0 4px 14px rgba(1,30,96,.10)}.pk img{width:100%;height:auto}'
            '.pkc{font-size:12px;color:var(--muted);text-align:center;margin-top:6px}'
            '.ends{text-align:center;font-size:13px;color:var(--muted);margin-top:12px}.pill{display:inline-block;background:var(--red);color:#fff;font-weight:700;font-size:13px;border-radius:999px;padding:9px 15px;margin-top:6px}'
            '.sf{margin-top:18px;display:flex;flex-direction:column;gap:10px}'
            '.sf label.t{font-size:13px;font-weight:600;color:var(--ink);display:flex;flex-direction:column;gap:6px}'
            '.sf input[type=email],.sf input[type=text],.sf input[type=tel],.sf select,.sf textarea{font:inherit;font-weight:400;font-size:16px;color:var(--ink);background:#fff;border:1.5px solid #CFD5E2;border-radius:9px;padding:12px;width:100%}'
            '.sf select{border-color:var(--navy)}'
            '.sf .ck{display:flex;gap:10px;font-size:13px;line-height:1.4;color:var(--ink);align-items:flex-start}.sf .ck input{width:20px;height:20px;flex:none;margin:1px 0 0;accent-color:var(--navy)}'
            '.win{text-align:center;margin-top:6px}.win .a{font-size:15px;font-weight:600;color:var(--ink)}.win .b{font-size:19px;font-weight:800;color:var(--red)}'
            '.sf button{font:inherit;font-weight:700;font-size:16px;background:var(--red);color:#fff;border:0;border-radius:9px;min-height:52px;cursor:pointer}'
            '.sf button[disabled]{opacity:.6}'
            '.sf .err{font-size:13px;color:var(--red)}.sf .hp{position:absolute;left:-9999px}'
            '.sg p.sm{font-size:11px;color:var(--muted);line-height:1.4;margin-top:4px}.sm a{color:var(--muted)}'
            '.done{border:1.5px solid var(--navy);border-radius:12px;padding:18px;margin-top:18px}.done h3{font-family:var(--serif);font-weight:700;color:var(--navy);font-size:22px;margin:0 0 6px}'
            '.sg-ft{border-top:1.5px solid var(--navy);margin-top:30px;padding-top:18px;text-align:center}.sg-ft img{height:46px;width:auto;margin:0 auto 8px}'
            '.sg-ft .n{font-weight:700;color:var(--navy);font-size:14px}.sg-ft .p{font-weight:800;color:var(--navy);font-size:16px}.sg-ft .d{font-size:12px;color:var(--ink)}'
            '.sg-ft .e{font-size:10.5px;color:var(--muted);margin-top:6px;line-height:1.5}'
            '.rules h3{font-family:var(--sans);font-size:15px;font-weight:700;color:var(--ink);margin:18px 0 4px}.rules p,.rules li{font-size:14px}'
            '</style>')


def sign_head(title, desc):
    s = head(title, desc)
    return s.replace("</head>", '<meta name="robots" content="noindex">\n' + SIGN_CSS + "</head>", 1).replace("<body>", '<body class="sg">', 1)


def sign_bar():
    return (f'<header class="sg-bar"><div class="in"><img src="{img("/img/logo.svg")}" alt="{COMPANY}" width="100" height="62">'
            f'<a class="sg-call" href="tel:{digits(SITE["office_phone"])}">&#9742; {OFFICE}</a></div></header>\n')


def sign_footer():
    return (f'<footer class="sg-ft"><img src="{img("/img/logo.svg")}" alt="{COMPANY}" width="75" height="46" loading="lazy">'
            f'<div class="n">{COMPANY}</div><div class="p"><a href="tel:{digits(SITE["office_phone"])}" style="color:inherit;text-decoration:none">{OFFICE}</a></div>'
            '<div class="d">We\'re right next door to Cafe Verdino if you\'d like to talk.</div>'
            f'<div class="e">{esc(FULL_ADDRESS)} · Licensed in Louisiana as {esc(SITE["legal_name"])}<br>REALTOR® · Equal Housing Opportunity</div></footer>\n')


def stat(m, name):
    return next((x for x in m.get("stats", []) if x["name"] == name), None)


def short_source(m):
    return f'Source: Greater Baton Rouge Association of REALTORS® public monthly market report, {esc(m["label"])}.'


def seller_fact():
    """One plain fact from the board's public report, newest month, with the last 12 months as small bars."""
    if not MARKET:
        return ""
    m = MARKET[0]
    st = stat(m, "Median sale price")
    vals = m.get("series", {}).get("median_price", [])
    months = m.get("series", {}).get("months", [])
    bars = ""
    if vals:
        lo, hi = min(vals), max(vals)
        bars = '<div class="spark" aria-hidden="true">' + "".join(
            f'<i class="{"on" if i == len(vals) - 1 else ""}" style="height:{35 + 65 * (v - lo) / ((hi - lo) or 1):.0f}%"></i>' for i, v in enumerate(vals)) + '</div>'
        bars += f'<div class="spk"><span>{esc(months[0])}</span><span>{esc(m["label"].split()[0])}</span></div>'
    change = esc(st["change"]).replace("Up ", "up ").replace("Down ", "down ") if st else ""
    return (f'<div class="fact"><p class="q">The typical home in Greater Baton Rouge sold for <b>{esc(st["value"])}</b> in {esc(m["label"])}, {change}.</p>'
            f'{bars}<p class="src">Median sale price, last 12 months. {short_source(m)}</p></div>')


def buyer_fact():
    if not MARKET:
        return ""
    m = MARKET[0]
    fs, ms = stat(m, "Homes for sale"), stat(m, "Months of supply")
    try:
        mo = float(ms["value"])
    except (TypeError, ValueError):
        return ""
    kind = "a seller's market" if mo < 4 else ("a balanced market" if mo <= 6 else "a buyer's market")
    pos = max(0, min(100, mo / 8 * 100))
    return (f'<div class="fact"><p class="q"><b>{esc(fs["value"])} homes for sale</b> in Greater Baton Rouge in {esc(m["label"])}. '
            f'That\'s {esc(ms["value"])} months of supply: {kind}.</p>'
            f'<div class="gauge" aria-hidden="true"><b style="left:calc({pos:.0f}% - 2px)"></b></div>'
            '<div class="gk"><span>Favors sellers (under 4)</span><span>Balanced</span><span>Favors buyers</span></div>'
            f'<p class="src">{short_source(m)}</p></div>')



QUIZ_CSS = ('<style>.qz{margin-top:16px;border:1.5px solid var(--navy);border-radius:12px;padding:16px}'
            '.qz .k{font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:var(--red)}'
            '.qz .qq{font-size:17px;font-weight:600;color:var(--ink);line-height:1.35;margin:4px 0 12px}'
            '.qz button{display:block;width:100%;font:inherit;font-size:16px;font-weight:600;color:var(--navy);background:#fff;border:1.5px solid #CFD5E2;border-radius:9px;padding:12px;margin-top:8px;cursor:pointer;text-align:left}'
            '.qz button.ok{background:var(--navy);border-color:var(--navy);color:#fff}.qz button.no{border-color:var(--red);color:var(--red);text-decoration:line-through}'
            '.qz .res{font-size:15px;font-weight:700;margin-top:12px;line-height:1.45}.qz .fact{border:0;padding:0;margin-top:6px}'
            '.qz .k{display:flex;justify-content:space-between;align-items:center}.qz .dots i{display:inline-block;width:8px;height:8px;border-radius:50%;background:#CFD5E2;margin-left:4px}.qz .dots i.on{background:var(--navy)}'
            '.qz .skip{display:block;text-align:right;font-size:13px;color:var(--muted);margin-top:12px}'
            '.qz button.nx{background:var(--navy);color:#fff;border-color:var(--navy);text-align:center;margin-top:14px}'
            '.qz .score{display:block;border-top:1px solid var(--line);margin-top:14px;padding-top:12px;font-size:16px;font-weight:700;color:var(--navy);text-decoration:none}'
            '.qz [hidden]{display:none!important}</style>')


def quiz(question, choices, answer, fact_html, q2, choices2, answer2, right2, wrong2, score_line):
    """Two-question quiz (Scott, Dec 19). Q1 is from the board's public numbers; Q2 is about what we offer free.
    Skip link on both steps jumps to the sign-up form. #guessed answers Q1, #q2 also answers Q2 (for screenshots)."""
    def btns(cs, ans):
        return "".join(f'<button type="button" data-a="{1 if c == ans else 0}">{esc(c)}</button>' for c in cs)
    skip = '<a class="skip" href="#sg-f">Skip to sign-up ↓</a>'
    return (QUIZ_CSS + '<div class="qz" id="qz">'
            f'<div class="st" id="qz1"><div class="k">Quick quiz · 1 of 2<span class="dots"><i class="on"></i><i></i></span></div><div class="qq">{question}</div>{btns(choices, answer)}'
            f'<div class="res" hidden></div><div class="ff" hidden>{fact_html}<button type="button" class="nx" id="qz-next">Next question →</button></div>{skip}</div>'
            f'<div class="st" id="qz2" hidden><div class="k">Quick quiz · 2 of 2<span class="dots"><i class="on"></i><i class="on"></i></span></div><div class="qq">{q2}</div>{btns(choices2, answer2)}'
            f'<div class="res" hidden data-right="{esc(right2)}" data-wrong="{esc(wrong2)}"></div>'
            f'<a class="score" id="qz-s" href="#sg-f" hidden data-t="{esc(score_line)}"></a>{skip}</div></div>'
            '<script>(function(){var score=0;'
            'function setup(id,cb){var st=document.getElementById(id),bs=st.querySelectorAll("button[data-a]"),done=false;'
            'function pick(b){if(done)return;done=true;var right=b.getAttribute("data-a")==="1";if(right)score++;'
            'bs.forEach(function(x){x.disabled=true;if(x.getAttribute("data-a")==="1")x.className="ok";else if(x===b)x.className="no"});'
            'var sk=st.querySelector(".skip");if(sk)sk.hidden=true;cb(st,right)}'
            'bs.forEach(function(b){b.addEventListener("click",function(){pick(b)})});return function(){pick(bs[0])}}'
            'var a1=setup("qz1",function(st,right){var r=st.querySelector(".res");r.textContent=right?"You got it!":"Good guess. Here\'s the answer:";r.style.color=right?"var(--navy)":"var(--red)";r.hidden=false;st.querySelector(".ff").hidden=false});'
            'var a2=setup("qz2",function(st,right){var r=st.querySelector(".res");r.textContent=right?r.getAttribute("data-right"):r.getAttribute("data-wrong");r.style.color="var(--navy)";r.hidden=false;'
            'var s=document.getElementById("qz-s");s.textContent="You got "+score+" of 2. "+s.getAttribute("data-t")+" ↓";s.hidden=false});'
            'function next(){document.getElementById("qz1").hidden=true;document.getElementById("qz2").hidden=false}'
            'document.getElementById("qz-next").addEventListener("click",next);'
            'if(location.hash==="#guessed"||location.hash==="#q2")a1();'
            'if(location.hash==="#q2"){next();var bs=document.querySelectorAll("#qz2 button[data-a]");bs[bs.length-1].click()}})();</script>')


def round5k(v):
    return int(round(v / 5000.0) * 5000)


def seller_quiz():
    if not MARKET:
        return ""
    m = MARKET[0]
    st = stat(m, "Median sale price")
    try:
        v = int(st["value"].replace("$", "").replace(",", ""))
    except (TypeError, ValueError, AttributeError):
        return seller_fact()
    ans = f"About ${int(round(v / 1000.0)) * 1000:,}"
    choices = [f"About ${round5k(v * 0.86):,}", ans, f"About ${round5k(v * 1.15):,}"]
    month = esc(m["label"].split()[0])
    return quiz(f"What did the typical home in Greater Baton Rouge sell for in {month}?", choices, ans, seller_fact(),
                "What does it cost to get a professional value opinion on your home?", ["About $150", "About $400", "Nothing"], "Nothing",
                "You got it! It's free. Ask for one from your report and we'll get back to you within one business day. No obligation.",
                "It's actually free. Ask for one from your report and we'll get back to you within one business day. No obligation.",
                "Want the numbers for your own neighborhood?")


def buyer_quiz():
    if not MARKET:
        return ""
    m = MARKET[0]
    ms = stat(m, "Months of supply")
    try:
        mo = float(ms["value"])
    except (TypeError, ValueError):
        return buyer_fact()
    ans = "A seller's market" if mo < 4 else ("A balanced market" if mo <= 6 else "A buyer's market")
    return quiz("Right now in Greater Baton Rouge, is it a buyer's market or a seller's market?",
                ["A seller's market", "A balanced market", "A buyer's market"], ans, buyer_fact(),
                "What does it cost to get a buyer's guide to real estate?", ["About $20", "About $50", "Nothing"], "Nothing",
                "You got it! It's free. Sign up below and we'll email it to you, with no obligation.",
                "It's actually free. Sign up below and we'll email it to you, with no obligation.",
                "Want the buyer guide and a monthly market update?")

def sign_form(side):
    p = side
    if side == "seller":
        pick = ('<label class="t" for="sg-sub">Your subdivision<input type="text" id="sg-sub" name="subdivision" list="sg-list" autocomplete="off"></label>'
                '<datalist id="sg-list"></datalist>')
        consent, button = SELL_CONSENT, "Email my report"
    else:
        pick = ('<label class="t" for="sg-pr">Your price range<select id="sg-pr" name="price_range"><option value="">Pick a price range</option>'
                + "".join(f'<option value="{k}">{esc(v)}</option>' for k, v in PRICE_RANGES) + '</select></label>')
        consent, button = BUY_CONSENT, "Email me the buyer guide"
    return (f'<form class="sf" id="sg-f" novalidate>{pick}'
            '<label class="t" for="sg-em">Email<input type="email" id="sg-em" name="email" autocomplete="email" inputmode="email"></label>'
            '<label class="hp">Leave this empty<input name="hp" tabindex="-1" autocomplete="off"></label>'
            f'<label class="ck"><input type="checkbox" id="sg-ok" name="consent"><span>{esc(consent)}</span></label>'
            '<div class="win"><div class="a">Sign up for the free monthly email and you\'re entered to win a</div><div class="b">$25 Cafe Verdino gift card</div></div>'
            '<span class="err" id="sg-err" role="alert" hidden></span>'
            f'<button type="submit" id="sg-btn">{button}</button>'
            '<p class="sm">No purchase necessary. Signing up and confirming your email enters you in our monthly drawings. Not tied to buying, selling or referring. '
            f'<a href="{page_url("drawing")}">Official rules</a></p></form>'
            '<div class="done" id="sg-done" hidden><h3>You\'re all set.</h3><p id="sg-done-t"></p>'
            f'<p class="m">Questions? Call us at <a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a>.</p></div>'
            + sign_js(side, consent))


def sign_js(side, consent):
    pick = ('var v=document.getElementById("sg-sub").value.trim();if(!v)return bad("Type your subdivision.");b.subdivision=v;'
            if side == "seller" else
            'var v=document.getElementById("sg-pr").value;if(!v)return bad("Pick a price range.");b.price_range=v;')
    sub_js = ('var s=document.getElementById("sg-sub"),l=document.getElementById("sg-list"),ld=false;'
              's.addEventListener("focus",function(){if(ld)return;ld=true;fetch("' + img("/subdivisions.json") + '").then(function(r){return r.json()}).then(function(a){'
              'l.innerHTML=a.map(function(n){var o=document.createElement("option");o.value=n;return o.outerHTML}).join("")}).catch(function(){})});'
              if side == "seller" else "")
    return ('<script>(function(){var f=document.getElementById("sg-f"),e=document.getElementById("sg-err"),btn=document.getElementById("sg-btn");' + sub_js +
            'function bad(t){e.textContent=t;e.hidden=false;return false}'
            'f.addEventListener("submit",function(ev){ev.preventDefault();e.hidden=true;'
            'var b={action:"signup",side:"' + side + '",source:"coffee-sign",page:location.pathname.replace(/\\/$/,""),consent_text:' + json.dumps(consent) + '};'
            + pick +
            'var m=document.getElementById("sg-em").value.trim();if(!/^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$/.test(m))return bad("Enter a valid email.");b.email=m;'
            'b.consent=document.getElementById("sg-ok").checked;b.drawing=b.consent;'
            'if(!b.consent)return bad("Check the box to get your report and enter the drawing.");'
            'b.hp=f.querySelector("input[name=hp]").value;btn.disabled=true;'
            'fetch("' + FARM_URL + '",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)})'
            '.then(function(r){return r.json()}).then(function(r){if(!r||!r.ok)throw (r&&r.error)||0;f.hidden=true;'
            'document.getElementById("sg-done-t").textContent=b.side==="seller"?"Your neighborhood report usually arrives within one business day. We just sent a note to "+m+". In it, tap \u201cConfirm my email and enter the drawing\u201d to get the report every month and enter the gift card drawing.":"Your buyer guide is on its way to "+m+". In that email, tap \u201cConfirm my email and enter the drawing\u201d to get it every month and enter the gift card drawing.";'
            'document.getElementById("sg-done").hidden=false})'
            '.catch(function(x){btn.disabled=false;bad(typeof x==="string"&&x?x:"Something went wrong. Please try again, or call us at ' + OFFICE + '.")})})})();</script>')


def sell_page():
    s = sign_head(f"Selling a home in 2027? Start here. | {COMPANY}", "Free monthly report: how homes in your neighborhood are selling.")
    s += sign_bar() + '<main>'
    s += ('<div class="eb">For homeowners</div>'
          '<h1>Selling a home in 2027?<br><em>Start here.</em></h1><p class="m" style="margin-top:6px">Free. No obligation to buy or sell. Unsubscribe any time.</p>' + seller_quiz())
    s += ('<h2>Get this for your neighborhood</h2>'
          '<p class="m">How homes in your neighborhood are selling. Free, by email, usually within one business day, then once a month.</p>'
          f'<div class="pk"><img src="{img("/img/report-example-seller.jpg")}" alt="Example of the neighborhood report email" width="900" height="1344" loading="lazy"></div>'
          '<div class="pkc">Example report with sample numbers. Yours shows your neighborhood if it\'s on our list, or the Baton Rouge area.</div>'
          '<div class="ends">Every report ends with<br><span class="pill">Want to know what your house is worth? Just&nbsp;ask</span></div>')
    s += sign_form("seller") + '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def buy_page():
    s = sign_head(f"Buying a home in 2027? Start here. | {COMPANY}", "The Greater Baton Rouge market each month, a buying tip, and our one-page buyer guide. Free, by email.")
    s += sign_bar() + '<main>'
    s += ('<div class="eb">For buyers · updated monthly</div>'
          '<h1>Buying a home in 2027?<br><em>Start here.</em></h1>'
          '<p class="m" style="margin-top:6px">Free. No obligation to buy or sell. Unsubscribe any time.</p>' + buyer_quiz())
    s += ('<h2>Get our free monthly buyer email</h2>'
          '<p class="m">Where the Greater Baton Rouge market stands each month, a tip on buying a home in today\'s market, and our one-page buyer guide. Free, by email.</p>'
          f'<div class="pk"><img src="{img("/img/report-example-buyer.jpg")}" alt="Example of the monthly buyer email" width="900" height="1800" loading="lazy"></div>'
          '<div class="pkc">Example email. The numbers come from public GBRAR market reports and update each month.</div>'
          '<div class="ends">Every email ends with<br><span class="pill">Want to see homes in your price range? Just&nbsp;ask</span></div>')
    s += sign_form("buyer")
    s += '<p class="sm" style="margin-top:14px;font-size:12px">Need a lender? Ask us and we\'ll share a few we trust.</p>'
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def token_js(action, fields_js, ok_text):
    """Shared script for /ask, /unsubscribe and /confirm: reads ?t= from the link in the email and posts it to the farm function."""
    return ('<script>(function(){var t=new URLSearchParams(location.search).get("t")||"",f=document.getElementById("tk-f"),e=document.getElementById("sg-err"),btn=document.getElementById("sg-btn");'
            'if(!t){f.hidden=true;e.textContent="This link is missing its code. Please use the button in your email, or call us at ' + OFFICE + '.";e.hidden=false;return}'
            'f.addEventListener("submit",function(ev){ev.preventDefault();e.hidden=true;var b={action:"' + action + '",t:t};' + fields_js +
            'btn.disabled=true;fetch("' + FARM_URL + '",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(b)})'
            '.then(function(r){return r.json()}).then(function(r){if(!r||!r.ok)throw (r&&r.error)||0;f.hidden=true;document.getElementById("sg-done").hidden=false})'
            '.catch(function(x){btn.disabled=false;e.textContent=typeof x==="string"&&x?x:"Something went wrong. Please try again, or call us at ' + OFFICE + '.";e.hidden=false})})})();</script>')


def ask_page():
    """Opened from the red button in a report email: /ask/?t=TOKEN&s=seller|buyer. Sellers give an address for a value; buyers don't."""
    s = sign_head(f"Your report: next step | {COMPANY}", "Send Gaspard & Co Real Estate a question about your home or the homes you want.")
    s += sign_bar() + '<main>'
    s += ('<div class="eb">From your report</div><h1 id="tk-h">Find out what your home is worth.</h1>'
          '<p id="tk-i">Tell us your address and we\'ll get back to you with a value within one business day. No cost, no obligation.</p>'
          '<form class="sf" id="tk-f" novalidate>'
          '<div class="nm"><label class="t" for="tk-fn">First name<input type="text" id="tk-fn" autocomplete="given-name" required></label>'
          '<label class="t" for="tk-ln">Last name<input type="text" id="tk-ln" autocomplete="family-name" required></label></div>'
          '<label class="t" for="tk-ad" id="tk-adl">Your home\'s address<input type="text" id="tk-ad" autocomplete="street-address">'
          '</label>'
          '<label class="t" for="tk-ph"><span id="tk-phl">Best number to reach you (optional)</span><input type="tel" id="tk-ph" autocomplete="tel" inputmode="tel"></label>'
          '<label class="t" for="tk-no">Your question, or anything we should know (optional)<textarea id="tk-no" rows="3"></textarea></label>'
                    '<span class="err" id="sg-err" role="alert" hidden></span><button type="submit" id="sg-btn">Send my request</button>'
          '<p class="sm" id="tk-fine">Our answer on value is a licensed agent\'s opinion of market value, not an appraisal.</p></form>'
          f'<div class="done" id="sg-done" hidden><h3>Got it. Thank you.</h3><p>We\'ll be in touch soon. Need us now? Call <a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a>.</p></div>'
          '<script>(function(){var s=new URLSearchParams(location.search).get("s"),no=document.getElementById("tk-no");'
          'if(s==="buyer"){document.getElementById("tk-adl").style.display="none";document.getElementById("tk-fine").style.display="none";document.getElementById("tk-h").textContent="See homes in your price range.";document.getElementById("tk-i").textContent="Tell us who you are and what you\'re looking for. We\'ll reach out to set up your home search, so you see new homes in your price range as they come on the market. No obligation.";document.getElementById("tk-phl").textContent="Best number to reach you (so we can set up your home search)";'
          'document.querySelector("label[for=tk-no]").firstChild.textContent="What are you looking for? (optional)";'
          'no.placeholder="For example: 3 bedrooms near my work, moving by summer"}'
          'else{no.placeholder="For example: thinking about selling in the spring"}})();</script>')
    s += token_js("ask", 'var buyer=new URLSearchParams(location.search).get("s")==="buyer";'
                         'var a=buyer?"":document.getElementById("tk-ad").value.trim(),n=document.getElementById("tk-no").value.trim(),ph=document.getElementById("tk-ph").value.trim();'
                         'if(!buyer&&!a){e.textContent="Add your home\'s address so we can tell you what it\'s worth.";e.hidden=false;return}'
                         'var fn=document.getElementById("tk-fn").value.trim(),ln=document.getElementById("tk-ln").value.trim();'
                         'if(!fn||!ln){e.textContent="Add your first and last name so we know who to reach.";e.hidden=false;return}b.first_name=fn;b.last_name=ln;'
                         'if(a)b.address=a;if(n)b.note=n;if(ph)b.phone=ph;', "")
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


HOME_VALUE_URL = "https://dghhshflvogqxwjkrkev.supabase.co/functions/v1/home-value"


def home_value_page():
    """Opened from the home value button in the monthly Worth Knowing email: /home-value/?t=CODE (a past client's private
    code; ?t=test shows sample details and saves nothing). Requests go to the CRM function "home-value", not Netlify Forms."""
    s = open(os.path.join(ROOT, "templates", "home-value.html"), encoding="utf-8").read()
    cell = LANDING["cell"]
    for k, v in {"{{LOGO}}": img("/img/logo.svg"), "{{PHOTO}}": img("/email/scott-headshot.jpg"), "{{API}}": HOME_VALUE_URL,
                 "{{CELL}}": digits(cell), "{{CELLSHOW}}": esc(cell), "{{OFFICED}}": digits(SITE["office_phone"]), "{{OFFICE}}": OFFICE,
                 "{{ADDRESS}}": esc(FULL_ADDRESS), "{{LICENSE}}": esc(SITE["brokerage_license"]), "{{PRIVACY}}": page_url("privacy")}.items():
        s = s.replace(k, v)
    return s


def unsubscribe_page():
    s = sign_head(f"Unsubscribe | {COMPANY}", "Stop the monthly report emails.")
    s += sign_bar() + '<main>'
    s += ('<div class="eb">Email settings</div><h1>Are you sure?</h1>'
          '<p>If you unsubscribe, you\'ll stop getting our monthly report emails and you\'ll be out of the monthly $25 Cafe Verdino gift card drawing.</p>'
          '<form class="sf" id="tk-f" novalidate><span class="err" id="sg-err" role="alert" hidden></span>'
          '<button type="button" id="uk-keep" style="background:var(--navy,#011E60)">Keep me on the list</button>'
          '<button type="submit" id="sg-btn" style="background:#fff;color:var(--navy,#011E60);border:2px solid var(--navy,#011E60)">Unsubscribe</button></form>'
          '<div class="done" id="uk-done" hidden><h3>Great, you\'re still on the list.</h3><p>You\'ll keep getting your monthly report, and you\'re still in the gift card drawing.</p></div>'
          '<div class="done" id="sg-done" hidden><h3>You\'re unsubscribed.</h3><p>You won\'t get any more report emails from us, and you\'re out of later drawings. You can sign up again any time.</p></div>'
          '<script>document.getElementById("uk-keep").addEventListener("click",function(){document.getElementById("tk-f").hidden=true;document.getElementById("uk-done").hidden=false});</script>')
    s += token_js("unsubscribe", "", "")
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def buyer_guide_page():
    """One-page buyer guide (Scott's Claude Doc, Dec 20). Linked from the buyer report email."""
    steps = [("Your plan.", "We listen and help you build a plan (your timing, price range, area and more)."),
             ("Pre-approval.", "We connect you with local lenders we trust, so you can get pre-approved and see your financial picture (out-of-pocket costs, down payment, monthly note)."),
             ("Buyer Consultation.", "We sit down with you and walk through the A to Z of buying a home (touring, offers, inspections, appraisal, title and closing)."),
             ("Touring homes.", "We show you homes that fit your plan and help you weigh each one (layout, condition, location, price)."),
             ("Your offer.", "We help you make a well-informed offer based on what nearby homes have sold for, and negotiate it (price, terms, timing, deposit)."),
             ("Inspections and due diligence.", "We help guide you through your inspection period (inspection report, repair requests, and homeowners and flood insurance quotes now, so any surprise in the premium shows up while you still have options)."),
             ("Appraisal and title.", "We help keep things moving with your lender and the title company (appraisal, title work, loan approval)."),
             ("Closing.", "We help you get ready for the closing table (repair receipts, final walk-through, signing at the title company, your keys).")]
    # Dec 22 (Scott): Joie D. replaces Mary N. + Donna S. (her sale closed through the company; she OK'd use on the site).
    quotes = [("\u201cEverything was seamless and they treated us like family. We are so grateful. They went above and beyond to help us every step of the way.\u201d", "Joie D.")]
    s = sign_head(f"Buyer guide: from first call to keys | {COMPANY}", "Buying a home comes down to eight steps. Here they are at a glance.")
    s += sign_bar() + '<main>'
    s += ('<div class="eb">Buyer guide</div><h1>From first call<br><em>to keys.</em></h1>'
          '<p class="m" style="margin-top:6px">Buying a home comes down to eight steps. Here they are at a glance.</p>'
          '<ol class="bg-steps">' + "".join(f'<li><b>{esc(h)}</b> {esc(t)}</li>' for h, t in steps) + '</ol>'
          '<h2>What buyers say</h2>'
          + "".join(f'<blockquote class="bg-q"><p>{esc(q)}</p><footer><b>{esc(n)}</b>, bought with a {COMPANY} agent</footer></blockquote>' for q, n in quotes) +
          '<h2>Let\u2019s talk it through</h2>'
          '<p class="m">Every step has details that matter, and the market keeps changing. Book a <b>Buyer Consultation</b> with one of our agents, where we explain the A to Z of buying a home. No cost, no obligation. Bring your questions.</p>'
          f'<a class="bg-call" href="tel:{digits(SITE["office_phone"])}">Call {OFFICE} to book</a>'
          '<p class="sm" style="margin-top:18px;font-size:12px"><i>General information, not legal, tax or lending advice.</i></p>'
          '<style>.bg-steps{margin:18px 0 8px;padding-left:22px;display:grid;gap:12px;font-size:16px;line-height:1.5;color:var(--ink)}.bg-steps b{color:var(--navy,#011E60)}'
          '.bg-q{margin:14px 0;padding:4px 0 4px 16px;border-left:4px solid var(--navy,#011E60)}.bg-q p{font-family:Georgia,serif;font-size:17px;line-height:1.5;margin:0 0 6px}.bg-q footer{font-size:13px;color:#666}'
          '.bg-call{display:block;text-align:center;margin-top:14px;background:var(--red,#AD0908);color:#fff;font-weight:700;border-radius:14px;padding:16px;text-decoration:none}</style>')
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def start_page():
    """One QR code for both sign faces (Scott, Dec 21 idea; DRAFT): the person picks buying or selling here."""
    s = sign_head(f"Buying or selling a home in 2027? Start here. | {COMPANY}", "Free monthly market reports for buyers and sellers.")
    s += sign_bar() + '<main>'
    s += ('<style>.ch{display:block;margin-top:14px;padding:18px 18px 16px;border:2px solid var(--navy);border-radius:14px;text-decoration:none;color:var(--ink)}'
          '.ch b{display:flex;justify-content:space-between;align-items:center;font-size:22px;font-weight:800;color:var(--navy)}.ch b span{color:var(--red);font-size:24px}'
          '.ch i{display:block;font-style:normal;font-size:15px;color:var(--muted);margin-top:4px;line-height:1.4}'
          '.ch.sel{background:var(--navy)}.ch.sel b{color:#fff}.ch.sel b span{color:#fff}.ch.sel i{color:#D6DBE8}'
          '.sg p.both{font-size:14px;color:var(--muted);text-align:center;margin-top:14px}'
          '.gw{margin-top:26px;text-align:center;border-top:1px solid var(--line);padding-top:18px}.gw .w1{font-size:16px;font-weight:600}.gw .w2{font-size:21px;font-weight:800;color:var(--red)}</style>'
          '<div class="eb">Buyers &amp; sellers</div>'
          '<h1>Buying or selling a home in 2027?<br><em>Start here.</em></h1><p class="m" style="margin-top:6px">Free. No obligation to buy or sell. Unsubscribe any time.</p>'
          '<p class="m" style="margin-top:6px">Which one are you?</p>'
          '<a class="ch sel" href="/sell/"><b>Thinking of selling <span>→</span></b><i>Your neighborhood report: how homes in your neighborhood are selling.</i></a>'
          '<a class="ch sel" href="/buy/"><b>Thinking of buying <span>→</span></b><i>The monthly market, our buyer guide, and a buying tip.</i></a>'
          '<p class="both">Thinking of both? Start with selling. We\'ll help with the rest.</p>'
          '<div class="gw"><div class="w1">Either way, sign up for the free monthly email and you\'re entered to win a</div><div class="w2">$25 Cafe Verdino gift card</div>'
          '<p class="sm" style="font-size:12px;margin-top:6px">No purchase necessary. <a href="/drawing/">Official rules</a></p></div>')
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def confirm_page():
    """From the "Confirm my email and enter the drawing" link in the first report email: /confirm/?t=TOKEN.
    A button (not an automatic confirm on load) so email link scanners can't confirm for someone."""
    s = sign_head(f"Confirm your email | {COMPANY}", "Confirm your monthly report email.")
    s += sign_bar() + '<main>'
    s += ('<div class="eb">Email settings</div><h1>Confirm your email</h1>'
          '<p>One tap and you\'ll get your report every month and be entered in our monthly $25 Cafe Verdino gift card drawing. Unsubscribe anytime.</p>'
          '<form class="sf" id="tk-f" novalidate><span class="err" id="sg-err" role="alert" hidden></span>'
          '<button type="submit" id="sg-btn">Confirm my email and enter the drawing</button></form>'
          '<div class="done" id="sg-done" hidden><h3>You\'re confirmed and entered.</h3><p>Your report comes once a month, and you\'re in every monthly drawing while you\'re subscribed. <a href="/drawing/">Official rules</a></p></div>')
    s += token_js("confirm", "", "")
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def drawing_page():
    s = sign_head(f"Gift card drawing: official rules | {COMPANY}", "Official rules for the monthly Cafe Verdino gift card drawing.")
    s += sign_bar() + '<main class="rules">'
    s += (f'<div class="eb">Official rules</div><h1>Monthly gift card drawing</h1>'
          '<p><b>No purchase necessary.</b></p>'
          f'<h3>Who runs it</h3><p>{esc(SITE["legal_name"])}, {esc(FULL_ADDRESS)}, {OFFICE}. Cafe Verdino is not a sponsor.</p>'
          '<h3>Who can enter</h3><p>Louisiana residents 18 and older. Our agents, staff and their households can\'t enter.</p>'
          '<h3>How to enter</h3><p>Sign up for our free monthly market email at gaspardandcorealestate.com/start (or scan the QR code on our sign), then tap \u201cConfirm my email and enter the drawing\u201d in the first email we send you. Everyone on our confirmed email list when a drawing is held is entered, so you stay in every monthly drawing for as long as you stay subscribed. You must be subscribed on the day of the drawing to be entered. If you unsubscribe, you\'re out of later drawings until you sign up again. One entry per person per drawing.</p>'
          '<h3>Prize</h3><p>One $25 Cafe Verdino gift card each month. No cash value.</p>'
          '<h3>Winner</h3><p>Drawings run monthly through December 2027. We draw one winner at random within 5 days after each month ends and tell them by email. Odds depend on how many people enter. If the winner doesn\'t reply within 5 days, we draw again. A winner keeps their prize even if they unsubscribe later.</p>'
          '<p class="m" style="margin-top:18px">Void where prohibited. Last updated: DRAFT, December 2026.</p>')
    s += '</main>' + sign_footer()
    return s + "</body>\n</html>\n"


def main():
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    if not PREVIEW:
        shutil.copytree(STATIC, OUT, dirs_exist_ok=True)
    write("index.html", home())
    write("agents/index.html", agents_page())
    write("about/index.html", about_page())
    write("search/index.html", search_page())
    write("privacy/index.html", privacy_page())
    write("thanks/index.html", thanks_page())
    write("thanks-report/index.html", thanks_report_page())
    write("gaspard-team/index.html", landing_page())
    write("sell/index.html", sell_page())
    write("buy/index.html", buy_page())
    write("ask/index.html", ask_page())
    write("home-value/index.html", home_value_page())
    write("unsubscribe/index.html", unsubscribe_page())
    write("confirm/index.html", confirm_page())
    write("start/index.html", start_page())
    write("buyer-guide/index.html", buyer_guide_page())
    if MARKET:  # public GBRAR numbers for the buyer report email (farm-report reads this; no MLS/Warehouse data)
        m = MARKET[0]
        os.makedirs(os.path.join(OUT, "market"), exist_ok=True)
        open(os.path.join(OUT, "market", "latest.json"), "w", encoding="utf-8").write(json.dumps({k: m.get(k) for k in ("month", "label", "stats", "summary", "source", "source_url")}, ensure_ascii=False))
    write("drawing/index.html", drawing_page())
    if MARKET:
        write("market/index.html", market_index())
        for m in MARKET:
            write(f"market/{m['month']}/index.html", market_page(m))
    if AREAS:
        write("areas/index.html", areas_index())
        for a in AREAS:
            write(f"areas/{a['slug']}/index.html", area_page(a))
    for t in TEAMS:
        write(f"teams/{t['slug']}/index.html", team_page(t))
    for a in AGENTS:
        write(f"agents/{a['slug']}/index.html", agent_page(a))
        if a.get("landing_page"):
            write(f"{a['slug']}/index.html", agent_landing_page(a))
            if not PREVIEW:
                with open(os.path.join(OUT, a["slug"], f"{a['slug']}.vcf"), "w", encoding="utf-8", newline="") as f:
                    f.write(vcard(a))
    if PORTAL and PREVIEW:
        write("agent-portal/index.html", portal_page())
    elif PORTAL and PORTAL_LOGINS:  # live site: publish the portal only when the logins are set, so it is never open to the public
        write("agent-portal/index.html", portal_page())
        files = os.path.join(OUT, "agent-portal", "files")
        os.makedirs(files, exist_ok=True)
        for fn in os.listdir(PORTAL_FILES):
            if fn != "README.md" and os.path.isfile(os.path.join(PORTAL_FILES, fn)):
                shutil.copy2(os.path.join(PORTAL_FILES, fn), files)
        rule = f"  Basic-Auth: {PORTAL_LOGINS}\n  X-Robots-Tag: noindex, nofollow\n  Cache-Control: private, no-store\n"
        with open(os.path.join(OUT, "_headers"), "a", encoding="utf-8") as h:
            h.write(f"/agent-portal\n{rule}/agent-portal/\n{rule}/agent-portal/*\n{rule}")
        print(f"Agent portal published with {len(PORTAL_LOGINS.split())} logins")
    elif PORTAL:
        print("Agent portal skipped: AGENT_PORTAL_LOGINS is not set in Netlify")
    if not PREVIEW:  # help search engines find every page
        base = SITE.get("site_url", "https://gaspardandcorealestate.com").rstrip("/")
        paths = ["", "agents/", "about/"] + (["search/"] if SITE.get("idx_embed", "").strip() else []) + ["gaspard-team/"] + ((["market/"] + [f"market/{m['month']}/" for m in MARKET]) if MARKET else []) + ((["areas/"] + [f"areas/{x['slug']}/" for x in AREAS]) if AREAS else []) + [f"teams/{t['slug']}/" for t in TEAMS if t["slug"] != LANDING_TEAM] + [f"agents/{a['slug']}/" for a in AGENTS] + [f"{a['slug']}/" for a in AGENTS if a.get("landing_page")]
        sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        latest = MARKET[0]["published"] if MARKET else ""
        mod = {f"market/{m['month']}/": m["published"] for m in MARKET}
        mod.update({"": latest, "market/": latest, "areas/": latest, **{f"areas/{x['slug']}/": latest for x in AREAS}})
        sm += "".join(f"  <url><loc>{base}/{p}</loc>" + (f"<lastmod>{mod[p]}</lastmod>" if mod.get(p) else "") + "</url>\n" for p in paths) + "</urlset>\n"
        open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(sm)
        open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8").write(f"User-agent: *\nAllow: /\nDisallow: /agent-portal/\nSitemap: {base}/sitemap.xml\n")
        open(os.path.join(OUT, "llms.txt"), "w", encoding="utf-8").write(llms_txt(base))
        if os.environ.get("CONTEXT") == "production":  # tell Bing (which feeds ChatGPT and Copilot) and others about updated pages
            indexnow(base, paths)
    if PREVIEW:  # artifact entry page: body only
        s = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
        s = re.sub(r"^<!doctype html>.*?<head>\s*<meta charset=\"utf-8\">\s*<meta name=\"viewport\"[^>]*>\s*", "", s, flags=re.S)
        s = s.replace("</head>\n<body>\n", "").replace("</body>\n</html>\n", "")
        open(os.path.join(OUT, "_artifact_index.html"), "w", encoding="utf-8").write(s)
    print(f"Built {len(AGENTS)} agents, {len(TEAMS)} teams into {OUT}")


INDEXNOW_KEY = "7315a52c0c5142eab39be7c155f16725"  # public by design: the same key is served at /7315a52c0c5142eab39be7c155f16725.txt


def indexnow(base, paths):
    """Ping IndexNow after a live deploy. Never fails the build."""
    import json as _j, urllib.request
    host = base.split("//", 1)[1]
    body = _j.dumps({"host": host, "key": INDEXNOW_KEY, "keyLocation": f"{base}/{INDEXNOW_KEY}.txt",
                     "urlList": [f"{base}/{p}" for p in paths]}).encode()
    try:
        req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body, headers={"Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=10) as r:
            print(f"IndexNow: {r.status} for {len(paths)} pages")
    except Exception as e:
        print(f"IndexNow skipped: {e}")


if __name__ == "__main__":
    main()
