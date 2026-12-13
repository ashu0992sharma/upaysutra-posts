# UpaySutra social posts: project context

The shared brief for anyone working on this project: Claude Code, Claude Cowork, a
claude.ai Project, or a person. It records **what we decided and why**. The code is
the source of truth for *how*.

**Keeping it current:** when a discussion settles something, add a dated line to the
[Decision log](#decision-log) and update the section it changes. Discussing in another
tool? Ask it to write the decision as one log line (date · what · why) and add it
here (Cowork can edit this file directly), or paste it into Claude Code.

Last updated: 2026-12-13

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
- Order: hook → meaning → timing → (Panchang days: 3 rashis) → upay → follow CTA.
- Ordinary reels run ~15–23 s. Panchang reels with rashis run ~45 s (v3 reads ~20% faster than v2).
- Words the voice mispronounces go in `settings.yaml` → `reels.pronounce`.
- **Variety (from 6 Dec):** ordinary-day reels take a weekly theme per weekday
  (`occasions.yaml` → `themes_hi`), rotate the hook style, see the last 4 same-weekday reels
  and must not reuse their opening; stock phrases in `reels.overused` are rejected. The spoken
  timing alternates Rahu Kaal / Abhijit. Before this, every Saturday reel opened the same way.
- **Distinct looks and hook covers (from 13 Dec).** The grid was mostly one golden mandala and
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
- **Planned switch to Sarvam AI** (`bulbul:v4-flash`, speaker `anand_hi_documentary`) once the paid
  ElevenLabs plan ends (4 Jan 2027); the Sat 9 Jan build is the first that must use it. Picked in a side-by-side test (samples in
  `output/_data/reel_samples/sarvam/`); about ₹35/month vs ~₹510.

**App links**
- Instagram captions say "(link in bio)". The bio has the get-app and Play Store links.
- Facebook captions carry the Play Store link with a referrer tag.
- Where a typeable link is needed: `upaysutra.com/get-app` (`/app` doesn't exist).
- Facebook stories use the get-app page because Facebook rejects Play Store links there.

## Experiments running

- **Reels test, 5–19 Nov 2026: reels won.** Started because reach was ~8–10 people, all followers.
  IG grid on 7 Dec: festival/vrat-day morning reels 1,270–1,520 views (Kalashtami 1 Dec reached
  1,271 before any boost); ordinary weekday-deity reel 171, Utpanna Ekadashi 385; "Kal ka din"
  image feed posts 7–32. Owner's own on-camera reels do best (16.6K boosted, 1,522, 240).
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
- [ ] **Top up Gemini prepaid credits** (AI Studio → project billing). Every image generation has failed
      with 402 since at least 6 Dec, so no new backgrounds were made and posts fell back to reused/mandala
      images. The new per-series looks (13 Dec) need ~40 new images (~$2 plus review) before they appear.
- [ ] After ~3 weeks of the new looks and covers (early Jan), compare ordinary-day and Kyun reel views
      with the 13 Dec baseline (label covers ~170, Kyun 144–154, hook covers 760–1,250).
- [ ] Review the 16 "Kyun?" points and 12 rashi traits in `config/evening_reels.yaml`.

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
- 2026-12-07 · Boost baseline ₹1.4 per follower; spend boosts on reels that already perform, preferably on-camera · 138 follows for ₹188 and the boosted reel grew to 16.6K
- 2026-12-13 · Each reel series gets its own background look and a coloured series badge on the cover; ordinary-day label covers rejected; stronger motion with text animating in · the grid was one mandala; label covers got ~170 views vs 760–1,250 for hook covers on the same background
