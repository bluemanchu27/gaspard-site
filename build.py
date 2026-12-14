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


def head(title, desc, canonical=""):
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            f'<title>{title}</title>\n<meta name="description" content="{desc}">\n'
            + (f'<link rel="canonical" href="{canonical}">\n' if canonical and not PREVIEW else '') +
            f'<link rel="icon" href="{img("/img/logo.svg")}">\n{FONTS}\n'
            f'<link rel="stylesheet" href="{url("style.css")}">\n</head>\n<body>\n')


def header(current):
    def nav(path, label, key):
        cur = ' aria-current="page"' if key == current else ''
        return f'<a href="{page_url(path)}"{cur}>{label}</a>'
    search = nav("search", "Search", "search") if SITE.get("idx_embed", "").strip() else ""
    return (f'<header class="site"><div class="wrap"><a class="logo" href="{page_url("")}">'
            f'<img src="{img("/img/logo.svg")}" alt="{COMPANY}" width="360" height="223"></a>'
            f'<nav aria-label="Main">{search}{nav("agents", "Agents", "agents")}{nav("about", "About", "about")}'
            f'<a href="tel:{digits(SITE["office_phone"])}">Call</a></nav></div></header>\n')


def footer():
    email = esc(SITE["office_email"])
    return (f'<footer class="site"><div class="wrap"><img src="{img("/img/logo.svg")}" alt="{COMPANY}" width="360" height="223" loading="lazy">'
            f'<div class="cols"><div><strong style="font-weight:600;color:var(--ink)">Office</strong><a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a></div>'
            f'<div><strong style="font-weight:600;color:var(--ink)">Email</strong><a href="mailto:{email}" style="overflow-wrap:anywhere">{email}</a></div>'
            f'<div><strong style="font-weight:600;color:var(--ink)">Address</strong><span>{esc(FULL_ADDRESS)}</span></div></div>'
            + (f'<p class="fine" style="color:var(--body)">Serving {esc(parishes_sentence())} parishes, Louisiana.</p>' if SITE.get("service_areas") else '')
            + f'<p class="fine">{esc(SITE["legal_name"])}. Licensed by the Louisiana Real Estate Commission, brokerage license {esc(SITE["brokerage_license"])}. '
            'Equal Housing Opportunity.</p>'
            + (f'<p class="fine"><a href="{page_url("agent-portal")}" rel="nofollow">Agent login</a></p>' if portal_live() else '')
            + '</div></footer>\n')


def portal_live():
    """The footer's Agent login link shows only when the portal is actually on the site."""
    return bool(PORTAL) and (PREVIEW or bool(PORTAL_LOGINS))


def tail():
    return "</body>\n</html>\n"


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
    s = head(f"{COMPANY} | Baton Rouge Real Estate Agents", f"{COMPANY}, local real estate agents serving Greater Baton Rouge. Founded in 2026.")
    s += header("home")
    s += ('<main><div class="wrap"><section class="hero">'
          '<div class="sketch-wrap"><script>try{if(sessionStorage.getItem("signSeen"))document.documentElement.classList.add("sign-seen");else sessionStorage.setItem("signSeen","1")}catch(e){}</script>'
          f'<img class="sketch" src="{img("/img/office-sketch-blank.jpg")}" alt="Drawing of the {COMPANY} office on Jones Creek Road, with the Gaspard &amp; Co Real Estate sign" width="949" height="924">'
          + sign_svg() + '</div>'
          f'<div class="copy"><p class="eyebrow tagline">{esc(SITE["home_eyebrow"])}</p>'
          f'<h1>{esc(SITE["home_headline"])}</h1><p>{esc(SITE["home_subline"])}</p>'
          f'<div class="actions"><a class="call" href="tel:{digits(SITE["office_phone"])}">Talk to an agent'
          f'<span style="font-weight:400;font-size:14px;opacity:.9">Call {OFFICE}</span></a>'
          f'<a class="arrow" href="{page_url("agents")}">See our agents</a></div></div></section>'
          f'<section class="block rule" aria-labelledby="ag"><div class="head"><h2 id="ag">Our agents</h2><a class="arrow" href="{page_url("agents")}">See all</a></div>'
          '<div class="grid all">'
          + "".join(card(a) for a in preview) +
          f'</div><p style="margin:32px 0 0"><a class="arrow" href="{page_url("agents")}">Meet all of our agents</a></p></section></div>'
          '<section class="about" aria-labelledby="ab"><div class="wrap"><div class="inner"><span class="eyebrow">About the company</span>'
          f'<h2 id="ab">{COMPANY}</h2><p>{esc(SITE["company_story"])}</p></div></div></section>' + faq_html() + org_ld() + '</main>\n')
    return s + footer() + tail()


