"""8 PM evening reels: "Kyun?", "Rashi nature" and festival prep (config/evening_reels.yaml).

They replace the "Kal ka din" feed post (now story-only). Content isn't tied to the
posting date, so a reel stays useful for weeks. Same accuracy rules as the morning reel:
the LLM only phrases the curated point; dates and fixed lines are built by code.
"""
import re
from datetime import date, timedelta
from typing import Optional

from pydantic import BaseModel

from postgen import names
from postgen.captions import SHARED_RULES, CaptionError
from postgen.config import load_yaml
from postgen.reel import HINDI_NUM, Line, highlight_of

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
FOLDER = "3_reel_8PM"


def cfg() -> dict:
    return load_yaml("evening_reels")


# ---------------- which reel on which day ----------------

def regular_slot(d: date, c: Optional[dict] = None) -> Optional[tuple[str, dict]]:
    """(series, topic) for a regular reel day, else None. Deterministic: a rebuild picks the same topic."""
    c = c or cfg()
    days = set(c["weekdays"])
    if WEEKDAYS[d.weekday()] not in days:
        return None
    epoch = date.fromisoformat(str(c["epoch"]))
    if d < epoch:
        return None
    n = sum(1 for i in range((d - epoch).days) if WEEKDAYS[(epoch + timedelta(days=i)).weekday()] in days)
    order = c["series_order"]
    series = order[n % len(order)]
    topics = c[series]
    return series, topics[(n // len(order)) % len(topics)]


def prep_target(occasion, c: Optional[dict] = None) -> bool:
    c = c or cfg()
    rule = c["prep_for"]
    return occasion.source != "fallback" and (occasion.priority <= rule["max_priority"]
                                              or occasion.kind in rule.get("also", []))


def plan(d: date, occasion_on) -> Optional[dict]:
    """What the 8 PM reel on d is, or None. occasion_on(date) → Occasion (calendar-based)."""
    c = cfg()
    target = d + timedelta(days=c["prep_days_before"])
    occ = occasion_on(target)
    if prep_target(occ, c):
        return {"series": "prep", "id": f"prep-{occ.slug}", "tag": occ.tag, "festival_date": str(target),
                "name_hi": occ.name_hi, "name_en": occ.name_en, "kind": occ.kind}
    slot = regular_slot(d, c)
    if not slot:
        return None
    series, topic = slot
    return {"series": series, "tag": topic.get("tag", "cosmic"), "bg": background_for(series, topic), **topic}


TATTVA = {"अग्नि": "agni", "पृथ्वी": "prithvi", "वायु": "vayu", "जल": "jal"}


def background_for(series: str, topic: dict) -> str:
    """Each series has its own look: Kyun shows the object itself, Rashi swabhav its tattva.
    (`tag` stays the topic's deity tag, used for hashtags.)"""
    if series == "kyun":
        return f"kyun-{topic['id']}"
    if series == "rashi":
        return f"tattva-{TATTVA[topic['element_hi']]}"
    return topic.get("tag", "cosmic")


def spoken_date(d: date) -> str:
    """2026-12-20 → 'रविवार, बीस दिसंबर' (built by code, never by the LLM)."""
    return f"{names.WEEKDAY_HI[WEEKDAYS[d.weekday()]]}, {HINDI_NUM[d.day]} {names.GREG_MONTH_HI[d.month - 1]}"


# ---------------- script (LLM) ----------------

COMMON = SHARED_RULES + """
You are writing the SPOKEN script for a short Instagram reel, in simple spoken Hindi (Devanagari), like a calm, respectful elder. This reel is NOT about today: never say "आज", "कल", "परसों" or name a date.
Use only the point given in the facts; never add another story, claim, name or fact.
For each line give:
- say: what the voice says. Natural spoken Hindi, short sentences, no English words.
- show: 2–6 word on-screen version of the same line (max 34 characters), Devanagari.
Never mention a time, date, number, "follow", the app or a link: the app adds those itself.
Also give `cover_highlight`: the 1–2 words of the hook's show that should catch the eye first (e.g. "क्यों", the rashi name), copied exactly from it.
Also write `caption`: the Instagram caption in Roman-script Hinglish (the voice from the rules above), 3–5 short lines, ending with a gentle question that invites a comment. No hashtags, no links, no app mention (the app adds those)."""

PROMPTS = {
    "kyun": COMMON + """
Format: "Kyun?" — explaining why we follow a common Hindu practice.
Return:
- hook: the question from the facts, asked naturally so a scrolling viewer wants the answer (max 12 words). Its show is the reel's cover on the profile grid: a short, curious question ending in "?" (e.g. "शनि देव को तेल ही क्यों?").
- answer: the point from the facts, retold simply in 1–2 sentences.
- closing: one warm line on the bhaav (feeling) behind the practice. Not an instruction, not a promise.""",
    "rashi": COMMON + """
Format: "Rashi swabhav" — the nature of one rashi, for people born in it. Traits only: never a prediction, luck, money, health, marriage or career claim.
Return:
- hook: speaks to people of this rashi so they stop scrolling (max 12 words), e.g. "क्या आपकी राशि मेष है? तो ये आपके बारे में है।" Its show is the reel's cover: it must name the rashi and speak to the viewer (e.g. "क्या आप मेष राशि के हैं?").
- nature: the rashi's swami graha and tattva from the facts, in one sentence ("माना जाता है").
- traits: the three traits from the facts, warmly, in one or two sentences.""",
    "prep": COMMON + """
Format: festival prep, posted two days before the festival. The app says the festival's date itself.
Return:
- hook: tells the viewer this festival is coming soon and it's time to prepare (max 12 words). Don't say when.
- meaning: one line on why the day matters (tradition and belief, "माना जाता है").
- prepare: one simple, safe thing to get ready beforehand (e.g. what to keep ready for the puja, or a sankalp). No fasting rules, nothing costly.""",
}

FIELDS = {"kyun": ("hook", "answer", "closing"), "rashi": ("hook", "nature", "traits"),
          "prep": ("hook", "meaning", "prepare")}


class Said(BaseModel):
    say: str
    show: str


class KyunScript(BaseModel):
    cover_highlight: str = ""
    hook: Said
    answer: Said
    closing: Said
    caption: str


class RashiScript(BaseModel):
    cover_highlight: str = ""
    hook: Said
    nature: Said
    traits: Said
    caption: str


class PrepScript(BaseModel):
    cover_highlight: str = ""
    hook: Said
    meaning: Said
    prepare: Said
    caption: str


MODELS = {"kyun": KyunScript, "rashi": RashiScript, "prep": PrepScript}
# Whole words only: आज्ञा, कलश, कलावा and निकला must still pass.
NOT_TODAY = re.compile(r"(?<![ऀ-ॿ])(?:आज|कल|परसों)(?![ऀ-ॿ])|\baaj\b|\bkal\b|\bparson\b", re.IGNORECASE)


class EveningReelWriter:
    def __init__(self, base, budget: int = 330):
        """base: a CaptionWriter (Claude client, guardrails, settings)."""
        self.base = base
        self.budget = budget
        brand = load_yaml("brand")
        self.cta = brand["reel_cta"]

    def facts(self, p: dict) -> dict:
        if p["series"] == "kyun":
            return {"question": p["q"], "point": p["point"]}
        if p["series"] == "rashi":
            return {"rashi": p["name_hi"], "swami_graha": p["lord_hi"], "tattva": p["element_hi"],
                    "traits": p["traits_hi"]}
        return {"festival": p["name_hi"], "festival_en": p["name_en"]}

    def problems(self, p: dict, s: dict) -> list[str]:
        keys = FIELDS[p["series"]]
        flat = {f"{k} {part}": s[k][part] for k in keys for part in ("say", "show")}
        allowed = " ".join(str(v) for v in self.facts(p).values())
        probs = self.base.guardrail_problems({**flat, "caption": s["caption"]}, allowed, [])
        for k, v in flat.items():
            if not re.search(r"[ऀ-ॿ]", v):
                probs.append(f"{k} must be in Devanagari")
            if re.search(r"\d", v):
                probs.append(f"{k}: no digits")
            if re.search(r"फॉलो|follow|ऐप|app|लिंक|link", v, re.IGNORECASE):
                probs.append(f"{k}: don't mention follow/app/link — the app adds the closing line")
            if m := NOT_TODAY.search(v):
                probs.append(f"{k}: contains '{m.group(0)}' — this reel isn't about a particular day")
        if m := NOT_TODAY.search(s["caption"]):
            probs.append(f"caption: contains '{m.group(0)}' — this reel isn't about a particular day")
        if re.search(r"#|http|link|app\b", s["caption"], re.IGNORECASE):
            probs.append("caption: no hashtags, links or app mention — the app adds them")
        cover = s[keys[0]]["show"]
        if p["series"] == "kyun" and "?" not in cover:
            probs.append(f"hook show '{cover}' is the cover: make it a short question ending in '?'")
        if p["series"] == "rashi" and p["name_hi"] not in cover:
            probs.append(f"hook show '{cover}' is the cover: it must name the rashi ({p['name_hi']})")
        for k in keys:
            if len(s[k]["show"]) > 40:
                probs.append(f"{k} show is {len(s[k]['show'])} characters; max 34")
        total = sum(len(s[k]["say"]) for k in keys)
        room = self.budget - len(self.cta["say"]) - (60 if p["series"] == "prep" else 0)
        if total > room:
            probs.append(f"the three lines total {total} characters; keep them under {room}")
        return probs

    def script(self, p: dict) -> tuple[list[Line], str, dict]:
        """(spoken lines, caption body, token usage)."""
        series = p["series"]
        feedback, usage = [], {"input_tokens": 0, "output_tokens": 0}
        for _ in range(self.base.settings.get("max_attempts", 3)):
            data, u = self.base._call(MODELS[series], self.facts(p), feedback, system=PROMPTS[series])
            usage = {k: usage[k] + u[k] for k in usage}
            feedback = self.problems(p, data)
            if feedback:
                continue
            k1, k2, k3 = FIELDS[series]
            rashi = None
            if series == "rashi":
                rashi = {"symbol": p["symbol"], "name_hi": p["name_hi"],
                         "band_hi": f"स्वामी {p['lord_hi']} · {p['element_hi']} तत्व"}
            lines = [Line(data[k1]["say"], data[k1]["show"], "llm",
                          highlight=highlight_of(data[k1]["show"], data.get("cover_highlight", ""))),
                     Line(data[k2]["say"], data[k2]["show"], "llm", rashi),
                     Line(data[k3]["say"], data[k3]["show"], "llm", rashi)]
            if series == "prep":
                fd = date.fromisoformat(p["festival_date"])
                # "यह एकादशी": the hook names the specific festival; the calendar's Hindi name can be generic.
                wd = names.WEEKDAY_HI[WEEKDAYS[fd.weekday()]]
                lines.insert(1, Line(f"यह {p['name_hi']} {spoken_date(fd)} को है।",
                                     f"{fd.day} {names.GREG_MONTH_HI[fd.month - 1]} · {wd}", "code"))
                lines.append(Line("उस दिन सुबह इसी पेज पर उसका उपाय मिलेगा, पेज फॉलो कर लें।",
                                  "उस दिन का उपाय: सुबह इसी पेज पर", "code"))
            else:
                lines.append(Line(self.cta["say"], self.cta["show"], "code"))
            return lines, data["caption"].strip(), usage
        raise CaptionError(f"evening reel '{p['id']}' still invalid: {feedback}")


def caption_footer(p: dict) -> str:
    """Fixed lines the app adds under the LLM caption: follow line, app line (rashi), hashtags."""
    tags = load_yaml("hashtags")
    picks = tags["general"][:2] + tags["by_tag"].get(p["tag"], [])[:2]
    if p["series"] == "rashi":
        picks.append("#Rashifal")
    extra = ["Roz ki aisi jaankari ke liye page follow karein 🙏"]
    if p["series"] == "rashi":
        extra.append("Apni rashi ka rashifal UpaySutra app par dekhein (link in bio)")
    return "\n".join(extra) + "\n\n" + " ".join(dict.fromkeys(picks[:tags.get("max_total", 5)]))
