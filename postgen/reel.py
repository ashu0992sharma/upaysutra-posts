"""Reels: a short vertical video built from the day's post, with a Hindi voiceover.

Each spoken line gets its own slide, so the text on screen follows the voice.
Same accuracy rules as captions: the LLM writes only the devotional lines; any
timing is built by code from Drik/kalagana data and spoken in Hindi words.
"""
import json
import os
import re
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import requests
from pydantic import BaseModel

from postgen import names
from postgen.captions import SHARED_RULES, CaptionError
from postgen.config import load_yaml
from postgen.models import DayFacts, round_min

HINDI_NUM = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ", "दस",
             "ग्यारह", "बारह", "तेरह", "चौदह", "पंद्रह", "सोलह", "सत्रह", "अठारह", "उन्नीस", "बीस",
             "इक्कीस", "बाईस", "तेईस", "चौबीस", "पच्चीस", "छब्बीस", "सत्ताईस", "अट्ठाईस", "उनतीस", "तीस",
             "इकतीस", "बत्तीस", "तैंतीस", "चौंतीस", "पैंतीस", "छत्तीस", "सैंतीस", "अड़तीस", "उनतालीस", "चालीस",
             "इकतालीस", "बयालीस", "तैंतालीस", "चवालीस", "पैंतालीस", "छियालीस", "सैंतालीस", "अड़तालीस", "उनचास",
             "पचास", "इक्यावन", "बावन", "तिरपन", "चौवन", "पचपन", "छप्पन", "सत्तावन", "अट्ठावन", "उनसठ"]


def spoken_time(t: datetime, with_part: bool = True) -> str:
    """7:53 AM → 'सुबह सात बजकर तिरपन मिनट'; 6:00 PM → 'शाम छह बजे' (nearest minute)."""
    t = round_min(t)
    part = names.time_hi(t).split()[0]
    h12 = t.hour % 12 or 12
    clock = f"{HINDI_NUM[h12]} बजे" if t.minute == 0 else f"{HINDI_NUM[h12]} बजकर {HINDI_NUM[t.minute]} मिनट"
    return f"{part} {clock}" if with_part else clock


def spoken_span(a: datetime, b: datetime) -> str:
    same_part = names.time_hi(a).split()[0] == names.time_hi(b).split()[0]
    return f"{spoken_time(a)} से {spoken_time(b, with_part=not same_part)} तक"


@dataclass
class Line:
    say: str          # spoken (Devanagari)
    show: str         # on screen (Devanagari, short)
    source: str       # "llm" | "code"
    rashi: Optional[dict] = None   # rashifal slide this line reads out (Panchang days)
    highlight: str = ""            # hook only: 1–2 words of `show` drawn in the accent colour on the cover
    cover_rashis: Optional[list] = None   # Panchang hook only: the day's rashis drawn big on the cover


def timing_line(day: DayFacts, kind: str) -> Optional[Line]:
    """The one timing worth saying out loud, built by code (never by the LLM)."""
    if kind == "panchang" and day.abhijit_muhurat and day.date.toordinal() % 2 == 0:
        ab = day.abhijit_muhurat                       # alternate with Rahu Kaal so days don't sound alike
        return Line(f"आज अभिजीत मुहूर्त {spoken_span(ab.start, ab.end)} रहेगा, शुभ काम के लिए यह अच्छा समय माना जाता है।",
                    f"अभिजीत मुहूर्त: {names.span_hi(ab.start, ab.end)}", "code")
    if kind == "panchang":
        rk = day.rahu_kaal
        return Line(f"आज राहु काल {spoken_span(rk.start, rk.end)} रहेगा, इस समय कोई शुभ काम शुरू न करें।",
                    f"राहु काल: {names.span_hi(rk.start, rk.end)}", "code")
    if day.timings:
        # Prefer the puja muhurat when a day has several curated timings.
        label, value = next((t for t in day.timings if "Muhurat" in t[0]), day.timings[0])
        parts = [datetime.strptime(v.strip(), "%I:%M %p") for v in value.split("–")]
        label_hi = names.TIMING_LABEL_HI.get(label, label)
        said = spoken_span(*parts) if len(parts) == 2 else spoken_time(parts[0])
        return Line(f"{label_hi} {said} है।", f"{label_hi}: {names.timing_value_hi(value)}", "code")
    return None


