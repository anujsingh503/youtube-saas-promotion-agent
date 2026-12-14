import json
import os
import re
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import requests
from pydantic import BaseModel
from google import genai
from google.genai import types

# Fixed Receiver & SaaS Configuration
REPORT_RECEIVER_EMAIL = "anuj.singh01287@gmail.com"
GEMINI_MODEL = "gemini-3.5-flash-lite"

SAAS_PROFILE = {
    "name": "YouTube Hook & Retention Studio",
    "slug": "youtube-growth-saas",
    "founder": "Anuj Kumar Singh",
    "support_email": "anujs503@gmail.com",
    "url": "https://youtube-hook-retention-studio.vercel.app",
    "english_demo_url": "https://www.youtube.com/watch?v=xGweW6ctHxM",
    "hindi_demo_url": "https://www.youtube.com/watch?v=wyc5I5GbKTQ",
    "free_trial": "2 free script analyses on signup",
    "pricing": "INR: ₹199 (Weekly), ₹299 (15 Days), ₹499 (Monthly) | US/International: $12/month",
    "max_script_chars": 15000,
    "niches": ["Tech & AI", "Finance", "Gaming", "Education", "Infotainment"],
    "features": [
        "Niche-specific script, bullet points, or rough transcript analysis (up to 15,000 characters)",
        "Hook Score (0-100)",
        "First 30-second Drop-Off Risks identification",
        "Rewritten Hooks in multiple styles",
        "High-CTR Title Ideas",
        "YouTube Shorts clips extraction (ideas, lines, captions)",
        "Shareable Report Link (/report/[reportId]) for teams, editors, and clients"
    ]
}

# Direct posting/submission URLs for common platforms (used if platforms.json lacks submit_url)
PLATFORM_SUBMIT_URLS = {
    "dev.to": "https://dev.to/new",
    "hashnode": "https://hashnode.com/draft",
    "linkedin": "https://www.linkedin.com/feed/",
    "medium": "https://medium.com/new-story",
    "wordpress": "https://wordpress.com/post",
    "x": "https://x.com/compose/post",
    "twitter": "https://x.com/compose/post",
    "reddit": "https://www.reddit.com/submit",
    "product hunt": "https://www.producthunt.com/posts/new",
    "indie hackers": "https://www.indiehackers.com/new-post",
    "hacker news": "https://news.ycombinator.com/submit",
    "quora": "https://www.quora.com/",
    "facebook": "https://www.facebook.com/",
    "threads": "https://www.threads.net/",
    "pinterest": "https://www.pinterest.com/pin-creation-tool/",
    "tumblr": "https://www.tumblr.com/new/text",
    "blogger": "https://www.blogger.com/",
    "substack": "https://substack.com/publish/post",
    "peerlist": "https://peerlist.io/scroll",
    "daily.dev": "https://app.daily.dev/",
    "hackernoon": "https://app.hackernoon.com/new",
    "g2": "https://www.g2.com/products/new",
    "capterra": "https://www.capterra.com/vendors/sign-up",
    "alternativeTo": "https://alternativeto.net/manage-item/",
    "alternativeto": "https://alternativeto.net/manage-item/",
    "betalist": "https://betalist.com/submit",
    "launching next": "https://www.launchingnext.com/submit/",
    "saashub": "https://www.saashub.com/services/submit",
    "toolify": "https://www.toolify.ai/submit",
    "there's an ai for that": "https://theresanaiforthat.com/submit/",
    "futurepedia": "https://www.futurepedia.io/submit-tool"
}

MONTHLY_ANGLES = [
    "First 30-Second Retention & Hook Score: How creators stop early viewer drop-off and test with 2 free script analyses.",
    "One Long Script to Titles & Shorts: Turning a single script into high-CTR title ideas and Shorts clips.",
    "Team, Editor & Client Workflow: Using shareable /report/[reportId] links for faster script feedback.",
    "Flexible Creator Pricing (No Long-Term Lock-In): ₹199 Weekly, ₹299 15-Day, ₹499 Monthly, or $12/month for US creators."
]

DAILY_PLATFORM_LIMIT = 5
MAX_TOTAL_PLATFORMS = 150
MAX_CYCLES = 12


class PostDraft(BaseModel):
    title: str
    tagline: str
    body: str
    tags: list[str]


def get_gemini_client():
    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("Missing GEMINI_API_KEY in environment / GitHub Secrets")
    return genai.Client(api_key=api_key)


