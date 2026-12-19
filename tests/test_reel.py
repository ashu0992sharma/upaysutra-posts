from datetime import datetime

from postgen import reel
from postgen.reel import ReelWriter, spoken_span, spoken_time


def test_spoken_time_words():
    assert spoken_time(datetime(2026, 11, 5, 7, 53)) == "सुबह सात बजकर तिरपन मिनट"
    assert spoken_time(datetime(2026, 11, 5, 18, 0)) == "शाम छह बजे"


def test_spoken_span_drops_repeated_part_of_day():
    assert spoken_span(datetime(2026, 11, 5, 13, 26), datetime(2026, 11, 5, 14, 48)) == \
        "दोपहर एक बजकर छब्बीस मिनट से दो बजकर अड़तालीस मिनट तक"
    assert spoken_span(datetime(2026, 11, 6, 18, 2), datetime(2026, 11, 6, 19, 57)).endswith("रात सात बजकर सत्तावन मिनट तक")


class _Base:
    def guardrail_problems(self, flat, allowed, extra):
        return []


class _Day:
    festivals, tithis = [], []


def _script(**over):
    s = {"hook": {"say": "आज रमा एकादशी है।", "show": "रमा एकादशी"},
         "meaning": {"say": "माना जाता है कि यह शुभ है।", "show": "शुभ दिन"},
         "upay": {"say": "तुलसी के पास दीपक जलाएँ।", "show": "तुलसी पर दीपक"}}
    s.update(over)
    return s


def test_script_rules():
    w = ReelWriter(_Base())
    assert w.problems(_script(), _Day(), {}) == []
    assert any("digits" in p for p in w.problems(_script(upay={"say": "शाम 6 बजे दीपक जलाएँ।", "show": "दीपक"}), _Day(), {}))
    assert any("follow" in p for p in w.problems(_script(hook={"say": "UpaySutra को फॉलो करें।", "show": "फॉलो"}), _Day(), {}))
    assert any("Devanagari" in p for p in w.problems(_script(meaning={"say": "Very auspicious day", "show": "शुभ"}), _Day(), {}))


def test_pronunciation_map_only_changes_voice_text():
    from postgen.reel import for_voice
    cfg = {"pronounce": {"UpaySutra": "उपाय सूत्र", "रमा एकादशी": "रामा एकादशी"}}
    assert for_voice("आज रमा एकादशी है, UpaySutra को फॉलो करें।", cfg) == "आज रामा एकादशी है, उपाय सूत्र को फॉलो करें।"


def test_panchang_reel_reads_each_rashi_from_the_carousel_slides():
    slides = [{"rashi": "Mesh", "symbol": "♈", "name_hi": "मेष", "band": "Good", "band_hi": "शुभ",
               "text_hi": "आज धैर्य से काम लें, दिन संतुलित रहेगा।"}]
    (ln,) = reel.rashi_lines({"rashifal_slides": slides})
    assert ln.say == "मेष राशि — शुभ। आज धैर्य से काम लें, दिन संतुलित रहेगा।"
    assert ln.show == slides[0]["text_hi"] and ln.rashi == slides[0] and ln.source == "code"
    assert reel.rashi_lines({}) == []


def test_ordinary_day_cover_must_not_be_a_label():
    from postgen.reel import label_cover
    for label in ["बुधवार, गणेश जी का दिन", "शनिवार, शनि देव का दिन", "आज बुधवार है", "बुधवार — गणेश जी", "सूर्य देव का दिन!"]:
        assert label_cover(label, "Wednesday" if "बुध" in label else "Saturday"), label
    for hook in ["गणेश जी का एक आसान उपाय", "क्या आप दूर्वा ऐसे चढ़ाते हैं?", "नए काम से पहले", "श्री सूक्त की सुंदर बात"]:
        assert label_cover(hook, "Wednesday") is None, hook


def test_label_cover_is_rejected_only_on_panchang_days():
    w = ReelWriter(_Base())
    label = _script(hook={"say": "आज गणेश जी का दिन है।", "show": "बुधवार, गणेश जी का दिन"})
    day = _Day()
    day.weekday = "Wednesday"
    assert any("cover" in p for p in w.problems(label, day, {"kind": "panchang"}))
    assert not any("cover" in p for p in w.problems(label, day, {"kind": "occasion"}))