def rashi_lines(cap: dict) -> list[Line]:
    """Panchang days: one line per rashi, read from the carousel's checked rashifal slides."""
    return [Line(f"{sl['name_hi']} राशि — {sl['band_hi']}। {sl['text_hi']}", sl["text_hi"], "code", sl)
            for sl in cap.get("rashifal_slides") or []]


def rashi_cover(cap: dict) -> Optional[Line]:
    """Panchang days: the hook names the day's 3 rashis, in Hindi and English, big on the cover.
    Covers that named the viewer (मेष 1,249; साढ़ेसाती 1,525) beat riddles like "लक्ष्मी जी कमल पर क्यों?"
    (46 views, 18 Dec 2026), whose reel then ran 45 s of rashifal instead of the answer."""
    from postgen.rashifal import RASHI_EN, RASHI_HI, RASHI_SYMBOL
    slides = cap.get("rashifal_slides") or []
    if not slides:
        return None
    rs = []
    for sl in slides:
        i = RASHI_HI.index(sl["name_hi"])
        rs.append({"hi": RASHI_HI[i], "en": RASHI_EN[i], "symbol": RASHI_SYMBOL[i]})
    hi = [r["hi"] for r in rs]
    said = ", ".join(hi[:-1]) + " और " + hi[-1] if len(hi) > 1 else hi[0]
    return Line(f"{said} राशि वालों, आज आपका दिन कैसा रहेगा? सुनिए।", "आज आपका दिन कैसा रहेगा?", "code",
                highlight="आपका", cover_rashis=rs)


# ---------------- script (LLM) ----------------

REEL_PROMPT = SHARED_RULES + """
You are writing the SPOKEN script for a 15–25 second Instagram reel, in simple spoken Hindi (Devanagari), like a calm, respectful elder talking to the viewer. Facts describe the day of the post.

Return 3 lines, in order:
1. hook: makes a scrolling viewer stop. Specific to the day; a benefit or a gentle question. Max 12 words. (e.g. "आज रमा एकादशी है — बस ये एक काम ज़रूर करें।" is too pushy; prefer "आज रमा एकादशी है, श्री हरि की कृपा पाने का सुंदर दिन।")
2. meaning: one line on why the day matters (tradition and belief, "माना जाता है").
3. upay: exactly the upay given in the facts (same remedy), as one spoken instruction. If upay_to_use says "Choose", pick one as it asks.

For each line give:
- say: what the voice says. Natural spoken Hindi, short sentences, no English words except names.
- show: 2–6 word on-screen version of the same line (max 34 characters), Devanagari.

hook.show is also the reel's COVER on the profile grid, so it must give a reason to tap:
- Festival or vrat day: start with the observance's name, then why it matters to the viewer (e.g. "आज कालाष्टमी — भय से मुक्ति का दिन").
- Ordinary day: never a label like "बुधवार, गणेश जी का दिन" or "आज शनिवार है". Instead ask the viewer a question, speak to them ("आप", "आपके"), or name one simple thing they'll get (e.g. "गणेश जी का एक आसान उपाय", "दूर्वा चढ़ाते समय ये याद रखें").
- Don't answer it on the cover: leave the viewer wanting the next line.
Also give cover_highlight: the 1–2 words of hook.show that should catch the eye first (the festival name, "उपाय", "क्यों", "आप"), copied exactly from hook.show.

Never mention a time, date, number of minutes, "follow", the app, or a link: the app adds the timing line and the closing line itself."""


HOOK_STYLES = ["a gentle question to the viewer", "a little-known detail about the theme, told simply",
               "the feeling (bhaav) behind the theme", "a short paraphrase of what tradition says about the theme"]


def recent_lines(d: date, output_dir: Path, weeks: int = 4) -> list[str]:
    """Hook and meaning lines of the last few same-weekday reels, so the LLM can avoid them."""
    seen = []
    for w in range(1, weeks + 1):
        prev = d.toordinal() - 7 * w
        for f in output_dir.glob(f"{date.fromordinal(prev)}_*/1_reel_6AM/script.json"):
            seen += [ln["say"] for ln in json.loads(f.read_text(encoding="utf-8")) if ln.get("source") == "llm"][:2]
    return seen