def load_platforms(path="platforms.json"):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_platforms(platforms, path="platforms.json"):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(platforms[:MAX_TOTAL_PLATFORMS], f, indent=2, ensure_ascii=False)


def resolve_platform_submit_url(platform_obj):
    raw_submit = (platform_obj.get("submit_url") or platform_obj.get("url") or "").strip()
    if raw_submit and raw_submit.rstrip("/") != SAAS_PROFILE["url"].rstrip("/"):
        return raw_submit

    name_key = (platform_obj.get("name") or "").strip().lower()
    if name_key in PLATFORM_SUBMIT_URLS:
        if name_key == "wordpress" and os.getenv("WORDPRESS_SITE_URL"):
            return f"{os.getenv('WORDPRESS_SITE_URL').rstrip('/')}/wp-admin/post-new.php"
        return PLATFORM_SUBMIT_URLS[name_key]

    # Fallback: Google search link directly to that platform's submit/post page
    query = requests.utils.quote(f"{platform_obj.get('name', '')} submit post")
    return f"https://www.google.com/search?q={query}"


def get_todays_5_platforms(platforms):
    today = datetime.now().date()
    eligible = []
    for p in platforms[:MAX_TOTAL_PLATFORMS]:
        if p.get("cycle_count", 0) >= MAX_CYCLES:
            continue
        last_date = datetime.strptime(p.get("last_posted", "2000-01-01"), "%Y-%m-%d").date()
        if (today - last_date).days >= p.get("cooldown_days", 30):
            eligible.append(p)
    return eligible[:DAILY_PLATFORM_LIMIT]


def ensure_links_in_body(body_text, tracked_url):
    text = (body_text or "").strip()
    required_links = [
        ("Try it free (2 free script analyses)", tracked_url if tracked_url not in text else None),
        ("SaaS App", SAAS_PROFILE["url"]),
        ("English Demo Video", SAAS_PROFILE["english_demo_url"]),
        ("Hindi Demo Video", SAAS_PROFILE["hindi_demo_url"]),
    ]

    missing_lines = []
    for label, link in required_links:
        if link and link not in text and link not in "\n".join(missing_lines):
            missing_lines.append(f"- {label}: {link}")

    if missing_lines:
        links_section = "\n".join(missing_lines)
        text = f"{text}\n\n{links_section}" if text else links_section

    return text