def agents_page():
    s = head(f"Baton Rouge Real Estate Agents | {COMPANY}", f"Meet the local REALTORS® of {COMPANY}, serving buyers and sellers across Greater Baton Rouge.")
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
                  f'<p style="margin:16px 0 0"><a class="arrow" href="{link}">Meet the team</a></p></div>')
        s += '</div></section>'
    s += '</div></main>\n'
    return s + footer() + tail()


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
    quotes = [r for r in a.get("reviews", []) if r.get("quote", "").strip()]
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
    s = head(f"{name}, REALTOR® in Baton Rouge | {COMPANY}", f"{name}, REALTOR® with {COMPANY}, helping buyers and sellers across Greater Baton Rouge.")
    s += header("agents")
    s += (f'<main><div class="wrap"><p class="back"><a class="arrow" href="{page_url("agents")}" style="font-size:14px">All agents</a></p>'
          f'<article class="agent"><div class="photo"><img src="{img(photo)}" alt="{name}"></div>'
          f'<div class="info"><span class="eyebrow">{esc(team) if team else "REALTOR®"}</span><h1>{name}</h1>'
          f'<a class="call" href="tel:{digits(callnum)}">Call {esc(callnum)}</a>'
          f'<div class="meta">{rows}</div><div class="bio">{bio}</div>{reviews_html(a)}</div></article></div>' + agent_ld(a) + '</main>\n')
    return s + footer() + tail()


def about_page():
    s = head(f"About | {COMPANY}", f"About {COMPANY}, a Baton Rouge real estate company at 6624 Jones Creek Rd.")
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
          '<label class="hp">Leave this empty<input name="company" tabindex="-1" autocomplete="off"></label>'
          '<label for="cc-name">Name<input id="cc-name" name="name" autocomplete="name"></label>'
          '<label for="cc-phone">Phone<input id="cc-phone" name="phone" type="tel" autocomplete="tel"></label>'
          '<label for="cc-email">Email (optional)<input id="cc-email" name="email" type="email" autocomplete="email"></label>'
          '<label for="cc-need">I\'m looking to<select id="cc-need" name="need"><option>Sell</option><option>Buy</option><option>Buy and sell</option><option>Talk about joining Gaspard &amp; Co Real Estate</option><option>Something else</option></select></label>'
          '<label for="cc-msg">Message<textarea id="cc-msg" name="message"></textarea></label>'
          '<p class="err" id="cc-err" hidden>Please add your name and phone number.</p>'
          '<button type="submit">Send message</button></form>'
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
    s = head(f"Agent Portal | {COMPANY}", "Members only.")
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