def _opening(text: str, n: int = 4) -> str:
    return " ".join(re.sub(r"[^\wऀ-ॿ ]", " ", text).split()[:n])


LABEL_END = re.compile(r"(?:का|की)\s+(?:दिन|वार)\s*[।!.🙏]*\s*$")


def label_cover(show: str, weekday: str) -> Optional[str]:
    """Why an ordinary-day cover is just a label ('बुधवार, गणेश जी का दिन'), or None if it's a hook.
    Label covers got ~170 views vs ~760–1,150 for themed hooks (Dec 2026 grid)."""
    text = show.strip()
    if LABEL_END.search(text):
        return "is a label ending in 'का दिन'"
    wd = names.WEEKDAY_HI[weekday]
    if re.match(rf"^(?:आज\s+)?{wd}\s*[,،—–-]", text) or re.fullmatch(rf"(?:आज\s+)?{wd}(?:\s+है)?\s*[।!]?", text):
        return f"just names the weekday ({wd})"
    return None


class ReelLine(BaseModel):
    say: str
    show: str


class ReelScript(BaseModel):
    hook: ReelLine
    meaning: ReelLine
    upay: ReelLine
    cover_highlight: str = ""


def highlight_of(show: str, word: str) -> str:
    """The cover highlight if it really is part of the cover text (else none: never invent text)."""
    word = (word or "").strip()
    return word if word and word in show and len(word) < len(show) else ""


@dataclass
class Reel:
    lines: list[Line]
    video: Optional[Path] = None
    cover: Optional[Path] = None
    seconds: float = 0.0
    usage: dict = field(default_factory=dict)


