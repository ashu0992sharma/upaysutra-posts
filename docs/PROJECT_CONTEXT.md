# UpaySutra social posts: project context

The shared brief for anyone working on this project: Claude Code, Claude Cowork, a
claude.ai Project, or a person. It records **what we decided and why**. The code is
the source of truth for *how*.

**Keeping it current:** when a discussion settles something, add a dated line to the
[Decision log](#decision-log) and update the section it changes. Discussing in another
tool? Ask it to write the decision as one log line (date · what · why) and add it
here (Cowork can edit this file directly), or paste it into Claude Code.
The claude.ai UpaySutra project can also edit this file through the Claude desktop app
(folder `~/Documents/projects/UpaySutra-social-app`).

Last updated: 2026-12-19

---

## What this is

`postgen` builds and publishes daily Instagram and Facebook posts for **UpaySutra**,
a Hindu astrology app (Play Store id `com.astro.upaysutra`). The goal is page growth
that leads to app installs: followers should find each post useful enough to follow
the page.

Owner: Ashutosh Sharma. Repo: `ashu0992sharma/upaysutra-posts` (private).

## How it runs (fully automated)

| When (IST) | What |
|---|---|
| Saturday 4:00 PM | GitHub Actions builds next Monday–Sunday: captions, images, reels, schedule. Summary email. |
| Daily 6:00 AM | Morning post (a **reel**; the carousel is the fallback if no reel was built) |
| Daily 6:15 AM | Morning story |
| Mon / Wed / Fri 8:00 PM | Evening **reel** ("Kyun?" or "Rashi swabhav"); a festival prep reel 2 days before big festivals. No 8 PM feed post on other days |
| Daily 8:15 PM | Evening story: "Kal ka din" (preview of tomorrow) |
| Daily 8:30 PM | Preview email of tomorrow's posts |

- **Veto mode:** posts go out unless paused. To stop one, run the **pause** workflow
  with a post id (`2026-11-12_post_am`), a date, or `all`. Plan: switch to `auto` mode
  (no preview emails) after the trial.
- A Cloudflare cron starts the publisher at 6:00, 6:15, 6:30 AM and 8:00, 8:15, 8:30 PM IST
  (the :30 runs retry failures); GitHub's own schedule adds a 7:00 AM / 9:00 PM fallback.
  It never posts more than 2 hours late, and skips a slot if something is already posted
  around that time: a story only if there's already a story, a feed post only if there's a feed post
  (so a reel you schedule by hand doesn't block our story).
- **Catch-up:** to send a post that's over 2 hours late, run the publish workflow with its
  post id in the "item" box (e.g. `2026-11-22_story_pm`).
- The weekly build skips anything already built (captions, images, reels). Use the
  workflow's "Regenerate" box or `--force` to rebuild.
- Stack: GitHub Actions; Cloudflare R2 (private state bucket + public media bucket);
  Meta Graph API; Gmail SMTP for alerts. Setup steps: [AUTOMATION_SETUP.md](AUTOMATION_SETUP.md).

## Hard rules (accuracy)

- **Dates, tithis and timings never come from the AI.**
  - Festival and vrat dates: hand-curated from drikpanchang.com (New Delhi) in
    `config/calendar/<year>.yaml`.
  - Daily timings (tithi, nakshatra, yoga, sunrise/sunset, Rahu Kaal, Abhijit): computed
    offline by the `kalagana` library, which matches Drik to within ~3 minutes.
  - kalagana's own festival rules were rejected: 23 of ~130 checks against Drik 2026 were wrong.
- Festival muhurat and moonrise times are curated from Drik in the calendar file. If a
  major festival has none, the build email flags it and the post goes out without them.
- The AI only *phrases* things: hooks, meaning, upay wording, rashifal sentences
  (from computed transits). Guardrails reject invented facts, fear, certain
  predictions, health or money promises.
- Times show to the minute and should match Drik. Never write "कल/kal" for
  after-midnight times; use "देर रात" / "अगली सुबह".
- Check every generated background at full size: image models get iconography wrong
  (duplicate rashis on zodiac wheels, wrong chakras). An automatic Claude vision check
  rejects blockers.

## Content

**Morning (6 AM)**
- Festival days: festival post with its upay and timings.
- Ordinary days: "Aaj ka Panchang" plus **3 rashis' rashifal**.
- Posted as a reel (see below). The carousel version is the fallback: 1 panchang, 2–4
  rashis, 5 app slide.

**Evening (8 PM feed):** a reel that isn't tied to a date, so it keeps reaching people for weeks
(and is the natural boost candidate). Defined in `config/evening_reels.yaml`:
- Mon / Wed / Fri only (gaps keep voice costs down), alternating **Kyun?** (why we follow a
  practice; 16 curated topics) and **Rashi swabhav** (traits of one rashi; never predictions).
- **Festival prep reel** 2 days before every priority-1 festival and every Ekadashi; it takes that
  day's slot. The festival date is spoken by code; it points to the festival-morning post.
- The AI only phrases the curated point for each topic. Add or edit topics in that file.

**Evening story (8:15 PM):** "Kal ka din", a preview of tomorrow. Festival eves use the
festival's look; otherwise tomorrow's weekday deity. It was the 8 PM feed post until 6 Dec;
as a feed post it got almost no views (stale after midnight, not shown to non-followers).

**Stories:** key timings plus an app link. IG link stickers can't be added by the API,
so stories say "link in bio".

**Captions:** what people act on comes first, before "See more": hook → upay → timings
→ significance. The app is mentioned in 1 of 3 posts; Panchang days use the rashifal
CTA instead.

**Rashifal**
- 3 rashis per Panchang day. Readings come from kalagana gochara (transits from the
  Moon sign); the AI turns them into plain guidance.
- At most one graha is named, with no lucky colours or numbers.
- Rotation: all 12 rashis every 4 Panchang days. Each cycle is shuffled, so the groups
  change and no rashi appears two days running.
- CTA: other rashis' rashifal and astrologers are on the app. The app shows each user
  their own rashi, so the post doesn't list all 12. The user rejected a 12-rashi grid
  and a "baaki 9" count as too much.

**Reels**
- Built from the day's post: one slide per spoken line, with a Hindi voiceover by
  ElevenLabs, voice "Shivank S" (calm male), model Eleven v3.
- Order on festival days: hook → meaning → timing → upay → follow CTA (~15–23 s).
- **Panchang days (from 21 Dec):** the cover names the day's 3 rashis big, in Hindi with the English name
  under each (Scorpio, Gemini…; many Hindi speakers know their rashi only in English), then
  "आज आपका दिन कैसा रहेगा?". Order: rashi hook → 3 rashis → upay → CTA (~30 s, was ~45 s). The hook is
  written by code; meaning and timing stay in the caption and story.
- Only Kyun? reels may put "क्यों?" on the cover; morning covers that promise a why are rejected.
- Words the voice mispronounces go in `settings.yaml` → `reels.pronounce`.
- **Variety (from 6 Dec):** ordinary-day reels take a weekly theme per weekday
  (`occasions.yaml` → `themes_hi`), rotate the hook style, see the last 4 same-weekday reels
  and must not reuse their opening; stock phrases in `reels.overused` are rejected. The spoken
  timing alternates Rahu Kaal / Abhijit. Before this, every Saturday reel opened the same way.
- **Distinct looks and hook covers (from 13 Dec).** (Panchang covers changed again on 19 Dec, see above.) The grid was mostly one golden mandala and
  label covers ("बुधवार, गणेश जी का दिन": ~170 views) while hook covers on the same background got
  760–1,250. Now:
  - Each series has its own background library and colour mood: ordinary days use a daylight look
    per weekday (`day-*`), Kyun? shows the actual object close up (`kyun-<id>`), Rashi swabhav its
    tattva (`tattva-*`). Subjects in `subjects.yaml`, looks in `style.yaml` → `tag_looks`. The
    mandala (`cosmic`) is only the last fallback; an empty new library first falls back to the deity's images.
  - The hook slide is the cover: it carries a coloured series badge (Panchang days list the day's
    3 rashis, like the owner's साढ़ेसाती reel). Ordinary-day covers that are just a label are rejected;
    Kyun covers must be a question, Rashi covers must name the rashi.
  - Motion: the background pushes in hard on the hook, then alternates pull-out and drift; each line
    rises and fades in with the voice. The hook text is visible from the first frame.
  - **Text style mix** (`settings.yaml` → `reels.themes`): **light** (cream card, maroon text, bright
    image) for ordinary-day Panchang and Kyun; **tint** (band in the series colour) for Rashi swabhav;
    **dark** (navy band) for festival and prep reels. The ordinary-day 6:15 story uses the light card too.
    Light-series images (`day-*`, `kyun-*`) no longer need a dark lower 40% (`style.yaml` → `light_tags`).
  - The cover's 1–2 key words are drawn in an accent colour (`cover_highlight`, must be part of the text).
    Facebook reels now get our cover as the thumbnail (best effort; Instagram already did).
- **Planned switch to Sarvam AI** (`bulbul:v4-flash`, speaker `anand_hi_documentary`) once the paid
  ElevenLabs plan ends (4 Jan 2027); the Sat 9 Jan build is the first that must use it. Picked in a side-by-side test (samples in
  `output/_data/reel_samples/sarvam/`); about ₹35/month vs ~₹510.

**App links**
- Instagram captions say "(link in bio)". The bio has the get-app and Play Store links.
- Facebook captions carry the Play Store link with a referrer tag.
- Where a typeable link is needed: `upaysutra.com/get-app` (`/app` doesn't exist).
- Facebook stories use the get-app page because Facebook rejects Play Store links there.

## Business context and marketing strategy

From the claude.ai "UpaySutra" project (owner + Claude acting as CMO). Use this to judge
any content or growth change, not just the code.

**The business**
- UpaySutra connects users with verified astrologers by live chat or call. Astrologers are paid
  per consultation, and UpaySutra keeps **50%** of consultation spend. Wallet recharge runs on Razorpay.
- Android only, India only. Audience: **Hindi-speaking North India** (Rajasthan, MP, UP, Bihar),
  mostly men 25–44 in boost delivery. Facebook and WhatsApp matter as much as Instagram.
- First-consultation offer: **₹21 for 3 minutes** (since late Oct 2026; the earlier ₹1 first minute
  brought users who left after a minute and never came back).
- **Never mention prices or offers in organic posts.** Instagram flagged the ₹21 offer as possibly
  misleading. Prices go only in paid ads.
- Two co-founders, both with day jobs. An LLP registration is in progress.

**Budget and priorities**
- Marketing budget is tight: about ₹30k/month in total. A Meta App Promotion campaign (installs)
  has run at ~₹500/day since 11 Oct 2026 and can't go higher.
- Priority (Nov–Dec 2026): **page reach and followers first, installs second.**
- Page boosts are separate from the install campaign. Baseline: ~₹1.4 per follower (see Experiments).

**9 Dec 2026 review (CMO self-rating 4/10)**
- The problem: daily reel reach is stuck **below ~2k**, and followers grow **only when boosted**.
  The automation and accuracy are solid; the growth strategy was the weak part.
- Diagnosis: panchang and rashifal are commodity content every astrology page posts, so few people
  share them. Reels were one template. There was no weekly feedback loop, and boosts went to whatever
  came next rather than proven winners.

**Hard constraint: no real human faces (9 Dec)**
- Astrologers **can't appear on camera**: most are tied to Astrotalk, Astrosage or Panditji. The
  founders won't appear either ("out of question for now").
- So the human feel has to come from voice, hands-only footage and real user questions, and reach has
  to come from formats people share and comment on.
- **Exception that works: HeyGen AI-avatar reels** (made by hand by the owner). They are the
  best performers so far (16.6K boosted), so keep making them and favour them for boosts.
  Guardrails: the avatar is the UpaySutra presenter, never claimed to be a real or named
  astrologer, and makes no personal predictions. Turn on Meta's "AI info" label when posting
  realistic AI video.

**Content mix v2 direction (13 Dec)**
The existing setup already covers part of this: the 6 Dec evening reels (Kyun?, Rashi swabhav,
festival prep), "Kal ka din" moved to stories, and the 13 Dec looks and hook covers. What's still to add:
1. **Share and tag CTAs.** End evergreen reels with "jis dost ki ye rashi hai use bhejo / tag karo"
   in place of a plain follow CTA. Shares and saves drive reach to non-followers.
2. **New evergreen formats.** Same rule for all: curated YAML, and the AI only phrases.
   - **Rashi Jodi** (compatibility of 2 rashis, from classical element and lord relations). A carousel
     needs no voice, so it can fill a Tue or Thu 8 PM slot without voice cost.
   - **Ye galti mat karna / Myth vs Fact**: common do's and don'ts. This can extend `Kyun?`.
   - **Weekday upay** (e.g. Hanuman on Tue, Shani on Sat) as 8–12 s reels.
   - **Comment-bait**, 6–10 s: "apni rashi / janam ka din comment karo". Then a **Comment Answers**
     reel a few days later (phase 2: Graph API pulls comments, Claude drafts, the owner approves).
   - **Aapne Poocha** (weekly): one real, anonymised app question with consent. Unique content
     competitors can't copy. Depends on someone supplying a question each week (open item).
3. **Length.** Share formats run 7–15 s with the hook on screen from frame 0, ≤6 words. Nothing
   over ~35–45 s. If watch time drops, cut the Panchang "meaning" line.
4. **Weekly per-format scorecard** in the Saturday build email, pulled from Graph API Insights per post:
   reach, non-follower reach %, shares, saves, comments, average watch time, 3 s hold, follows.
5. **Boost rule:** boost only the week's top post by shares + saves (evergreen first). Never boost on schedule.
6. **Kill rule:** after 3 weeks, drop the weakest format or series and give its slot to the best one.
- The owner confirmed (13 Dec) that the curated content so far is fine. **No separate astrologer
  review step is needed** for new curated lists; keep the same care as `evening_reels.yaml`.
- Planned alongside, not code: try a few paid micro-creators (Hindi astrology/spiritual,
  10–50k followers, ~₹1–3k per reel, IG collab posts). Their faces, our brand.

## Experiments running

- **Reels test, 5–19 Nov 2026: reels won.** Started because reach was ~8–10 people, all followers.
  IG grid on 7 Dec: festival/vrat-day morning reels 1,270–1,520 views (Kalashtami 1 Dec reached
  1,271 before any boost); ordinary weekday-deity reel 171, Utpanna Ekadashi 385; "Kal ka din"
  image feed posts 7–32. Owner's hand-made **HeyGen AI-avatar reels** do best (16.6K boosted, 1,522, 240).
  Still to check: watch time on ~45 s Panchang reels vs. shorter ones; if people drop off,
  cut the "meaning" line on Panchang days.
- **Ordinary-day reels are the weak spot** (~170 views vs ~1,300 on festival days). Give the weekly
  themes and varied openings (from 6 Dec) 2–3 weeks; if still low, try the rashifal as the hook.
- **Paid boost, from ~5 Dec 2026.** Owner's hand-made calendar reel, Instagram "profile visits" goal,
  ₹180/day for 5 days, Hindi-belt states. After 2 days: ₹188 spent, 3,614 viewers, 138 follows
  (**~₹1.4 per follower**; judge on follows, not profile visits: most followed from the reel itself),
  41% 3-second plays, 242 reactions, 37 shares. Placements: Reels 3,097, Feed 703, Stories 7.
  Delivery went to men 25–44 (~¾ male) in Rajasthan, MP, UP, Bihar. The reel reached 16.6K in all,
  so the boost seeded organic spread. **13 Dec: ~2,100 followers** after boosting a few more reels
  (planned in the claude.ai UpaySutra project; per-boost numbers not recorded here yet). Use these as the baseline for the next boost (try an
  evergreen evening reel; try Rajasthan/MP/UP only). Don't edit a boost while it runs.
- **Evening reels, from 7 Dec 2026.** Compare their reach and non-follower share with the morning
  reels after ~3 weeks; drop or swap the weaker series.
- **Posting volume:** 1–2 feed posts + 2 stories a day (was 2 + 2 until 6 Dec). Measure for 3–4 weeks in Insights
  before adding a third feed post (more feed posts can thin reach; stories are the
  cheaper extra touchpoint).

## Open items

- [ ] **Make the repo private again on/after 1 Dec 2026.** It was made public on 22 Nov to
      unblock Actions: the free 2,000 minutes ran out ~20 Nov, and GitHub can't charge the
      Indian card for extra (RBI rules; no self-serve mandate on this account). Nothing posted
      21–22 Nov; 22 Nov–6 Dec were built locally and are in R2. Check December's minutes in
      Billing → Usage stay under 2,000 with the new schedule.
- [ ] Change the Cloudflare cron to the new publish times (see How it runs).

- [ ] Drik muhurat times for **Bhai Dooj (11 Nov 2026)**. Missing, so the post goes out without them.
- [ ] Facebook 6:15 AM story was skipped on 5 Nov as a false duplicate (our own reel). Stories now
      only check against stories (7 Dec), which should fix it; close after a week with no such skip.
- [ ] `config/calendar/2027.yaml` must exist before any post after 31 Dec 2026, then run
      `python -m postgen check-calendar --year 2027`. Uncovered dates stop the build on purpose.
- [ ] Switch `automation.mode` from `veto` to `auto` once the trial is trusted.
- [ ] **After the boost ends (~10 Dec):** for a week, check unfollows, whether organic reach of the
      6 AM reels rises, and Play Console installs via the bio link during the boost dates.
- [ ] **Switch reel voice to Sarvam before the Sat 9 Jan 2027 build.** ElevenLabs Starter ends 4 Jan
      (cancel early under Subscription → Billing; it stays active until then; the 2 Jan build still uses it).
      Needs code + `SARVAM_API_KEY` Actions secret. Licensing settled 7 Dec: Sarvam support pointed to
      their commercial-licensing page, which covers Text-to-Speech API audio generated on our account
      with credits used (free credits included); rights are perpetual for exported audio. Generate final
      reels on our own account, not from test samples. A weekly Monday reminder is set in the Claude desktop app.

- [ ] **Update the GitHub secret `ANTHROPIC_API_KEY`** (the old key was disabled; on 6 Dec it still
      showed 30 Oct). The 5 Dec build made 0 posts because of it; 7–13 Dec was built locally.
- [ ] After ~3 weeks of the new looks and covers (early Jan), compare ordinary-day and Kyun reel views
      with the 13 Dec baseline (label covers ~170, Kyun 144–154, hook covers 760–1,250) and the 14–19 Dec
      week (Panchang riddle covers 46–1,148, median ~210; Rashi वृषभ 155 vs मेष 1,249 during the boost).
- [ ] Check in the IG app (Settings → Account status) whether the 18 Dec 6 AM reel (46 views) was marked
      not eligible for recommendations.
- [ ] Add the Insights permission to the Meta token so reels can be judged on watch time and
      non-follower reach, not view counts from screenshots.
- [ ] Review the 16 "Kyun?" points and 12 rashi traits in `config/evening_reels.yaml`.
- [ ] **Content mix v2** (see Business context and marketing strategy): add share/tag CTAs, then
      the weekly Insights scorecard in the Saturday email, then the new formats (Rashi Jodi carousel,
      weekday upay, comment-bait). Comment Answers and Aapne Poocha come in phase 2.
- [ ] Aapne Poocha: confirm who supplies 1 anonymised app question a week (with user consent).
- [ ] Record per-boost numbers (spend, viewers, follows, ₹/follower) here after each boost.

## Costs and services

- Claude Sonnet: captions, reel scripts, image review.
- Gemini image models: backgrounds, paid per image; there's no free tier. Backgrounds are cached
  and reused on a 4-week rotation.
- ElevenLabs: Starter plan ($6/month, 30k credits) from Dec 2026, after the free trial; to be dropped for Sarvam (see Reels). Reels use
  ~12–15k characters a month for morning reels (Panchang reels ~2× the others), plus ~4k for
  the 3 evening reels a week. Free (10k, non-commercial) is too small.
- Sarvam AI (planned): pay as you go, ₹2 per 1,000 characters for Bulbul v4 Flash, no monthly fee, ₹100 free signup credit.
- Cloudflare R2: free tier. GitHub Actions: free tier, 2,000 min/month on a private repo; paid
  overage isn't possible with the Indian card, so the account is blocked when it runs out.

## Decision log

- 2026-10-24 · Build `postgen` in milestones and review output before moving on · catch accuracy and visual issues early
- 2026-10-24 · Festival dates from a hand-curated Drik calendar, timings from kalagana · kalagana's festival rules were wrong 23 of ~130 times
- 2026-10-24 · Panchang days carry 3 rotating rashis plus an app CTA · drive installs while staying grounded
- 2026-10-25 · Day folders directly in `output/<date>_<Dow>/`; working files in `output/_data/` · the user couldn't find nested folders
- 2026-10-25 · IG "link in bio", FB caption link, minimal app slide pointing to upaysutra.com/get-app · nothing on an image is clickable
- 2026-10-27 · 2 posts + 2 stories a day (6 AM, 8 PM "Kal ka din") · grow without thinning feed reach
- 2026-10-29 · Fully automated: GitHub Actions + R2 + Meta API, veto mode with 8:30 PM preview email · the user no longer reviews or schedules by hand
- 2026-11-04 · 6 AM slot becomes a voiced reel (Shivank S); test until ~19 Nov · reach was ~10 followers only; reels reach non-followers
- 2026-11-07 · Rashis shuffled each cycle instead of fixed groups of three · the same groups kept repeating
- 2026-11-07 · Panchang reels read the 3 rashis inside the reel · otherwise rashifal vanished from the feed on reel days
- 2026-11-07 · Weekly build skips anything already built; `--force` rebuilds · a second build shouldn't spend API credits again
- 2026-11-07 · This file is the shared context across Claude Code, Cowork and claude.ai · discussions happen in several tools
- 2026-11-22 · Repo public until 1 Dec · free minutes ran out and GitHub can't auto-charge an Indian card; history checked for secrets first
- 2026-11-22 · Publish workflow takes an optional post id that skips the 2 h late limit · manual catch-up after the Actions billing block
- 2026-11-22 · Publisher runs only at slot times (6 runs + 2 fallbacks a day) instead of every 5 min · ~50 mostly idle runs a day used ~1,000 Actions minutes by 20 Nov
- 2026-12-06 · Reel voice model eleven_multilingual_v2 → eleven_v3; ElevenLabs Starter plan · v3 sounded more human in a side-by-side test; ~12–15k chars/month doesn't fit the free 10k
- 2026-12-06 · Reel voice to move from ElevenLabs to Sarvam Bulbul v4 Flash (`anand_hi_documentary`) after the paid ElevenLabs plan ends (4 Jan 2027) · about 1/15 the cost; owner preferred it among 5 Sarvam voices; already paid for December
- 2026-12-06 · "Kal ka din" becomes story-only; 8 PM feed gets evening reels (Kyun? / Rashi swabhav on Mon-Wed-Fri, festival prep 2 days ahead) · Kal ka din posts got no views; dated content isn't shown to non-followers; gaps keep voice costs down
- 2026-12-06 · Morning reels rotate weekly themes and reject openings/phrases used in the last 4 weeks · every Saturday reel opened the same way
- 2026-12-06 · build-week fails the run and emails "NOTHING WILL POST" when a day has no posts · the 5 Dec build made 0 posts (dead API key) and still showed green
- 2026-12-07 · Duplicate check compares stories with stories and feed posts with feed posts · a monthly reel scheduled by hand at 6 AM made the 6:15 story skip on both platforms
- 2026-12-07 · Sarvam audio is fine for commercial reels · support's reply points to their commercial-licensing page: TTS API output generated on our account with credits used carries a perpetual production license
- 2026-12-07 · Reels test closed: reels stay the feed format · festival-day reels reach ~1,300 vs ~10 for carousels; Kal ka din images got 7–32
- 2026-12-07 · Boost baseline ₹1.4 per follower; spend boosts on reels that already perform, preferably the HeyGen avatar reels · 138 follows for ₹188 and the boosted reel grew to 16.6K
- 2026-12-09 · CMO review: reach stuck below ~2k/reel and followers only grow on boosts; shift from commodity panchang toward shareable, comment-driven evergreen formats with a weekly per-format scorecard · automation is solid, growth strategy was the gap
- 2026-12-09 · No real human faces (astrologers or founders) · astrologers are tied to Astrotalk/Astrosage/Panditji; founders won't appear
- 2026-12-13 · Each reel series gets its own background look and a coloured series badge on the cover; ordinary-day label covers rejected; stronger motion with text animating in · the grid was one mandala; label covers got ~170 views vs 760–1,250 for hook covers on the same background
- 2026-12-13 · Content mix v2 direction agreed: share/tag CTAs, Rashi Jodi, weekday upay, comment-bait + answers, Aapne Poocha, 7–15 s share formats, boost only weekly winners, kill the weakest format after 3 weeks · shares, saves and comments are what reach non-followers
- 2026-12-13 · No separate astrologer review for curated lists · owner says the curated content so far is fine
- 2026-12-13 · HeyGen AI-avatar reels stay in the mix and are the first choice for boosts (presenter, not a claimed astrologer; AI label on) · they are the best performers so far (16.6K boosted); "faceless" means no real human faces
- 2026-12-13 · No prices or offers in organic posts · Instagram flagged the ₹21 offer as possibly misleading
- 2026-12-13 · Gemini credits topped up; they had run out (402 since at least 6 Dec), so no new backgrounds were made and posts reused old images · part of why the grid looked repetitive
- 2026-12-13 · Reel text styles mixed: light cream card for Panchang and Kyun, series-colour tint for Rashi, dark for festivals; cover key words highlighted; our cover also set on Facebook reels; week of 14 Dec rebuilt so it starts at once · the navy band made every reel look like night and the grid repeated
- 2026-12-13 · A morning reel script that is only too long drops its "meaning" line instead of falling back to the carousel · the 17 Dec Masik Durgashtami reel was lost at 209/180 characters after 3 tries
- 2026-12-19 · Panchang reel covers name the 3 rashis in Hindi + English and go straight to them (no meaning or timing; ~30 s); "क्यों?" covers only on Kyun? reels · 14–19 Dec riddle covers got 46–1,148 (median ~210) once the boost ended; covers naming the viewer did best (मेष 1,249, साढ़ेसाती 1,525); the 46-view "लक्ष्मी जी कमल पर क्यों?" promised an answer the reel didn't give