def safe_parse_json(raw_text):
    cleaned = (raw_text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return json.loads(cleaned, strict=False)


def generate_platform_post(platform, month_number, angle):
    client = get_gemini_client()

    utm_source = platform["name"].lower().replace(".", "").replace(" ", "_").replace("/", "_")
    tracked_url = f"{SAAS_PROFILE['url']}?utm_source={utm_source}&utm_medium=daily_agent&utm_campaign=month_{month_number}"

    is_hindi = platform.get("language", "en").lower() == "hi"
    primary_demo_url = SAAS_PROFILE["hindi_demo_url"] if is_hindi else SAAS_PROFILE["english_demo_url"]
    primary_demo_label = "Hindi Walkthrough Demo" if is_hindi else "English Walkthrough Demo"

    past_summary = "; ".join(platform.get("past_angles", [])[-3:]) or "None yet"

    prompt = f"""
You are a growth copywriter promoting "{SAAS_PROFILE['name']}" (founded by {SAAS_PROFILE['founder']}).

Target Platform: {platform['name']}
Submission Mode: {platform.get('mode', 'assisted_gmail')}
Target Audience: {platform['audience']}
Platform Rule: {platform['rule']}
Max Words: {platform['max_words']}
Cycle Month: Month {month_number} of 12
This Month's Angle: {angle}
Previous Angles Used Here: {past_summary}
Primary Demo Preference: Put {primary_demo_label} ({primary_demo_url}) first if appropriate for the audience, while ALWAYS including all required links below.

Product Facts & Required Links:
- Tracked SaaS URL: {tracked_url}
- Main SaaS URL: {SAAS_PROFILE['url']}
- English Demo Link: {SAAS_PROFILE['english_demo_url']}
- Hindi Demo Link: {SAAS_PROFILE['hindi_demo_url']}
- Free Trial: {SAAS_PROFILE['free_trial']}
- Pricing: {SAAS_PROFILE['pricing']}
- Core Features: {', '.join(SAAS_PROFILE['features'])}
- Supported Niches: {', '.join(SAAS_PROFILE['niches'])}

Instructions:
1. Write a compelling, non-spammy submission/post tailored to {platform['name']} and its audience.
2. Focus clearly on "This Month's Angle" so repeat monthly cycles feel completely fresh.
3. Naturally mention "{SAAS_PROFILE['free_trial']}" and relevant pricing without hype clichés.
4. ALWAYS include all three links in "body":
   - SaaS URL ({tracked_url} or {SAAS_PROFILE['url']})
   - English Demo Link ({SAAS_PROFILE['english_demo_url']})
   - Hindi Demo Link ({SAAS_PROFILE['hindi_demo_url']})
5. Keep "body" strictly under {platform['max_words']} words.
6. Avoid unescaped double quotes inside body text; use single quotes if quoting phrases.
"""

    last_err = None
    for attempt in range(2):
        try:
            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PostDraft,
                    temperature=0.7
                ),
            )
            data = safe_parse_json(response.text)
            data["body"] = ensure_links_in_body(data.get("body", ""), tracked_url)
            if isinstance(data.get("tags"), list):
                data["tags"] = ", ".join(str(t) for t in data["tags"])
            return data
        except Exception as e:
            last_err = e

    fallback_body = ensure_links_in_body(
        f"Check out {SAAS_PROFILE['name']} — {angle}\n\n"
        f"Analyze your YouTube scripts or opening transcripts for Hook Score (0-100), "
        f"first 30-second drop-off risks, rewritten hooks, high-CTR titles, and Shorts clips. "
        f"Includes {SAAS_PROFILE['free_trial']}.",
        tracked_url
    )
    print(f"Warning: JSON generation fallback used for {platform['name']}: {last_err}")
    return {
        "title": f"{SAAS_PROFILE['name']}: Improve First 30-Second Retention",
        "tagline": "AI Hook Score, Drop-Off Risk Analyzer & Shorts Extractor for YouTube Creators",
        "body": fallback_body,
        "tags": "youtube, ai, creators, saas"
    }


def publish_to_platform(platform_name, title, body):
    name = platform_name.lower()

    if name == "dev.to":
        api_key = os.getenv("DEVTO_API_KEY")
        if not api_key:
            return False, "DEVTO_API_KEY not set in secrets"
        r = requests.post(
            "https://dev.to/api/articles",
            headers={"api-key": api_key, "Content-Type": "application/json"},
            json={
                "article": {
                    "title": title,
                    "published": True,
                    "body_markdown": body,
                    "tags": ["youtube", "ai", "contentcreators", "saas"]
                }
            },
            timeout=25
        )
        if r.status_code in (200, 201):
            return True, r.json().get("url", "Published on DEV.to")
        return False, f"DEV.to API error ({r.status_code})"

    if name == "hashnode":
        token = os.getenv("HASHNODE_TOKEN")
        pub_id = os.getenv("HASHNODE_PUBLICATION_ID")
        if not token or not pub_id:
            return False, "HASHNODE_TOKEN or HASHNODE_PUBLICATION_ID not set"
        query = """
        mutation PublishPost($input: PublishPostInput!) {
          publishPost(input: $input) { post { url } }
        }
        """
        r = requests.post(
            "https://gql.hashnode.com/",
            headers={"Authorization": token, "Content-Type": "application/json"},
            json={
                "query": query,
                "variables": {
                    "input": {
                        "title": title,
                        "contentMarkdown": body,
                        "publicationId": pub_id
                    }
                }
            },
            timeout=25
        )
        url = r.json().get("data", {}).get("publishPost", {}).get("post", {}).get("url")
        if url:
            return True, url
        return False, "Hashnode publish failed"

    if name == "linkedin":
        token = os.getenv("LINKEDIN_ACCESS_TOKEN")
        author_urn = os.getenv("LINKEDIN_AUTHOR_URN")
        if not token or not author_urn:
            return False, "LINKEDIN_ACCESS_TOKEN or LINKEDIN_AUTHOR_URN not set"
        r = requests.post(
            "https://api.linkedin.com/v2/ugcPosts",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
                "X-Restli-Protocol-Version": "2.0.0"
            },
            json={
                "author": author_urn,
                "lifecycleState": "PUBLISHED",
                "specificContent": {
                    "com.linkedin.ugc.ShareContent": {
                        "shareCommentary": {"text": f"{title}\n\n{body}"},
                        "shareMediaCategory": "NONE"
                    }
                },
                "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"}
            },
            timeout=25
        )
        if r.status_code in (200, 201):
            return True, "Published on LinkedIn"
        return False, f"LinkedIn API error ({r.status_code})"

    if name == "medium":
        token = os.getenv("MEDIUM_TOKEN")
        user_id = os.getenv("MEDIUM_USER_ID")
        if not token or not user_id:
            return False, "MEDIUM_TOKEN or MEDIUM_USER_ID not set"
        r = requests.post(
            f"https://api.medium.com/v1/users/{user_id}/posts",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={
                "title": title,
                "contentFormat": "markdown",
                "content": f"# {title}\n\n{body}",
                "tags": ["youtube", "ai", "content-creation", "video-marketing"],
                "publishStatus": "public"
            },
            timeout=25
        )
        if r.status_code in (200, 201):
            return True, r.json().get("data", {}).get("url", "Published on Medium")
        return False, f"Medium API error ({r.status_code})"

    if name == "wordpress":
        site_url = os.getenv("WORDPRESS_SITE_URL")
        wp_user = os.getenv("WORDPRESS_USERNAME")
        wp_app_pass = os.getenv("WORDPRESS_APP_PASSWORD")
        if not site_url or not wp_user or not wp_app_pass:
            return False, "WordPress credentials not set"
        endpoint = f"{site_url.rstrip('/')}/wp-json/wp/v2/posts"
        r = requests.post(
            endpoint,
            auth=(wp_user, wp_app_pass),
            json={"title": title, "content": body, "status": "publish"},
            timeout=25
        )
        if r.status_code in (200, 201):
            return True, r.json().get("link", "Published on WordPress")
        return False, f"WordPress API error ({r.status_code})"

    return False, "Connector not configured"