class ReelWriter:
    def __init__(self, base):
        """base: a CaptionWriter (reuses its Claude client, guardrails and settings)."""
        self.base = base
        self.cfg = load_yaml("settings")["reels"]
        self.cta = load_yaml("brand")["reel_cta"]
        self.recent: list[str] = []

    def facts(self, day: DayFacts, cap: dict) -> dict:
        upay = cap.get("upay_hi") or (cap.get("llm") or {}).get("upay") or ""
        f = {"weekday": names.WEEKDAY_HI[day.weekday],
             "tithis": [names.tithi_hi(t.name) for t in day.tithis],
             "observances": day.festivals,
             "upay_to_use": upay}
        if cap["kind"] == "panchang":
            deity = load_yaml("occasions")["weekdays"][day.weekday]["deity_hi"]
            themes = load_yaml("occasions")["weekdays"][day.weekday].get("themes_hi") or [deity]
            theme = themes[(day.date.toordinal() // 7) % len(themes)]
            f.update(occasion="आज का पंचांग (ordinary day)", weekday_deity=deity, theme=theme,
                     note=f"No festival today: build the hook and meaning around this week's theme ({theme}) "
                          "for the weekday deity, not around the weekday in general.")
            if not upay:                               # no fixed upay: one tied to this week's theme
                f["upay_to_use"] = (f"Choose ONE simple, safe home upay connected to '{theme}' for {deity} "
                                    "(e.g. a diya, a short well-known mantra, offering water or flowers, a small daan). "
                                    "Not just 'light a diya while remembering' — make it specific to the theme.")
        else:
            f.update(occasion=cap["image_headline"])
        f["hook_style"] = HOOK_STYLES[day.date.toordinal() % len(HOOK_STYLES)]
        if self.recent:
            f["already_said_recently"] = self.recent
            f["variety"] = "Don't reuse the wording, opening or idea of already_said_recently."
        return f

    def problems(self, s: dict, day: DayFacts, cap: dict) -> list[str]:
        flat = {f"{k} {p}": s[k][p] for k in ("hook", "meaning", "upay") for p in ("say", "show")}
        allowed = " ".join([cap.get("occasion", ""), *day.festivals, *(t.name for t in day.tithis)])
        probs = self.base.guardrail_problems(flat, allowed, [])
        for k, v in flat.items():
            if not re.search(r"[ऀ-ॿ]", v):
                probs.append(f"{k} must be in Devanagari")
            if re.search(r"\d", v):
                probs.append(f"{k}: no digits — the app adds all numbers and timings")
            if re.search(r"फॉलो|follow|ऐप|app|लिंक|link", v, re.IGNORECASE):
                probs.append(f"{k}: don't mention follow/app/link — the app adds the closing line")
        for k in ("hook", "meaning", "upay"):
            if len(s[k]["show"]) > 40:
                probs.append(f"{k} show is {len(s[k]['show'])} characters; max 34")
        for k in ("hook", "meaning", "upay"):
            for phrase in self.cfg.get("overused", []):
                if phrase in s[k]["say"]:
                    probs.append(f"{k}: '{phrase}' is overused in past reels; say it differently")
        if cap.get("kind") != "panchang" and "क्यों" in s["hook"]["show"]:
            probs.append("hook show asks 'क्यों?': only Kyun? reels may promise a 'why'; this reel is about the day, "
                         "so start with the observance's name and why it matters to the viewer")
        rashi_day = cap.get("kind") == "panchang" and cap.get("rashifal_slides")   # code writes that hook
        if cap.get("kind") == "panchang" and not rashi_day and (why := label_cover(s["hook"]["show"], day.weekday)):
            probs.append(f"hook show '{s['hook']['show']}' {why}; it is the cover, so ask the viewer something "
                         "or name the one useful thing they'll get")
        hook_open = _opening(s["hook"]["say"])
        if not rashi_day and any(_opening(r) == hook_open for r in self.recent):
            probs.append(f"hook starts like a recent reel ('{hook_open}…'); open differently")
        total = sum(len(s[k]["say"]) for k in ("hook", "meaning", "upay"))
        budget = self.cfg["max_script_chars"] - 140          # room for the timing + closing lines
        if total > budget:
            probs.append(f"the three lines total {total} characters; keep them under {budget}")
        return probs

    def script(self, day: DayFacts, cap: dict, recent: Optional[list[str]] = None) -> tuple[list[Line], dict]:
        self.recent = recent or []
        facts = self.facts(day, cap)
        feedback, usage, data = [], {"input_tokens": 0, "output_tokens": 0}, None
        for _ in range(self.base.settings.get("max_attempts", 3)):
            data, u = self.base._call(ReelScript, facts, feedback, system=REEL_PROMPT)
            usage = {k: usage[k] + u[k] for k in usage}
            feedback = self.problems(data, day, cap)
            if not feedback:
                return self._assemble(data, day, cap, ("hook", "meaning", "upay")), usage
        # Only too long? Drop the "meaning" line rather than lose the reel (17 Dec 2026 went to the
        # carousel at 209/180 characters). Hook and upay carry the post; content mix v2 cuts meaning anyway.
        budget = self.cfg["max_script_chars"] - 140
        if data and all(p.startswith("the three lines total") for p in feedback) \
                and len(data["hook"]["say"]) + len(data["upay"]["say"]) <= budget:
            return self._assemble(data, day, cap, ("hook", "upay")), usage
        raise CaptionError(f"reel script for {day.date} still invalid: {feedback}")

    def _assemble(self, data: dict, day: DayFacts, cap: dict, keys: tuple) -> list[Line]:
        """Festival days: hook, [meaning], timing, upay, CTA.
        Panchang days: rashi hook, 3 rashis, upay, CTA (~30 s; the cover promises the rashifal, so
        it comes straight after; meaning and timing stay in the caption and story)."""
        cover = rashi_cover(cap) if cap["kind"] == "panchang" else None
        if cover:
            return [cover, *rashi_lines(cap), Line(data["upay"]["say"], data["upay"]["show"], "llm"),
                    Line(self.cta["say"], self.cta["show"], "code")]
        kind = "panchang" if cap["kind"] == "panchang" else "occasion"
        lines = [Line(data[k]["say"], data[k]["show"], "llm") for k in keys]
        lines[0].highlight = highlight_of(data["hook"]["show"], data.get("cover_highlight", ""))
        t = timing_line(day, kind)
        if t:
            lines.insert(len(keys) - 1, t)                   # just before the upay
        lines[-1:-1] = rashi_lines(cap)
        lines.append(Line(self.cta["say"], self.cta["show"], "code"))
        return lines


# ---------------- voice (ElevenLabs) ----------------

def for_voice(text: str, cfg: dict) -> str:
    for word, said in (cfg.get("pronounce") or {}).items():
        text = text.replace(word, said)
    return text


def tts(text: str, out: Path, cfg: dict) -> Path:
    text = for_voice(text, cfg)
    key = os.getenv("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY is not set")
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{cfg['voice_id']}?output_format=mp3_44100_128",
        headers={"xi-api-key": key, "Content-Type": "application/json"}, timeout=120,
        json={"text": text, "model_id": cfg["tts_model"], "voice_settings": cfg["voice_settings"]})
    if not r.ok:
        raise RuntimeError(f"ElevenLabs {r.status_code}: {r.text[:200]}")
    out.write_bytes(r.content)
    return out


# ---------------- video (ffmpeg) ----------------

def ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def media_seconds(path: Path) -> float:
    err = subprocess.run([ffmpeg(), "-i", str(path)], capture_output=True, text=True).stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    if not m:
        raise RuntimeError(f"can't read duration of {path}")
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def motion(i: int, n: int) -> tuple[str, str, str]:
    """zoompan z/x/y for slide i over n frames. The hook pushes in hard (the first second decides
    whether a viewer stays); later slides alternate a gentle pull-out and a sideways drift."""
    centre_x, centre_y = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if i == 0:
        return f"1+0.16*on/{n}", centre_x, centre_y
    if i % 2:
        return "1.10", f"(iw-iw/zoom)*(0.15+0.7*on/{n})", centre_y
    return f"1.12-0.10*on/{n}", centre_x, centre_y


def segment(layers: tuple, audio: Path, seconds: float, out: Path, fps: int = 30, index: int = 1):
    """One slide. layers = (background, chrome, text) PNGs: the background moves (see motion), the
    logo stays put, and the line rises and fades in as the voice starts. Its spoken line underneath."""
    bg, chrome, text = layers
    n = max(1, round(seconds * fps))
    z, x, y = motion(index, n)
    hook = index == 0
    # The hook is fully visible from frame one (it's what the feed shows first) and only settles
    # into place; later lines fade and rise in as the voice starts.
    t0, td, rise = (0.0, 0.3, 24) if hook else (0.08, 0.35, 60)
    rise_y = f"if(lt(t,{t0}),{rise},if(lt(t,{t0 + td}),{rise}*(1-(t-{t0})/{td}),0))"
    fade_in = "" if hook else "fade=t=in:st=0:d=0.2,"               # no black first frame on the hook
    graph = (f"[0:v]scale=2160:3840,zoompan=z='{z}':x='{x}':y='{y}':d={n}:s=1080x1920:fps={fps},setsar=1[bg];"
             f"[2:v]format=rgba{'' if hook else f',fade=t=in:st={t0}:d={td}:alpha=1'}[tx];"
             f"[bg][1:v]overlay=0:0[b2];"
             f"[b2][tx]overlay=x=0:y='{rise_y}':eval=frame,"
             f"{fade_in}fade=t=out:st={max(0, seconds - 0.3):.2f}:d=0.3,format=yuv420p[v];"
             f"[3:a]apad,atrim=0:{seconds:.3f},aresample=44100[a]")
    still = ["-loop", "1", "-framerate", str(fps), "-t", f"{seconds:.3f}", "-i"]
    cmd = [ffmpeg(), "-y", "-loglevel", "error", "-i", str(bg), *still, str(chrome), *still, str(text),
           "-i", str(audio), "-filter_complex", graph,
           "-map", "[v]", "-map", "[a]", "-t", f"{seconds:.3f}", "-r", str(fps),
           "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-g", str(fps * 2),   # IG: keyframe every 2–5 s
           "-c:a", "aac", "-b:a", "128k", "-ar", "48000", str(out)]
    subprocess.run(cmd, check=True)


def concat(segments: list[Path], out: Path):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        for s in segments:
            f.write(f"file '{s}'\n")
        listing = f.name
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", listing,
                    "-c", "copy", "-movflags", "+faststart", str(out)], check=True)
