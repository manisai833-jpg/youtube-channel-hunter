from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from fastapi.responses import JSONResponse
from app.config import YOUTUBE_API_KEY
from datetime import datetime, timezone
import re

_youtube = None


class YouTubeConfigurationError(RuntimeError):
    """Raised when required YouTube API configuration is missing."""


def get_youtube():
    global _youtube

    if _youtube is None:
        api_key = YOUTUBE_API_KEY.strip() if YOUTUBE_API_KEY else ""
        if not api_key:
            raise YouTubeConfigurationError(
                "YOUTUBE_API_KEY is not set. Copy .env.example to .env and add your key."
            )

        _youtube = build(
            "youtube",
            "v3",
            developerKey=api_key
        )

    return _youtube


def search_channel(
    channel_name,
    min_subs=0,
    max_subs=999999999999,
    sort="subscribers_desc",
    limit=100,
    country=None
):
    try:
        youtube = get_youtube()
        results = []
        seen_channel_ids = set()
        seen_page_tokens = set()
        next_page_token = None

        while len(results) < limit:
            if next_page_token in seen_page_tokens:
                break

            if next_page_token is not None:
                seen_page_tokens.add(next_page_token)

            search_request = youtube.search().list(
                q=channel_name,
                type="channel",
                part="snippet",
                maxResults=50,
                pageToken=next_page_token
            )

            search_response = search_request.execute()

            if not isinstance(search_response, dict):
                break

            search_items = search_response.get("items")

            if not isinstance(search_items, list) or not search_items:
                break

            for item in search_items:
                if not isinstance(item, dict):
                    continue

                item_snippet = item.get("snippet")

                if not isinstance(item_snippet, dict):
                    continue

                channel_id = item_snippet.get("channelId")

                if not isinstance(channel_id, str) or not channel_id.strip():
                    continue

                channel_id = channel_id.strip()

                if channel_id in seen_channel_ids:
                    continue
                seen_channel_ids.add(channel_id)

                channel_request = youtube.channels().list(
                    part="snippet,statistics",
                    id=channel_id
                )

                channel_response = channel_request.execute()

                if not isinstance(channel_response, dict):
                    continue

                channel_items = channel_response.get("items")

                if not isinstance(channel_items, list) or not channel_items:
                    continue

                channel = channel_items[0]

                if not isinstance(channel, dict):
                    continue

                if "snippet" not in channel or "statistics" not in channel:
                    continue

                if (
                    not isinstance(channel["snippet"], dict)
                    or not isinstance(channel["statistics"], dict)
                ):
                    continue

                if country:
                    channel_country = channel.get("snippet", {}).get("country")
                    if not isinstance(channel_country, str):
                        continue

                    if channel_country.upper() != country.upper():
                        continue

                subscriber_count = channel["statistics"].get("subscriberCount")
                if subscriber_count is None:
                    continue

                try:
                    subscribers = int(subscriber_count)
                except (TypeError, ValueError):
                    continue

                try:
                    views = int(channel["statistics"].get("viewCount", 0))
                except (TypeError, ValueError):
                    views = 0

                try:
                    video_count = int(channel["statistics"].get("videoCount", 0))
                except (TypeError, ValueError):
                    video_count = 0

                if subscribers < min_subs or subscribers > max_subs:
                    continue

                latest_video_title = None
                latest_video_published_at = None

                if video_count > 0:
                    latest_video_request = youtube.search().list(
                        part="snippet",
                        channelId=channel_id,
                        order="date",
                        type="video",
                        maxResults=1
                    )
                    latest_video_response = latest_video_request.execute()

                    latest_video_items = (
                        latest_video_response.get("items")
                        if isinstance(latest_video_response, dict)
                        else None
                    )

                    if isinstance(latest_video_items, list) and latest_video_items:
                        latest_video = latest_video_items[0]

                        if isinstance(latest_video, dict):
                            latest_video_snippet = latest_video.get("snippet")

                            if isinstance(latest_video_snippet, dict):
                                latest_video_title = latest_video_snippet.get("title")
                                latest_video_published_at = latest_video_snippet.get("publishedAt")

                                if not isinstance(latest_video_title, str):
                                    latest_video_title = None

                                if not isinstance(latest_video_published_at, str):
                                    latest_video_published_at = None


                published_dt = None

                if latest_video_published_at:
                    try:
                        published_dt = datetime.fromisoformat(
                            latest_video_published_at.replace("Z", "+00:00")
                        )
                    except (AttributeError, ValueError):
                        pass

                if published_dt and published_dt.tzinfo is None:
                    published_dt = published_dt.replace(tzinfo=timezone.utc)

                if published_dt:
                    now_utc = datetime.now(timezone.utc)
                    days_since_last_upload = max(0, (now_utc - published_dt).days)

                    if days_since_last_upload <= 7:
                        activity_status = "Very Active"
                    elif days_since_last_upload <= 30:
                        activity_status = "Active"
                    elif days_since_last_upload <= 90:
                        activity_status = "Slow"
                    else:
                        activity_status = "Inactive"
                else:
                    days_since_last_upload = None
                    activity_status = "Unknown"

                description_text = channel["snippet"].get("description", "")

                if not isinstance(description_text, str):
                    description_text = ""
                urls = re.findall(r"https?://[^\s,]+", description_text)
                contact_links = {}

                for url in urls:
                    url = url.rstrip(".,;:!?)]\"")
                    url_lower = url.lower()

                    if "instagram.com" in url_lower:
                        contact_links.setdefault("instagram", url)
                    elif "twitter.com" in url_lower or "x.com" in url_lower:
                        contact_links.setdefault("twitter", url)
                    elif "facebook.com" in url_lower or "fb.com" in url_lower:
                        contact_links.setdefault("facebook", url)
                    elif "discord.gg" in url_lower or "discord.com" in url_lower:
                        contact_links.setdefault("discord", url)
                    elif "linktr.ee" in url_lower:
                        contact_links.setdefault("linktree", url)
                    elif "beacons.ai" in url_lower:
                        contact_links.setdefault("beacons", url)
                    else:
                        if "website" not in contact_links:
                            contact_links["website"] = url
                        else:
                            contact_links.setdefault("other", []).append(url)

                if contact_links and "other" not in contact_links:
                    contact_links.setdefault("other", [])

                email_match = re.search(
                    r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}",
                    description_text
                )
                business_email = email_match.group(0) if email_match else None

                lead_score = 0
                score_breakdown = {}

                if days_since_last_upload is not None:
                    if days_since_last_upload <= 7:
                        lead_score += 30
                        score_breakdown["recent_upload"] = {
                            "points": 30,
                            "reason": f"Uploaded {days_since_last_upload} days ago"
                        }
                    elif days_since_last_upload <= 30:
                        lead_score += 20
                        score_breakdown["recent_upload"] = {
                            "points": 20,
                            "reason": f"Uploaded {days_since_last_upload} days ago"
                        }
                    else:
                        score_breakdown["recent_upload"] = {
                            "points": 0,
                            "reason": f"Last upload {days_since_last_upload} days ago"
                        }
                else:
                    score_breakdown["recent_upload"] = {
                        "points": 0,
                        "reason": "No recent upload found"
                    }

                if contact_links:
                    lead_score += 15
                    score_breakdown["contact_links"] = {
                        "points": 15,
                        "reason": "Contact links found"
                    }
                else:
                    score_breakdown["contact_links"] = {
                        "points": 0,
                        "reason": "No contact links found"
                    }

                if business_email:
                    lead_score += 25
                    score_breakdown["business_email"] = {
                        "points": 25,
                        "reason": "Business email found"
                    }
                else:
                    score_breakdown["business_email"] = {
                        "points": 0,
                        "reason": "No business email found"
                    }

                if min_subs <= subscribers <= max_subs:
                    lead_score += 20
                    score_breakdown["subscriber_match"] = {
                        "points": 20,
                        "reason": "Subscriber count matches the requested range"
                    }
                else:
                    score_breakdown["subscriber_match"] = {
                        "points": 0,
                        "reason": "Subscriber count does not match the requested range"
                    }

                if video_count > 100:
                    lead_score += 10
                    score_breakdown["video_count"] = {
                        "points": 10,
                        "reason": "More than 100 videos"
                    }
                else:
                    score_breakdown["video_count"] = {
                        "points": 0,
                        "reason": "100 or fewer videos"
                    }

                lead_score = min(lead_score, 100)

                if lead_score >= 90:
                    lead_rating = "Excellent"
                    recommendation = "Excellent prospect. Contact this creator."
                elif lead_score >= 75:
                    lead_rating = "Good"
                    recommendation = "Good prospect. Check the About page."
                elif lead_score >= 60:
                    lead_rating = "Average"
                    recommendation = "Average prospect. Contact only if the niche fits."
                elif lead_score >= 40:
                    lead_rating = "Low Priority"
                    recommendation = "Low priority prospect. Consider later."
                else:
                    lead_rating = "Skip"
                    recommendation = "Skip for now. Channel is inactive."

                thumbnail_url = None
                thumbnails = channel["snippet"].get("thumbnails")

                if isinstance(thumbnails, dict):
                    high_thumbnail = thumbnails.get("high")

                    if isinstance(high_thumbnail, dict):
                        thumbnail_url = high_thumbnail.get("url")

                        if not isinstance(thumbnail_url, str):
                            thumbnail_url = None

                channel_title = channel["snippet"].get("title")

                if not isinstance(channel_title, str) or not channel_title.strip():
                    channel_title = "Unknown Channel"

                channel_published_at = channel["snippet"].get("publishedAt")

                if not isinstance(channel_published_at, str) or not channel_published_at.strip():
                    channel_published_at = None

                results.append({
                    "channel_name": channel_title,
                    "description": description_text[:200],
                    "channel_id": channel_id,
                    "channel_url": f"https://www.youtube.com/channel/{channel_id}",
                    "thumbnail": thumbnail_url,
                    "published_at": channel_published_at,
                    "subscribers": subscribers,
                    "views": views,
                    "videos": video_count,
                    "latest_video_title": latest_video_title,
                    "latest_video_published_at": latest_video_published_at,
                    "days_since_last_upload": days_since_last_upload,
                    "activity_status": activity_status,
                    "contact_links": contact_links,
                    "business_email": business_email,
                    "lead_score": lead_score,
                    "lead_rating": lead_rating,
                    "score_breakdown": score_breakdown,
                    "recommendation": recommendation
                })

                if len(results) >= limit:
                    break

            next_page_token = search_response.get("nextPageToken")

            if not isinstance(next_page_token, str) or not next_page_token.strip():
                break

            next_page_token = next_page_token.strip()

        if not results:
            return {"success": False, "error": "Channel not found"}

        if sort == "subscribers_desc":
            results.sort(key=lambda x: x["subscribers"], reverse=True)
        elif sort == "subscribers_asc":
            results.sort(key=lambda x: x["subscribers"])
        elif sort == "views_desc":
            results.sort(key=lambda x: x["views"], reverse=True)
        elif sort == "views_asc":
            results.sort(key=lambda x: x["views"])

        return {
            "total_results": len(results),
            "returned_results": len(results),
            "channels": results
        }

    except YouTubeConfigurationError as e:
        return JSONResponse(
            status_code=503,
            content={"success": False, "error": str(e)},
        )

    except HttpError as e:
        status_code = getattr(getattr(e, "resp", None), "status", None)

        if status_code == 429:
            return JSONResponse(
                status_code=429,
                content={
                    "success": False,
                    "error": "YouTube API quota exceeded. Please try again later or use another API key."
                }
            )

        if status_code == 400:
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "Invalid YouTube API key. Please verify YOUTUBE_API_KEY in your .env file."
                }
            )

        if status_code == 403:
            return JSONResponse(
                status_code=403,
                content={
                    "success": False,
                    "error": "YouTube API access was forbidden or its quota was exceeded. Please verify your API key and quota."
                }
            )

        return JSONResponse(
            status_code=status_code or 502,
            content={
                "success": False,
                "error": f"YouTube API request failed with status {status_code or 'unknown'}. Please try again later."
            }
        )

    except OSError:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": "Network error contacting YouTube API. Please check your connection and try again later."
            }
        )

    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "success": False,
                "error": "Unexpected error occurred while processing the request. Please try again later."
            }
        )
