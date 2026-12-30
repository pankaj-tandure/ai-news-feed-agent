import json
import os
import smtplib
import ssl
import urllib.request
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import certifi
import feedparser
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv()

SENDER_EMAIL = os.environ["SENDER_EMAIL"]
SENDER_APP_PASSWORD = os.environ["SENDER_APP_PASSWORD"]
RECIPIENT_EMAIL = os.environ["RECIPIENT_EMAIL"]
SEEN_DB_FILE = "seen_articles.json"

# Full RSS/Atom XML feed endpoints (not root homepages)
RSS_FEEDS = [
    "https://www.firstpost.com/commonfeeds/v1/mfp/rss/india.xml",
    "https://www.thehindu.com/feeder/default.rss",
]

def load_seen_urls() -> set:
    if os.path.exists(SEEN_DB_FILE):
        with open(SEEN_DB_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()

def save_seen_urls(urls: set) -> None:
    with open(SEEN_DB_FILE, "w", encoding="utf-8") as f:
        json.dump(list(urls), f, indent=2)

def fetch_new_articles(seen_urls: set) -> list[dict]:
    new_articles = []
    ssl_context = ssl.create_default_context(cafile=certifi.where())

    for feed_url in RSS_FEEDS:
        try:
            req = urllib.request.Request(
                feed_url, headers={"User-Agent": "Mozilla/5.0"}
            )
            with urllib.request.urlopen(req, context=ssl_context, timeout=15) as resp:
                raw_xml = resp.read()
            feed = feedparser.parse(raw_xml)
            print(f"Fetched {len(feed.entries)} entries from {feed_url}")
        except Exception as e:
            print(f"Failed to fetch {feed_url}: {e}")
            continue

        for entry in feed.entries[:10]:
            link = entry.get("link", "")
            if link and link not in seen_urls:
                new_articles.append({
                    "title": entry.get("title", "No Title"),
                    "link": link,
                    "summary": entry.get("summary", "")[:500],
                })
    return new_articles

def summarize_with_gemini(articles: list[dict]) -> str:
    client = genai.Client()

    prompt = (
        "Below is a JSON list of recent news articles. "
        "Group related stories, remove duplicates or clickbait, and create a "
        "clean, scannable daily email digest in valid HTML (use <h3> for categories, "
        "<ul>/<li> for bullet points, and clickable <a href='...'> links). "
        "Do not wrap the response in ```html markdown fences.\n\n"
        f"{json.dumps(articles, indent=2)}"
    )

    response = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction="You are a concise executive news editor. Stick strictly to the provided articles and never invent facts.",
            temperature=0.3,
        ),
    )
    return response.text

def send_email(html_body: str) -> None:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Your Daily AI News Digest"
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECIPIENT_EMAIL
    msg.attach(MIMEText(html_body, "html"))

    # Use Gmail's actual SMTP host, not gmail.com
    host = "smtp." + "gmail.com"
    with smtplib.SMTP_SSL(host, 465, timeout=30) as server:
        server.login(SENDER_EMAIL, SENDER_APP_PASSWORD)
        server.sendmail(SENDER_EMAIL, RECIPIENT_EMAIL, msg.as_string())

def run_agent():
    seen_urls = load_seen_urls()
    articles = fetch_new_articles(seen_urls)

    if not articles:
        print("No new articles found today.")
        return

    print(f"Found {len(articles)} new articles. Summarizing with Gemini...")
    digest_html = summarize_with_gemini(articles)

    send_email(digest_html)
    print("Digest emailed successfully!")

    seen_urls.update(a["link"] for a in articles)
    save_seen_urls(seen_urls)

if __name__ == "__main__":
    run_agent()
