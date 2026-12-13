"""Publishing to Instagram and the Facebook Page via Meta's Graph API.

Instagram (Content Publishing API): create a media container from a public
JPEG URL, wait until it's FINISHED, then media_publish. Carousels are built
from child containers; stories use media_type=STORIES (no link stickers via API).
Facebook Page: photos are uploaded by URL; multi-photo posts attach unpublished
photos to a feed post; stories go through photo_stories.

Credentials come from the environment (GitHub Actions secrets):
  META_ACCESS_TOKEN  system-user token with pages_manage_posts, pages_read_engagement,
                     pages_show_list, instagram_basic, instagram_content_publish
  META_PAGE_ID       Facebook Page id
  META_IG_USER_ID    Instagram professional account id linked to the Page
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Optional

import requests

from postgen.config import load_yaml


class MetaError(Exception):
    pass


class MetaClient:
    def __init__(self, session=None, sleep=time.sleep):
        cfg = load_yaml("settings")["automation"]
        self.base = f"https://graph.facebook.com/{cfg['graph_api_version']}"
        self.token = _env("META_ACCESS_TOKEN")
        self.page_id = _env("META_PAGE_ID")
        self.ig_id = _env("META_IG_USER_ID")
        self.http = session or requests.Session()
        self.sleep = sleep
        self._page_token: Optional[str] = None

    # ---------- plumbing ----------
    def _req(self, method: str, path: str, token: str, **params) -> dict:
        resp = self.http.request(method, f"{self.base}/{path}", data=params if method == "POST" else None,
                                 params=None if method == "POST" else params,
                                 headers={"Authorization": f"Bearer {token}"}, timeout=60)
        body = resp.json() if resp.content else {}
        if resp.status_code >= 400 or "error" in body:
            err = body.get("error", {})
            raise MetaError(f"{method} {path}: {resp.status_code} {err.get('message', body)}")
        return body

    @property
    def page_token(self) -> str:
        if self._page_token is None:
            self._page_token = self._req("GET", self.page_id, self.token, fields="access_token")["access_token"]
        return self._page_token

    # ---------- Instagram ----------
    def _ig_container(self, **params) -> str:
        return self._req("POST", f"{self.ig_id}/media", self.token, **params)["id"]

    def _ig_wait(self, container: str, tries: int = 20, every: int = 3):
        for _ in range(tries):
            status = self._req("GET", container, self.token, fields="status_code").get("status_code")
            if status == "FINISHED":
                return
            if status in ("ERROR", "EXPIRED"):
                raise MetaError(f"Instagram container {container} {status}")
            self.sleep(every)
        raise MetaError(f"Instagram container {container} not ready after {tries * every}s")

    def _ig_publish(self, container: str, tries: int = 20, every: int = 3) -> str:
        self._ig_wait(container, tries, every)
        return self._req("POST", f"{self.ig_id}/media_publish", self.token, creation_id=container)["id"]

    def ig_image(self, url: str, caption: str) -> str:
        return self._ig_publish(self._ig_container(image_url=url, caption=caption))

    def ig_carousel(self, urls: list[str], caption: str) -> str:
        children = [self._ig_container(image_url=u, is_carousel_item="true") for u in urls]
        for c in children:
            self._ig_wait(c)
        return self._ig_publish(self._ig_container(media_type="CAROUSEL", children=",".join(children), caption=caption))

    def ig_reel(self, video_url: str, caption: str, cover_url: str = "") -> str:
        params = {"media_type": "REELS", "video_url": video_url, "caption": caption, "share_to_feed": "true"}
        if cover_url:
            params["cover_url"] = cover_url
        return self._ig_publish(self._ig_container(**params), tries=60, every=5)     # video processing: up to 5 min

    def ig_story(self, url: str) -> str:
        return self._ig_publish(self._ig_container(image_url=url, media_type="STORIES"))

    def recent_posts(self, platform: str, around: datetime, window_min: int = 60, exclude=(),
                     stories: bool = False) -> list[str]:
        """Posts already on the account within `window_min` of `around`: a manual post,
        or one from an earlier run. Returns their ids (empty = nothing there).
        stories=True looks only at stories, otherwise only at feed posts (reels included):
        a scheduled feed reel at 6 AM must not make the 6:15 story look like a duplicate."""
        lo, hi = around - timedelta(minutes=window_min), around + timedelta(minutes=window_min)
        if platform == "instagram":
            edge = "stories" if stories else "media"
            rows = self._req("GET", f"{self.ig_id}/{edge}", self.token, fields="id,timestamp", limit=50).get("data", [])
            stamp = lambda r: r.get("timestamp")
        elif platform == "facebook" and stories:
            try:
                rows = self._req("GET", f"{self.page_id}/stories", self.page_token,
                                 fields="post_id,creation_time", limit=50).get("data", [])
            except MetaError:                       # no access to the stories edge: don't block the story
                rows = []
            rows = [{"id": r.get("post_id", ""), "t": r.get("creation_time")} for r in rows]
            stamp = lambda r: r.get("t")
        elif platform == "facebook":
            rows = self._req("GET", f"{self.page_id}/posts", self.page_token, fields="id,created_time", limit=50).get("data", [])
            # Scheduled-but-not-yet-live Page posts (made in Business Suite or earlier runs)
            rows += [{"id": r["id"], "created_time": r.get("scheduled_publish_time")} for r in
                     self._req("GET", f"{self.page_id}/scheduled_posts", self.page_token,
                               fields="id,scheduled_publish_time", limit=50).get("data", [])]
            stamp = lambda r: r.get("created_time")
        else:
            raise ValueError(platform)
        hits = []
        for r in rows:
            # FB post ids are "<page>_<object>"; a reel's post is "<page>_<video id>".
            if r["id"] in exclude or r["id"].split("_")[-1] in exclude:          # posts this system published itself are not duplicates
                continue
            t = _when(stamp(r))
            if t and lo <= t <= hi:
                hits.append(r["id"])
        return hits

    # ---------- Facebook Page ----------
    def _fb_photo(self, url: str, published: bool, message: str = "") -> str:
        params = {"url": url, "published": "true" if published else "false"}
        if message:
            params["message"] = message
        body = self._req("POST", f"{self.page_id}/photos", self.page_token, **params)
        return body.get("post_id") or body["id"]

    def fb_image(self, url: str, message: str) -> str:
        return self._fb_photo(url, published=True, message=message)

    def fb_carousel(self, urls: list[str], message: str) -> str:
        ids = [self._fb_photo(u, published=False) for u in urls]
        media = json.dumps([{"media_fbid": i} for i in ids])
        return self._req("POST", f"{self.page_id}/feed", self.page_token, message=message, attached_media=media)["id"]

    def fb_reel(self, video_url: str, description: str, cover_url: str = "") -> str:
        """Page Reels API: start an upload, let Facebook fetch the hosted MP4, then publish.
        With cover_url, our cover (hook slide + series badge) becomes the thumbnail."""
        path = f"{self.page_id}/video_reels"
        video_id = self._req("POST", path, self.page_token, upload_phase="start")["video_id"]
        resp = self.http.request("POST", f"https://rupload.facebook.com/video-upload/{self.base.rsplit('/', 1)[-1]}/{video_id}",
                                 headers={"Authorization": f"OAuth {self.page_token}", "file_url": video_url}, timeout=120)
        body = resp.json() if resp.content else {}
        if resp.status_code >= 400 or not body.get("success"):
            raise MetaError(f"Facebook reel upload: {resp.status_code} {body}")
        self._req("POST", path, self.page_token, upload_phase="finish", video_id=video_id,
                  video_state="PUBLISHED", description=description)
        if cover_url:
            self._fb_thumbnail(video_id, cover_url)
        return video_id

    def _fb_thumbnail(self, video_id: str, cover_url: str):
        """Best effort: the reel is already published, so a failed thumbnail only logs a warning
        (Facebook then shows a frame it picks, which still has the hook text from frame one)."""
        try:
            img = self.http.request("GET", cover_url, timeout=60)
            if img.status_code >= 400:
                raise MetaError(f"cover download {img.status_code}")
            resp = self.http.request("POST", f"{self.base}/{video_id}/thumbnails", data={"is_preferred": "true"},
                                     files={"source": ("cover.jpg", img.content, "image/jpeg")},
                                     headers={"Authorization": f"Bearer {self.page_token}"}, timeout=60)
            body = resp.json() if resp.content else {}
            if resp.status_code >= 400 or "error" in body:
                raise MetaError(f"{resp.status_code} {body.get('error', body)}")
        except Exception as e:                       # never fail a published reel over its thumbnail
            print(f"warning: Facebook reel {video_id}: cover not set ({e})", file=sys.stderr)

    def fb_story(self, url: str) -> str:
        photo = self._fb_photo(url, published=False)
        body = self._req("POST", f"{self.page_id}/photo_stories", self.page_token, photo_id=photo)
        return body.get("post_id") or body.get("id", "")


def _when(t) -> Optional[datetime]:
    """Graph API times come as ISO strings ("+0000") or unix seconds (stories, scheduled posts)."""
    if t in (None, ""):
        return None
    if isinstance(t, (int, float)) or str(t).isdigit():
        return datetime.fromtimestamp(int(t), tz=timezone.utc)
    return datetime.fromisoformat(str(t).replace("+0000", "+00:00"))


def _env(name: str) -> str:
    v = os.getenv(name)
    if not v:
        raise MetaError(f"{name} is not set (add it to GitHub Actions secrets / .env)")
    return v