def send_gmail_report(subject, html_body):
    smtp_user = os.getenv("GMAIL_SENDER_EMAIL")
    smtp_app_password = os.getenv("GMAIL_APP_PASSWORD")
    if not smtp_user or not smtp_app_password:
        print("Gmail SMTP secrets not set. Printing report:\n", html_body)
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = REPORT_RECEIVER_EMAIL
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(smtp_user, smtp_app_password)
        server.sendmail(smtp_user, REPORT_RECEIVER_EMAIL, msg.as_string())


def build_ready_to_paste_card(platform_name, month_num, draft, submit_url, pending_reason=None):
    escaped_body = (draft.get("body") or "").replace("\n", "<br>")
    pending_note = (
        f"<p style='margin:4px 0;color:#b26a00;'><b>Note:</b> {pending_reason}</p>"
        if pending_reason else ""
    )
    return (
        f"<div style='border:1px solid #ddd;border-radius:8px;padding:14px;margin-bottom:16px;background:#fafafa;'>"
        f"<h4 style='margin:0 0 8px 0;'>📌 {platform_name} (Month {month_num}/12)</h4>"
        f"{pending_note}"
        f"<p style='margin:6px 0;'>"
        f"<a href='{submit_url}' target='_blank' style='display:inline-block;background:#1a73e8;color:#fff;padding:8px 14px;border-radius:6px;text-decoration:none;font-weight:bold;'>"
        f"👉 Open {platform_name} Post Page"
        f"</a>"
        f"</p>"
        f"<p style='margin:4px 0;'><b>Platform Post URL:</b> <a href='{submit_url}'>{submit_url}</a></p>"
        f"<p style='margin:4px 0;'><b>SaaS App Link:</b> <a href='{SAAS_PROFILE['url']}'>{SAAS_PROFILE['url']}</a></p>"
        f"<p style='margin:4px 0;'><b>English Demo:</b> <a href='{SAAS_PROFILE['english_demo_url']}'>{SAAS_PROFILE['english_demo_url']}</a></p>"
        f"<p style='margin:4px 0;'><b>Hindi Demo:</b> <a href='{SAAS_PROFILE['hindi_demo_url']}'>{SAAS_PROFILE['hindi_demo_url']}</a></p>"
        f"<p style='margin:4px 0;'><b>Tagline:</b> {draft.get('tagline', '')}</p>"
        f"<p style='margin:4px 0;'><b>Title:</b> {draft.get('title', '')}</p>"
        f"<p style='margin:4px 0;'><b>Tags:</b> {draft.get('tags', '')}</p>"
        f"<div style='background:#fff;border:1px solid #e5e5e5;padding:10px;margin-top:8px;border-radius:6px;'>"
        f"<b>Ready-to-Paste Copy:</b><br><br>{escaped_body}"
        f"</div>"
        f"</div>"
    )


