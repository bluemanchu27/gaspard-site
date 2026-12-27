# Gaspard & Co Real Estate website

The website for Gaspard & Co Real Estate, hosted on Netlify at gaspardandcorealestate.com.

## How to update the site

**Easiest: ask Claude.** Send the new bio, review or change in chat. Claude edits the files here and the live site updates on its own.

**Yourself: Pages CMS.** Go to [app.pagescms.org](https://app.pagescms.org), sign in with GitHub, and open `gaspard-site`. You'll see:

- **Agents**: one form per agent. Add a bio (blank line between paragraphs), add reviews word for word, add links to Zillow or Google reviews, change a phone or email, or tick "Hide this agent."
- **Teams**: team names, group photos and captions.
- **Gaspard Team ad page**: the four reviews, rating line and links on the ad landing page.
- **Company info**: office details, home page wording, which agents show on the home page, and the home search (IDX) code.

Press **Save**. Netlify rebuilds the site in about a minute. Every change is kept in GitHub's history, so anything can be undone.

Only use real reviews, word for word, with the client's permission.

## Adding a new agent

In Pages CMS, open **Agents** and choose **Add an entry**. Upload a headshot (black-and-white on a white background matches the rest of the site; Claude can prepare one from any photo). The agent appears on the agents page in alphabetical order by last name.

## Home search (IDX)

When the Flexmls IDX account for ROAM MLS is ready, paste the embed code Flexmls provides into **Company info → Home search (IDX) code**. A "Search" link then appears in the menu and the Search page shows listings.

## Forms

The forms on the Gaspard Team page (contact and home value) use Netlify Forms. Set notifications in Netlify under **Site configuration → Forms → Form notifications** to email admin@gaspardandcorealestate.com.

## Pages

| Address | Page |
| --- | --- |
| `/` | Home |
| `/agents/` | All agents A–Z, then the teams |
| `/agents/first-last/` | Each agent's page |
| `/teams/gaspard-team/`, `/teams/wattam-five-star-team/` | Team pages |
| `/gaspard-team/` | Gaspard Team ad landing page |
| `/about/` | About and contact |
| `/search/` | Home search (coming soon until IDX is added) |
| `/thanks/` | Shown after a form is sent |
| `/agent-portal/` | Agents only: company forms behind a login (not in the menu) |
| `/sell/`, `/buy/` | Café sign QR pages (not in the menu or sitemap). Sign-ups go to the company CRM, not Netlify Forms |
| `/ask/`, `/unsubscribe/` | Opened from the button and footer links in the report emails |
| `/drawing/` | Official rules for the monthly gift card drawing |
| `/refer/` | Agent sign-up page: out-of-town agents join Scott's referral list (not in the menu or sitemap, not indexed). Sign-ups go to the company CRM as Agent Network cards |

## Agent portal (agents only)

`/agent-portal/` lists company forms for agents. Each agent has their own username and password.

- **Logins** are kept only in Netlify (**Site configuration → Environment variables → `AGENT_PORTAL_LOGINS`**), never in GitHub. The value is every login on one line, separated by spaces: `scott:password bill:password …`.
- **Remove an agent:** delete their `name:password` pair from that value, save, then **Deploys → Trigger deploy → Deploy site**. Their login stops working when the deploy finishes.
- **Add a form:** put the file in `portal-files/` and list it in `content/portal.json` (or send it to Claude).
- If the logins variable is missing, the portal is left off the site entirely, so it is never public by accident.
- Blank forms only. Signed agreements and anything with one agent's personal terms stay off the site.

## For developers

`build.py` turns the files in `content/` into the finished site in `dist/`, using only Python's standard library. Netlify runs `python3 build.py` (see `netlify.toml`). `python3 build.py --preview` makes a flat preview with photos built in.

## Keep this repo code-only
This repo is public. Do not add status reports, plans, risks or private notes here. Project status lives in the private repo bluemanchu27/gaspard-status.