def thanks_page():
    s = head(f"Thank you | {COMPANY}", "Thanks for reaching out.")
    s += header("")
    s += ('<main><div class="wrap"><section class="block" style="max-width:640px"><span class="eyebrow">Message received</span>'
          '<h1 style="font-size:clamp(40px,6vw,60px);margin-top:12px">Thank you.</h1>'
          '<p class="lede">We got your message and will be in touch soon. If you need us sooner, give the office a call.</p>'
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
        why = (f'<section id="why" class="rule" aria-labelledby="wy"><span class="eyebrow">In our clients\' words</span>'
               f'<h2 id="wy" style="font-size:clamp(30px,4vw,40px);margin-top:10px">{esc(W.get("heading", ""))}</h2>'
               f'<p class="why-intro">{re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(W.get("intro", "")))}</p>'
               f'<p class="why-src"><span aria-hidden="true" style="letter-spacing:2px;color:var(--ink)">★★★★★</span> {esc(W.get("source", ""))}</p>'
               f'<div class="why">{items}</div>'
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
        "{{PEOPLE}}": people,
        "{{IMG}}": img("/img/").rstrip("/"),
        "{{THANKS}}": page_url("thanks"),
        "{{OFFICE}}": OFFICE,
        "{{ADDRESS}}": esc(FULL_ADDRESS),
        "{{LEGAL}}": esc(SITE["legal_name"]),
        "{{LICENSE}}": esc(SITE["brokerage_license"]),
        "{{HOME}}": page_url(""),
        "{{HEADEXTRA}}": ("" if PREVIEW else f'<link rel="canonical" href="{BASE}/gaspard-team/">\n') + team_ld(team),
    }
    for k, v in rep.items():
        tpl = tpl.replace(k, v)
    if not quotes:
        tpl = re.sub(r'\s*<div class="reviews">\s*</div>', "", tpl)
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
    return s.replace("</head>", tag + "</head>", 1)


def write(path, s):
    s = use_webp(s)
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



def market_page(m):
    url = f"{BASE}/market/{m['month']}/"
    title = f"Baton Rouge Housing Market: {m['label']}"
    s = head(f"{title} | {COMPANY}",
             f"Greater Baton Rouge home sales for {m['label']}: median price, homes sold, days on market and supply, from {COMPANY}.", url)
    s += header("market")
    tiles = "".join(f'<div class="mk-tile"><div class="mk-n">{esc(t["name"])}</div><div class="mk-v">{esc(t["value"])}</div>'
                    f'<div class="mk-c">{esc(t["change"])}</div></div>' for t in m["stats"])
    charts = "".join(f'<figure class="mk-chart"><img src="{esc(c["src"])}" alt="{esc(c["alt"])}" loading="lazy"></figure>' for c in m.get("charts", []))
    rows = "".join(f'<tr><td>{esc(p["name"])}</td><td>{esc(p["median"])} ({esc(p["median_change"])})</td><td>{esc(p["sold"])}</td></tr>' for p in m.get("parishes", []))
    parish = (f'<section class="block rule"><h2 style="font-size:28px">By parish</h2><table class="mk-table"><thead><tr><th>Parish</th><th>Median sale price</th><th>Homes sold</th></tr></thead>'
              f'<tbody>{rows}</tbody></table></section>') if rows else ""
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": title, "datePublished": m["published"],
          "url": url, "author": {"@id": ORG_ID}, "publisher": {"@id": ORG_ID},
          "about": "Greater Baton Rouge housing market", "isBasedOn": m.get("source_url", "")}
    s += ('<main><div class="wrap" style="max-width:880px">'
          '<style>.mk-tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin:28px 0}'
          '.mk-tile{border:1px solid var(--line,#ddd);padding:16px}.mk-n{font-size:14px;color:var(--body)}'
          '.mk-v{font-size:30px;color:var(--ink);margin:6px 0}.mk-c{font-size:14px;color:var(--body)}'
          '.mk-chart{margin:20px 0}.mk-chart img{width:100%;height:auto}.mk-table{width:100%;border-collapse:collapse;margin-top:14px}'
          '.mk-table th,.mk-table td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line,#ddd)}'
          '.mk-src{font-size:13px;color:var(--body);margin-top:28px}</style>'
          f'<section class="block"><span class="eyebrow">Market report · {esc(m["label"])}</span>'
          f'<h1 style="font-size:clamp(34px,5vw,52px);margin-top:12px">Greater Baton Rouge housing market, {esc(m["label"])}</h1>'
          f'<p class="lede" style="margin-top:18px">How {esc(m["label"])} compared with {esc(m["compare_label"])} across {esc(m["area"])}.</p>'
          f'<div class="mk-tiles">{tiles}</div><p style="font-size:18px;line-height:1.7">{esc(m["summary"])}</p>{charts}</section>'
          + parish +
          '<section class="block rule"><h2 style="font-size:28px">What does this mean for your home?</h2>'
          f'<p style="font-size:18px">Call {COMPANY} at <a href="tel:{digits(SITE["office_phone"])}">{OFFICE}</a>, or <a href="{BASE}/agents/">find an agent</a>.</p>'
          f'<p class="mk-src">{esc(m["source"])}'
          + (f' <a href="{esc(m["source_url"])}" rel="noopener" target="_blank">See the GBRAR report</a>.' if m.get("source_url") else "")
          + f' Published by {COMPANY}, {esc(FULL_ADDRESS)}, {OFFICE}.</p>'
          f'<p class="mk-src"><a href="{BASE}/market/">All monthly market reports</a></p></section>'
          f'</div>{ld_script(ld)}</main>\n')
    return s + footer() + tail()