def run_agent():
    platforms = load_platforms()
    todays_batch = get_todays_5_platforms(platforms)
    today_str = datetime.now().strftime("%Y-%m-%d")

    auto_rows = []
    assisted_cards = []
    auto_published_count = 0

    for p in todays_batch:
        month_num = p.get("cycle_count", 0) + 1
        angle = MONTHLY_ANGLES[(month_num - 1) % len(MONTHLY_ANGLES)]
        draft = generate_platform_post(p, month_num, angle)
        mode = p.get("mode", "assisted_gmail")
        platform_post_url = resolve_platform_submit_url(p)

        if mode == "auto_api":
            success, info = publish_to_platform(p["name"], draft["title"], draft["body"])
            if success:
                auto_published_count += 1
                p["last_posted"] = today_str
                p["cycle_count"] = month_num
                history = p.get("past_angles", [])
                history.append(f"M{month_num}: {angle}")
                p["past_angles"] = history[-12:]
                status_badge = f"✅ <b>Auto-Published:</b> <a href='{info}'>{info}</a>" if info.startswith("http") else f"✅ <b>{info}</b>"
            else:
                status_badge = (
                    f"⚠️ <b>Auto-Publish Pending:</b> {info} | "
                    f"<a href='{platform_post_url}'>Open {p['name']} Post Page</a>"
                )
                assisted_cards.append(
                    build_ready_to_paste_card(
                        platform_name=p["name"],
                        month_num=month_num,
                        draft=draft,
                        submit_url=platform_post_url,
                        pending_reason=f"Auto-publish pending ({info}) — click button below to open {p['name']} and paste."
                    )
                )

            auto_rows.append(
                f"<li style='margin-bottom:12px;'>"
                f"<b>{p['name']}</b> (Month {month_num}/12) — "
                f"<a href='{platform_post_url}'>Post Page Link</a><br>"
                f"<i>Title:</i> {draft['title']}<br>"
                f"{status_badge}"
                f"</li>"
            )
        else:
            p["last_posted"] = today_str
            p["cycle_count"] = month_num
            history = p.get("past_angles", [])
            history.append(f"M{month_num}: {angle}")
            p["past_angles"] = history[-12:]

            assisted_cards.append(
                build_ready_to_paste_card(
                    platform_name=p["name"],
                    month_num=month_num,
                    draft=draft,
                    submit_url=platform_post_url
                )
            )

    save_platforms(platforms)

    html_report = f"""
    <div style="font-family:Arial,sans-serif;line-height:1.5;color:#222;max-width:720px;">
      <h2>Daily SaaS Promotion Report ({today_str})</h2>
      <p>
        <b>Product:</b> {SAAS_PROFILE['name']}<br>
        <b>App URL:</b> <a href="{SAAS_PROFILE['url']}">{SAAS_PROFILE['url']}</a><br>
        <b>English Demo:</b> <a href="{SAAS_PROFILE['english_demo_url']}">{SAAS_PROFILE['english_demo_url']}</a><br>
        <b>Hindi Demo:</b> <a href="{SAAS_PROFILE['hindi_demo_url']}">{SAAS_PROFILE['hindi_demo_url']}</a><br>
        <b>Today's Batch:</b> {len(todays_batch)} Platforms ({auto_published_count} Auto-Published, {len(assisted_cards)} Ready-to-Paste)
      </p>
      <hr>
      <h3>1. Auto-Published Platforms</h3>
      <ul>
        {''.join(auto_rows) if auto_rows else '<li>Aaj ke batch mein koi auto-API platform nahi tha.</li>'}
      </ul>
      <hr>
      <h3>2. Click & Paste Submissions (Button ya Link Par Click Karein aur Paste Karein)</h3>
      {''.join(assisted_cards) if assisted_cards else '<p>Aaj ke batch mein koi manual click-and-paste platform nahi tha.</p>'}
    </div>
    """

    send_gmail_report(
        subject=f"Daily SaaS Promotion ({today_str}) — {auto_published_count} Auto + {len(assisted_cards)} Ready-to-Paste",
        html_body=html_report
    )


if __name__ == "__main__":
    run_agent()