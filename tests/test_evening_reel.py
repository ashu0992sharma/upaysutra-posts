"""8 PM evening reels: which reel on which day, and the script checks."""
from datetime import date, timedelta
from types import SimpleNamespace

from postgen import evening_reel as er

CFG = er.cfg()


def occ(priority=3, kind="aaj-ka-panchang", source="fallback"):
    return SimpleNamespace(priority=priority, kind=kind, source=source, slug=kind, tag="vishnu",
                           name_hi="मोक्षदा एकादशी", name_en="Mokshada Ekadashi")


def test_regular_days_alternate_series_and_walk_each_list():
    epoch = date.fromisoformat(str(CFG["epoch"]))
    days = [epoch + timedelta(days=i) for i in range(28)]
    slots = [(d, er.regular_slot(d, CFG)) for d in days]
    on = [(d, s) for d, s in slots if s]
    assert all(d.strftime("%A") in CFG["weekdays"] for d, _ in on)
    assert len(on) == 12                                     # Mon/Wed/Fri for 4 weeks
    assert [s[0] for _, s in on[:4]] == ["kyun", "rashi", "kyun", "rashi"]
    kyun = [s[1]["id"] for _, s in on if s[0] == "kyun"]
    assert kyun == [t["id"] for t in CFG["kyun"][:6]]        # in order, no repeats
    assert er.regular_slot(epoch + timedelta(days=1), CFG) is None   # Tuesday: no reel


def test_same_day_always_gets_the_same_topic():
    d = date(2027, 3, 3)
    assert er.regular_slot(d) == er.regular_slot(d)


def test_prep_reel_two_days_before_ekadashi_takes_the_slot():
    d = date(2026, 12, 18)                                   # Friday; Mokshada Ekadashi is on the 20th
    p = er.plan(d, lambda t: occ(2, "ekadashi", "calendar:x") if t == date(2026, 12, 20) else occ())
    assert p["series"] == "prep" and p["festival_date"] == "2026-12-20"
    assert er.plan(date(2026, 12, 15), lambda t: occ()) is None            # Tuesday, nothing coming


def test_minor_vrat_gets_no_prep_reel():
    assert not er.prep_target(occ(2, "pradosh", "calendar:x"))
    assert er.prep_target(occ(1, "diwali", "calendar:x"))


def test_spoken_date_is_built_by_code():
    assert er.spoken_date(date(2026, 12, 20)) == "रविवार, बीस दिसंबर"


def test_not_today_words_only_match_whole_words():
    for ok in ["आज्ञा चक्र", "कलश पर नारियल", "कलावा", "विष निकला"]:
        assert not er.NOT_TODAY.search(ok), ok
    for bad in ["आज शनिवार है", "कल एकादशी है", "Aaj ka din"]:
        assert er.NOT_TODAY.search(bad), bad


def test_rashi_caption_footer_has_app_line_and_few_hashtags():
    p = {"series": "rashi", "tag": "cosmic"}
    footer = er.caption_footer(p)
    assert "(link in bio)" in footer and footer.count("#") <= 5
    assert "(link in bio)" not in er.caption_footer({"series": "kyun", "tag": "shiv"})


def test_morning_reel_rejects_overused_phrases_and_repeated_openings(tmp_path):
    import json
    from postgen import reel
    old = tmp_path / "2026-12-05_Sat" / "1_reel_6AM"
    old.mkdir(parents=True)
    (old / "script.json").write_text(json.dumps([
        {"say": "आज शनिवार है, शनि देव को याद करने का दिन।", "source": "llm"},
        {"say": "माना जाता है कि शनि देव न्याय करते हैं।", "source": "llm"},
        {"say": "राहु काल …", "source": "code"}], ensure_ascii=False))
    recent = reel.recent_lines(date(2026, 12, 12), tmp_path)
    assert len(recent) == 2

    class Base:
        def guardrail_problems(self, *a, **k):
            return []
    w = reel.ReelWriter(Base())
    w.recent = recent
    line = lambda t: {"say": t, "show": "छोटा"}
    s = {"hook": line("आज शनिवार है, शनि देव का सुंदर दिन।"), "meaning": line("माना जाता है।"),
         "upay": line("दीपक जलाएँ।")}
    day = SimpleNamespace(festivals=[], tithis=[])
    probs = w.problems(s, day, {"occasion": ""})
    assert any("overused" in p for p in probs) and any("starts like a recent reel" in p for p in probs)


def test_each_series_has_its_own_background_and_keeps_its_hashtag_tag():
    kyun = er.background_for("kyun", CFG["kyun"][0])
    assert kyun == f"kyun-{CFG['kyun'][0]['id']}"
    assert {er.background_for("rashi", r) for r in CFG["rashi"]} == {"tattva-agni", "tattva-prithvi", "tattva-vayu", "tattva-jal"}
    from postgen.backgrounds import build_prompt, subject_for
    for t in CFG["kyun"]:
        subject_for(f"kyun-{t['id']}")                      # every topic has a scene
    prompt = build_prompt("kyun-tilak")
    assert "daylight" in prompt and "indigo" in prompt      # kyun look ("no indigo"), not master_style
    assert "deep indigo and midnight blue" not in prompt


def test_cover_hooks_kyun_question_and_rashi_name():
    w = er.EveningReelWriter(SimpleNamespace(guardrail_problems=lambda *a: []))
    said = lambda show: {"say": "एक बात।", "show": show}
    kyun = {"hook": said("शनि देव और तेल"), "answer": said("कथा"), "closing": said("भाव"), "caption": "Kya aap jaante the?"}
    assert any("question" in p for p in w.problems({"series": "kyun", "q": "q", "point": "p"}, kyun))
    rashi_p = {"series": "rashi", "name_hi": "मेष", "lord_hi": "मंगल", "element_hi": "अग्नि", "traits_hi": []}
    rashi = {"hook": said("ये आपके बारे में है"), "nature": said("स्वभाव"), "traits": said("गुण"), "caption": "Aap?"}
    assert any("मेष" in p for p in w.problems(rashi_p, rashi))