def market_index():
    s = head(f"Baton Rouge Housing Market Reports | {COMPANY}", f"Monthly Greater Baton Rouge housing market reports from {COMPANY}.", f"{BASE}/market/")
    s += header("market")
    items = "".join(f'<li style="margin:10px 0"><a class="arrow" href="{BASE}/market/{m["month"]}/">{esc(m["label"])}</a></li>' for m in MARKET)
    s += ('<main><div class="wrap" style="max-width:720px"><section class="block"><span class="eyebrow">Market reports</span>'
          '<h1 style="font-size:clamp(34px,5vw,52px);margin-top:12px">Greater Baton Rouge housing market</h1>'
          '<p class="lede" style="margin-top:18px">Each month: median price, homes sold, days on market and supply, from public GBRAR data.</p>'
          f'<ul style="list-style:none;padding:0;margin-top:24px;font-size:20px">{items}</ul></section></div></main>\n')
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
    if SITE.get("idx_embed", "").strip():
        L.append(f"- [Search homes for sale]({base}/search/)")
    L.append("")
    return "\n".join(L) + "\n"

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
    write("thanks/index.html", thanks_page())
    write("gaspard-team/index.html", landing_page())
    if MARKET:
        write("market/index.html", market_index())
        for m in MARKET:
            write(f"market/{m['month']}/index.html", market_page(m))
    for t in TEAMS:
        write(f"teams/{t['slug']}/index.html", team_page(t))
    for a in AGENTS:
        write(f"agents/{a['slug']}/index.html", agent_page(a))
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
        paths = ["", "agents/", "about/"] + (["search/"] if SITE.get("idx_embed", "").strip() else []) + ["gaspard-team/"] + ((["market/"] + [f"market/{m['month']}/" for m in MARKET]) if MARKET else []) + [f"teams/{t['slug']}/" for t in TEAMS if t["slug"] != LANDING_TEAM] + [f"agents/{a['slug']}/" for a in AGENTS]
        sm = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        sm += "".join(f"  <url><loc>{base}/{p}</loc></url>\n" for p in paths) + "</urlset>\n"
        open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf-8").write(sm)
        open(os.path.join(OUT, "robots.txt"), "w", encoding="utf-8").write(f"User-agent: *\nAllow: /\nDisallow: /agent-portal/\nSitemap: {base}/sitemap.xml\n")
        open(os.path.join(OUT, "llms.txt"), "w", encoding="utf-8").write(llms_txt(base))
    if PREVIEW:  # artifact entry page: body only
        s = open(os.path.join(OUT, "index.html"), encoding="utf-8").read()
        s = re.sub(r"^<!doctype html>.*?<head>\s*<meta charset=\"utf-8\">\s*<meta name=\"viewport\"[^>]*>\s*", "", s, flags=re.S)
        s = s.replace("</head>\n<body>\n", "").replace("</body>\n</html>\n", "")
        open(os.path.join(OUT, "_artifact_index.html"), "w", encoding="utf-8").write(s)
    print(f"Built {len(AGENTS)} agents, {len(TEAMS)} teams into {OUT}")


if __name__ == "__main__":
    main()