def test_reel_motion_differs_by_slide():
    from postgen.reel import motion
    assert motion(0, 90)[0] == "1+0.16*on/90"              # hook pushes in
    assert motion(1, 90)[1] != motion(2, 90)[1]            # drift vs pull-out


def test_cover_highlight_must_come_from_the_cover_text():
    from postgen.reel import highlight_of
    assert highlight_of("एकादशी को तुलसी क्यों नहीं तोड़ते?", "क्यों") == "क्यों"
    assert highlight_of("गणेश जी का एक आसान उपाय", "लक्ष्मी") == ""           # not in the text: dropped
    assert highlight_of("उपाय", "उपाय") == ""                                    # whole text: nothing to set apart


def test_too_long_script_drops_the_meaning_line_instead_of_losing_the_reel():
    from datetime import date
    from types import SimpleNamespace
    long_meaning = {"say": "माना जाता है " * 40, "show": "शुभ दिन"}
    calls = []

    class Base(_Base):
        settings = {"max_attempts": 3}

        def _call(self, model, facts, feedback, system):
            calls.append(feedback)
            return _script(meaning=long_meaning), {"input_tokens": 1, "output_tokens": 1}

    day = SimpleNamespace(date=date(2026, 12, 17), weekday="Thursday", tithis=[], festivals=[], timings=[])
    lines, _ = ReelWriter(Base()).script(day, {"kind": "occasion", "image_headline": "दुर्गाष्टमी"})
    assert len(calls) == 3                                   # it still asked the model to shorten first
    assert [ln.say for ln in lines[:2]] == ["आज रमा एकादशी है।", "तुलसी के पास दीपक जलाएँ।"]
    assert all("माना जाता है" not in ln.say for ln in lines)


def _rashi_slides():
    return [{"rashi": r, "symbol": "", "name_hi": hi, "band": "good", "band_hi": "शुभ", "text_hi": f"{hi} का दिन अच्छा।"}
            for r, hi in (("Kark", "कर्क"), ("Kanya", "कन्या"), ("Meen", "मीन"))]


def test_panchang_reel_opens_on_the_rashis_and_goes_straight_to_them():
    from datetime import date
    from types import SimpleNamespace
    day = SimpleNamespace(date=date(2026, 12, 21), weekday="Monday", tithis=[], festivals=[], timings=[])
    lines = ReelWriter(_Base())._assemble(_script(), day, {"kind": "panchang", "rashifal_slides": _rashi_slides()},
                                          ("hook", "meaning", "upay"))
    hook = lines[0]
    assert [r["hi"] for r in hook.cover_rashis] == ["कर्क", "कन्या", "मीन"]
    assert [r["en"] for r in hook.cover_rashis] == ["Cancer", "Virgo", "Pisces"]   # names people know in English
    assert hook.say.startswith("कर्क, कन्या और मीन राशि वालों") and hook.source == "code"
    assert [ln.rashi["name_hi"] for ln in lines[1:4]] == ["कर्क", "कन्या", "मीन"]   # the promise comes first
    assert lines[4].say == "तुलसी के पास दीपक जलाएँ।" and len(lines) == 6        # no meaning, no timing


def test_only_kyun_reels_may_promise_a_why_on_the_cover():
    w = ReelWriter(_Base())
    why = _script(hook={"say": "लक्ष्मी जी कमल पर क्यों बैठती हैं?", "show": "लक्ष्मी जी कमल पर क्यों?"})
    assert any("क्यों" in p for p in w.problems(why, _Day(), {"kind": "occasion"}))
    day = _Day()
    day.weekday = "Friday"
    label = _script(hook={"say": "आज लक्ष्मी जी का दिन है।", "show": "शुक्रवार, लक्ष्मी जी का दिन"})
    # On rashi days code writes the hook, so the model's unused hook can't sink the reel.
    assert w.problems(label, day, {"kind": "panchang", "rashifal_slides": _rashi_slides()}) == []
