"""Unattended publishing: timing, idempotency, pauses, staleness, Meta API calls."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from postgen import automation, notify
from postgen import meta as meta_mod

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def env(tmp_path, monkeypatch):
    out, state = tmp_path / "output", tmp_path / "state"
    monkeypatch.setattr(automation, "OUTPUT_DIR", out)
    monkeypatch.setattr(automation, "MANIFEST", state / "manifest.json")
    monkeypatch.setattr(automation, "LEDGER", state / "published.json")
    monkeypatch.setattr(automation, "PAUSES", state / "pauses.json")
    real_cfg = automation.cfg()
    monkeypatch.setattr(automation, "cfg", lambda: {**real_cfg, "pm_post": "kal_ka_din"})   # legacy 8 PM image
    alerts = []
    monkeypatch.setattr(notify, "alert", lambda p, d="": alerts.append((p, d)))
    day = out / "2026-11-02_Mon"
    for sub, files in {"1_post_6AM": ["1_panchang.png", "2_mesh.png", "3_app.png"], "2_story_6AM": ["story.png"],
                       "3_post_8PM": ["1_kal-ka-din.png"], "4_story_8PM": ["story.png"]}.items():
        (day / sub).mkdir(parents=True)
        for f in files:
            Image.new("RGB", (10, 10)).save(day / sub / f)
        if "post" in sub:
            (day / sub / "caption_instagram.txt").write_text("IG caption (link in bio)")
            (day / sub / "caption_facebook.txt").write_text("FB caption https://play.google.com/x")
    from datetime import date
    automation.update_manifest([date(2026, 11, 2)])
    return alerts


class FakeMeta:
    def __init__(self, fail=(), existing=()):
        self.calls, self.fail, self.existing = [], set(fail), list(existing)

    def recent_posts(self, platform, around, window_min=60, exclude=(), stories=False):
        # existing: (platform, id) for a feed post, (platform, id, "story") for a story
        return [e[1] for e in self.existing if e[0] == platform and e[1] not in exclude
                and (len(e) > 2 and e[2] == "story") == stories]

    def __getattr__(self, name):
        def call(*a):
            if name in self.fail:
                raise meta_mod.MetaError(f"{name} boom")
            self.calls.append((name, a))
            return f"{name}-id"
        return call


def at(h, m):
    return datetime(2026, 11, 2, h, m, tzinfo=IST)


def test_manifest_from_folders(env):
    items = {i["id"]: i for i in automation._load(automation.MANIFEST, [])}
    assert set(items) == {"2026-11-02_post_am", "2026-11-02_story_am", "2026-11-02_post_pm", "2026-11-02_story_pm"}
    assert items["2026-11-02_post_am"]["kind"] == "carousel" and items["2026-11-02_post_am"]["publish_at"].startswith("2026-11-02T06:00")
    assert items["2026-11-02_story_am"]["kind"] == "story" and items["2026-11-02_post_pm"]["kind"] == "image"
    assert [f.split("/")[-1] for f in items["2026-11-02_post_am"]["files"]] == ["1_panchang.png", "2_mesh.png", "3_app.png"]


def test_publishes_only_due_posts_once_with_platform_captions(env):
    m = FakeMeta()
    automation.publish_due(now=at(5, 59), client=m)
    assert m.calls == []                                       # nothing due yet
    r = automation.publish_due(now=at(6, 3), client=m)
    assert [c[0] for c in m.calls] == ["ig_carousel", "fb_carousel"]
    assert m.calls[0][1][1] == "IG caption (link in bio)" and "play.google.com" in m.calls[1][1][1]
    assert len(m.calls[0][1][0]) == 3                           # 3 slides in order
    automation.publish_due(now=at(6, 20), client=m)             # story now due; post not repeated
    assert [c[0] for c in m.calls] == ["ig_carousel", "fb_carousel", "ig_story", "fb_story"]
    assert len(r["published"]) == 2


def test_failed_platform_retried_alone_and_alerted(env):
    alerts = env
    m = FakeMeta(fail={"fb_carousel"})
    r = automation.publish_due(now=at(6, 1), client=m)
    assert r["failed"] and alerts and [c[0] for c in m.calls] == ["ig_carousel"]
    m.fail.clear()
    automation.publish_due(now=at(6, 10), client=m)
    assert [c[0] for c in m.calls] == ["ig_carousel", "fb_carousel"]   # Instagram not posted twice


def test_paused_day_is_not_published(env):
    automation.set_pause("2026-11-02")
    m = FakeMeta()
    r = automation.publish_due(now=at(20, 30), client=m)
    assert m.calls == [] and any("paused" in s for s in r["skipped"])
    automation.set_pause("2026-11-02", pause=False)
    automation.publish_due(now=at(20, 31), client=m)
    assert {c[0] for c in m.calls} == {"ig_image", "fb_image", "ig_story", "fb_story"}  # 6 AM ones are stale by now


def test_stale_posts_never_go_out(env):
    alerts = env
    m = FakeMeta()
    r = automation.publish_due(now=at(9, 0), client=m)          # 6 AM post is 3 h late
    assert m.calls == [] and any("late" in s for s in r["skipped"]) and alerts


def test_item_catch_up_ignores_late_limit_only_for_that_post(env):
    m = FakeMeta()
    automation.publish_due(now=at(9, 0), client=m)              # marks the 6 AM ones stale
    automation.publish_due(now=at(9, 5), client=m, only="2026-11-02_story_am")
    assert {c[0] for c in m.calls} == {"ig_story", "fb_story"}


class FakeHTTP:
    """Records Graph API requests and returns canned ids."""

    def __init__(self):
        self.reqs, self.n = [], 0

    def request(self, method, url, data=None, params=None, headers=None, timeout=None):
        self.reqs.append((method, url.split("/v25.0/")[1], data or params))
        self.n += 1
        if (params or {}).get("fields") == "status_code":
            body = {"status_code": "FINISHED"}
        elif (params or {}).get("fields") == "access_token":
            body = {"access_token": "PAGE_TOKEN"}
        else:
            body = {"id": f"id{self.n}"}
        return type("R", (), {"status_code": 200, "content": b"x", "json": lambda self_: body})()


@pytest.fixture
def client(monkeypatch):
    for k, v in {"META_ACCESS_TOKEN": "T", "META_PAGE_ID": "PAGE", "META_IG_USER_ID": "IG"}.items():
        monkeypatch.setenv(k, v)
    http = FakeHTTP()
    return meta_mod.MetaClient(session=http, sleep=lambda s: None), http


def test_instagram_carousel_flow(client):
    c, http = client
    c.ig_carousel(["https://m/1.jpg", "https://m/2.jpg"], "cap")
    posts = [(p, d) for m, p, d in http.reqs if m == "POST"]
    assert posts[0] == ("IG/media", {"image_url": "https://m/1.jpg", "is_carousel_item": "true"})
    assert posts[2][0] == "IG/media" and posts[2][1]["media_type"] == "CAROUSEL" and posts[2][1]["caption"] == "cap"
    assert posts[2][1]["children"].count(",") == 1 and posts[-1][0] == "IG/media_publish"


def test_instagram_story_and_facebook_story(client):
    c, http = client
    c.ig_story("https://m/s.jpg")
    assert ("POST", "IG/media", {"image_url": "https://m/s.jpg", "media_type": "STORIES"}) in http.reqs
    c.fb_story("https://m/s.jpg")
    assert any(p == "PAGE/photo_stories" for m, p, d in http.reqs)
    assert ("GET", "PAGE", {"fields": "access_token"}) in http.reqs     # page token derived from system token


def test_duplicate_check_reads_the_right_edges(client, monkeypatch):
    c, http = client
    around = datetime(2026, 12, 7, 6, 15, tzinfo=IST)
    rows = {"IG/stories": [{"id": "s1", "timestamp": "2026-12-07T00:40:00+0000"}],
            "PAGE/stories": [{"post_id": "PAGE_9", "creation_time": str(int(around.timestamp()) - 600)}],
            "PAGE/posts": [], "PAGE/scheduled_posts": [{"id": "PAGE_7", "scheduled_publish_time": int(around.timestamp())}],
            "IG/media": [{"id": "r1", "timestamp": "2026-12-07T00:31:00+0000"}]}
    orig = c._req
    monkeypatch.setattr(c, "_req", lambda m, p, t, **k: {"data": rows[p]} if p in rows else orig(m, p, t, **k))
    assert c.recent_posts("instagram", around, stories=True) == ["s1"]
    assert c.recent_posts("instagram", around) == ["r1"]
    assert c.recent_posts("facebook", around, stories=True) == ["PAGE_9"]
    assert c.recent_posts("facebook", around) == ["PAGE_7"]          # unix scheduled time no longer crashes


def test_missing_credentials_fail_clearly(monkeypatch):
    monkeypatch.delenv("META_ACCESS_TOKEN", raising=False)
    with pytest.raises(meta_mod.MetaError, match="META_ACCESS_TOKEN"):
        meta_mod.MetaClient()


def test_dry_run_trial_remembers_without_touching_real_ledger(env):
    automation.publish_due(now=at(6, 1), dry_run=True)
    r = automation.publish_due(now=at(6, 20), dry_run=True)
    assert r["published"] == ["2026-11-02_story_am → instagram", "2026-11-02_story_am → facebook"]
    assert not automation.LEDGER.exists()


def test_email_failure_never_crashes_the_run(monkeypatch, capsys):
    import smtplib
    monkeypatch.setenv("ALERT_EMAIL_TO", "a@b.c")
    monkeypatch.setenv("SMTP_USER", "a@b.c")
    monkeypatch.setenv("SMTP_PASSWORD", "x")

    class Broken:
        def __init__(self, *a, **k):
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

    monkeypatch.setattr(notify.smtplib, "SMTP_SSL", Broken)
    notify.send("test", "body")          # must not raise
    assert "email not sent" in capsys.readouterr().out


def test_slot_skipped_when_something_already_posted(env):
    m = FakeMeta(existing=[("instagram", "17900000001")])
    r = automation.publish_due(now=at(6, 3), client=m)
    assert [c[0] for c in m.calls] == ["fb_carousel"]              # Instagram left alone
    assert any("already posted" in s and "17900000001" in s for s in r["skipped"])
    automation.publish_due(now=at(6, 20), client=m)                 # never retried later
    assert [c[0] for c in m.calls].count("ig_carousel") == 0


def test_scheduled_feed_reel_does_not_block_the_story(env):
    """Regression (7 Dec): a reel scheduled by hand at 6 AM made the 6:15 story skip on both platforms."""
    m = FakeMeta(existing=[("instagram", "manual-reel"), ("facebook", "PAGE_manual-reel")])
    r = automation.publish_due(now=at(6, 20), client=m)
    assert "ig_story" in [c[0] for c in m.calls] and "fb_story" in [c[0] for c in m.calls]
    assert not any("story_am" in s for s in r["skipped"])


def test_story_already_up_still_blocks_the_story(env):
    m = FakeMeta(existing=[("instagram", "manual-story", "story")])
    r = automation.publish_due(now=at(6, 20), client=m)
    assert "ig_story" not in [c[0] for c in m.calls] and "fb_story" in [c[0] for c in m.calls]
    assert any("story_am → instagram" in s and "manual-story" in s for s in r["skipped"])


def test_own_earlier_post_does_not_block_the_next_slot(env):
    """Regression: the 6:00 carousel published at 6:48 must not make the 6:15 story look like a duplicate."""
    m = FakeMeta()
    automation.publish_due(now=at(6, 50), client=m)            # carousel + story both due in one run
    assert [c[0] for c in m.calls] == ["ig_carousel", "fb_carousel", "ig_story", "fb_story"]
    r = automation.publish_due(now=at(6, 51), client=m)
    assert not any("already posted" in s for s in r["skipped"])


def test_light_sync_keeps_schedule_and_nearby_days_only():
    from datetime import date
    from postgen.storage import light_keep
    today = date(2026, 10, 31)
    assert light_keep("state/state/manifest.json", today)
    assert light_keep("state/state/published.json", today)
    assert light_keep("state/output/2026-10-31_Sat/1_post_6AM/1_panchang.png", today)
    assert light_keep("state/output/2026-11-02_Mon/1_post_6AM/1_panchang.png", today)
    assert not light_keep("state/output/2026-11-10_Tue/1_post_6AM/1_panchang.png", today)
    assert not light_keep("state/backgrounds/cosmic/x.png", today)
    assert not light_keep("state/output/_data/2026-10-26/captions.json", today)


def _add_reel(env_out):
    reel = env_out / "2026-11-02_Mon" / "1_reel_6AM"
    reel.mkdir()
    (reel / "reel.mp4").write_bytes(b"mp4")
    Image.new("RGB", (10, 10)).save(reel / "cover.png")
    (reel / "caption_instagram.txt").write_text("IG reel caption")
    (reel / "caption_facebook.txt").write_text("FB reel caption")
    from datetime import date
    automation.update_manifest([date(2026, 11, 2)])


def test_6am_reel_replaces_carousel_when_built(env):
    _add_reel(automation.OUTPUT_DIR)
    items = {i["id"]: i for i in automation._load(automation.MANIFEST, [])}
    am = items["2026-11-02_post_am"]
    assert am["kind"] == "reel" and am["files"][0].endswith("reel.mp4") and am["files"][1].endswith("cover.png")
    m = FakeMeta()
    automation.publish_due(now=at(6, 2), client=m)
    assert [c[0] for c in m.calls] == ["ig_reel", "fb_reel"]
    assert m.calls[0][1][1] == "IG reel caption" and m.calls[0][1][2].endswith("cover.png")


def test_carousel_is_the_fallback_without_a_reel(env):
    items = {i["id"]: i for i in automation._load(automation.MANIFEST, [])}
    assert items["2026-11-02_post_am"]["kind"] == "carousel"


def test_instagram_reel_container(client):
    c, http = client
    c.ig_reel("https://m/r.mp4", "cap", "https://m/c.jpg")
    assert ("POST", "IG/media", {"media_type": "REELS", "video_url": "https://m/r.mp4", "caption": "cap",
                                 "share_to_feed": "true", "cover_url": "https://m/c.jpg"}) in http.reqs


def test_facebook_reel_three_phase_upload(monkeypatch):
    for k, v in {"META_ACCESS_TOKEN": "T", "META_PAGE_ID": "PAGE", "META_IG_USER_ID": "IG"}.items():
        monkeypatch.setenv(k, v)
    reqs = []

    class HTTP:
        def request(self, method, url, data=None, params=None, headers=None, timeout=None):
            reqs.append((url, data or params, headers))
            if "rupload" in url:
                body = {"success": True}
            elif (params or {}).get("fields") == "access_token":
                body = {"access_token": "PT"}
            elif (data or {}).get("upload_phase") == "start":
                body = {"video_id": "V1"}
            else:
                body = {"success": True}
            return type("R", (), {"status_code": 200, "content": b"x", "json": lambda s: body})()

    c = meta_mod.MetaClient(session=HTTP(), sleep=lambda s: None)
    assert c.fb_reel("https://m/r.mp4", "desc") == "V1"
    up = next(r for r in reqs if "rupload" in r[0])
    assert up[0].endswith("/v25.0/V1") and up[2]["file_url"] == "https://m/r.mp4"
    assert reqs[-1][1] == {"upload_phase": "finish", "video_id": "V1", "video_state": "PUBLISHED", "description": "desc"}


def test_pm_reel_mode_posts_the_evening_reel_or_nothing(env, monkeypatch, tmp_path):
    from datetime import date
    real_cfg = automation.cfg()
    monkeypatch.setattr(automation, "cfg", lambda: {**real_cfg, "pm_post": "reel"})
    automation.update_manifest([date(2026, 11, 2)])
    ids = {i["id"] for i in automation._load(automation.MANIFEST, [])}
    assert "2026-11-02_post_pm" not in ids and "2026-11-02_story_pm" in ids    # Kal ka din is story-only
    reel = tmp_path / "output" / "2026-11-02_Mon" / "3_reel_8PM"
    reel.mkdir()
    (reel / "reel.mp4").write_bytes(b"x")
    Image.new("RGB", (10, 10)).save(reel / "cover.png")
    (reel / "caption_instagram.txt").write_text("Kyun? (link in bio)")
    automation.update_manifest([date(2026, 11, 2)])
    pm = next(i for i in automation._load(automation.MANIFEST, []) if i["id"] == "2026-11-02_post_pm")
    assert pm["kind"] == "reel" and pm["files"][0].endswith("3_reel_8PM/reel.mp4")
    assert pm["caption_instagram"] == "Kyun? (link in bio)"


def test_facebook_reel_sets_our_cover_and_survives_a_thumbnail_error(monkeypatch):
    for k, v in {"META_ACCESS_TOKEN": "T", "META_PAGE_ID": "PAGE", "META_IG_USER_ID": "IG"}.items():
        monkeypatch.setenv(k, v)
    reqs = []

    def make(thumb_status):
        class HTTP:
            def request(self, method, url, data=None, params=None, headers=None, timeout=None, files=None):
                reqs.append((method, url, data, files))
                status, body = 200, {"success": True}
                if (params or {}).get("fields") == "access_token":
                    body = {"access_token": "PT"}
                elif (data or {}).get("upload_phase") == "start":
                    body = {"video_id": "V1"}
                elif url.endswith("/thumbnails"):
                    status = thumb_status
                    body = {"error": {"message": "nope"}} if thumb_status >= 400 else {"success": True}
                return type("R", (), {"status_code": status, "content": b"jpg", "json": lambda s: body})()
        return HTTP()

    c = meta_mod.MetaClient(session=make(200), sleep=lambda s: None)
    assert c.fb_reel("https://m/r.mp4", "desc", "https://m/c.jpg") == "V1"
    thumb = next(r for r in reqs if r[1].endswith("/V1/thumbnails"))
    assert thumb[2] == {"is_preferred": "true"} and thumb[3]["source"][1] == b"jpg"
    c = meta_mod.MetaClient(session=make(400), sleep=lambda s: None)
    assert c.fb_reel("https://m/r.mp4", "desc", "https://m/c.jpg") == "V1"     # published anyway
