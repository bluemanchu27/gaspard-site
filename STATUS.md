# Gaspard Site: Status

Read every Monday by Scott's HQ project. Newest entry goes at the top under "Latest".

## Latest (Dec 5, 2026)
- Changed:
  - Added the approved team ranking credential to Scott's bio and The Gaspard Team page
  - Gave every page a descriptive title and search description (behind the scenes, no visible change)
  - Removed "since 1979" from search descriptions and used the full brokerage name, to match approved wording
  - Created this STATUS.md so HQ can track the site
- Next: confirm form notifications reach admin@, then start the separate TheGaspardTeam.com build (homepage design direction from Scott)
- Needs Scott:
  - Pick a homepage direction for TheGaspardTeam.com (Heritage had some appeal; none chosen yet)
  - One phone number for the team everywhere: 225-337-4663 or 225-480-9100
  - Flexmls IDX embed code once the ROAM account is ready
  - Confirm monthly costs (see Costs below)
- Risks: Agent portal is switched off (login didn't work on the Netlify Personal plan), so agent forms aren't online yet. Nothing else broken.

## Overview

### What this is and who uses it
- The Gaspard & Co Real Estate company website: home page, all 18 agents, the two team pages, About, and The Gaspard Team ad landing page
- Used by buyers and sellers checking out the company or an agent, and by people clicking Scott's Adwerx ad
- TheGaspardTeam.com currently forwards (GoDaddy, permanent) to the Gaspard Team page on this site, since Agent Image was cancelled Dec 1, 2026
- The new standalone TheGaspardTeam.com is planned but not started; the plan is in the Claude project ("gaspard-team-website-plan.md")

### Where it lives
- Live: https://gaspardandcorealestate.com (team ad page: /gaspard-team/)
- Code: GitHub, bluemanchu27/gaspard-site (public repo)
- Hosting: Netlify, project "gaspard-co-real-estate"; updates go live about a minute after a change is saved
- Content: plain files in this repo (agents, reviews, company info); editable by Claude or by Scott in Pages CMS
- Form leads: stored in Netlify Forms (not in GitHub)
- No database and no client records stored on the site

### Built and working today
- Home, Agents A–Z, each agent's page, two team pages, About, Thanks page
- Gaspard Team ad landing page: 4 reviews, "400+ reviews" line, home value and contact forms, call/text buttons
- Contact and home value forms (Netlify Forms)
- Search and AI visibility: sitemap, robots.txt, structured data for the company, agents, team and FAQ, descriptive page titles
- Google Analytics on every public page
- Pages CMS so Scott can edit bios, reviews and company info without code

### In progress
- Home search (IDX): page exists, shows "coming soon" until the Flexmls/ROAM embed code is added
- Agent bios and reviews still being filled in for some agents

### Known issues
- Agent portal (/agent-portal/) is off: password protection only works on Netlify's paid Pro plan
- Team phone number differs between Google Business Profile and the plan (needs one choice)
- llms.txt (plain summary for AI tools) not added yet; robots.txt doesn't name AI bots one by one yet

### Plan ahead
- Next 30 days:
  - Confirm form emails reach admin@gaspardandcorealestate.com
  - Add llms.txt and name AI crawlers in robots.txt
  - Pick the TheGaspardTeam.com homepage direction and start that build
  - Add IDX once ROAM provides the code
- Longer term:
  - Launch TheGaspardTeam.com: Track Record page, Sell/Buy pages, reviews as text, FAQs, guides (Flood, Magnet Schools, St. George)
  - Area pages (publish once 10 are done; Baton Rouge first)
  - Monthly market updates posted as pages
  - Match name, phone and website on Google, Zillow, Realtor.com and other directories
  - Recount team homes sold once past team agents' MLS records are pulled
  - Possibly landing pages for each agent

### Decisions to keep
- Brokerage name always "Gaspard & Co Real Estate"; team name always "The Gaspard Team"
- Dates: company founded 2026, team named 2012, roots 1979. Never "since 1979" on the company or in headlines; tagline is "Rooted in Baton Rouge real estate since 1979"
- Team number: "3,000+ homes sold" (each buyer or seller client counts once), with footnote
- Scott's own number: "2,000+ homes sold", his bio only, never beside the team number
- Reviews: "400+ five-star reviews on Zillow and Google" (as of Nov 2026); switch to 450+ everywhere at once
- Real reviews only, word for word, with the client's permission
- No forced sign-in anywhere; site open to Google and AI tools
- Past team agents and Scott's veteran status stay off the site
- Scott directs the design; Claude doesn't pitch design directions unasked

### Costs
- Netlify: Personal plan, shared with the tracker and CRM sites (monthly amount: Scott to confirm)
- GoDaddy: domains TheGaspardTeam.com and gaspardandcorealestate.com (yearly renewals; amounts to confirm)
- GitHub, Pages CMS, Google Analytics: free
- Agent Image: cancelled Dec 1, 2026
- Flexmls IDX: cost unknown until set up

### Client data, privacy and compliance
- Contact and home value forms collect names, phones, emails and addresses; stored in Netlify, emailed to the office
- No privacy policy page yet; needed for the forms and Google Analytics
- Brokerage name, LREC license 995719748 and Equal Housing Opportunity statement are in every footer
- Every number on the site needs a source and date (REALTOR Code of Ethics, Article 12)
- Agent portal logins are kept only in Netlify settings, never in GitHub; blank forms only, no signed agreements
- IDX will need ROAM MLS disclaimers when added
