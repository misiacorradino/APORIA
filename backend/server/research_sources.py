
from pathlib import Path
from urllib.parse import urlparse
import hashlib
import json
import sys

import requests
import trafilatura


# =========================================
# FOLDERS AND PROVISIONAL SETTINGS
# =========================================

HERE = Path(__file__).resolve().parent
NOTES = HERE / "city_notes"
CACHE = HERE / "cache" / "articles"

CACHE.mkdir(parents=True, exist_ok=True)

MAX_SOURCES = 3
EXCERPT_CHARACTERS = 2000
MAX_HTML_BYTES = 2_000_000


# =========================================
# DOWNLOAD AND SAVE AN ARTICLE
# =========================================

def get_article(url):

    parsed = urlparse(url)

    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Please use a valid HTTPS article URL.")

    # Don't allow local machine addresses as sources.
    if parsed.hostname.lower() in {
        "localhost", "127.0.0.1", "::1"
    } or parsed.hostname.lower().endswith(".local"):
        raise ValueError("Local addresses are not allowed.")

    key = hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:20]

    saved_file = CACHE / f"{key}.json"

    # Use an already downloaded copy.
    if saved_file.exists():
        print(f"Using saved article: {url}", flush=True)

        return json.loads(
            saved_file.read_text(encoding="utf-8")
        )

    print(f"Downloading article: {url}", flush=True)

    headers = {
        "User-Agent": (
            "AWalkResearch/0.1 "
            "(personal educational prototype)"
        )
    }

    with requests.get(
        url,
        headers=headers,
        timeout=(5, 15),
        stream=True
    ) as response:

        response.raise_for_status()

        content_type = response.headers.get(
            "Content-Type", ""
        ).lower()

        if "text/html" not in content_type:
            raise ValueError(
                "This page is not a regular HTML article."
            )

        chunks = []
        total = 0

        for chunk in response.iter_content(
            chunk_size=65536
        ):
            total += len(chunk)

            if total > MAX_HTML_BYTES:
                raise ValueError(
                    "Page is too large for this prototype."
                )

            chunks.append(chunk)

        html = b"".join(chunks)
        final_url = response.url

    extracted = trafilatura.extract(
    html,
    url=final_url,
    output_format="json",
    with_metadata=True,
    favor_recall=True,
    include_comments=False,
    include_tables=False
)

    if not extracted:
        raise ValueError(
            "Could not extract readable article text."
        )

    data = json.loads(extracted)
    text = data.get("text") or ""

    if len(text.strip()) < 100:
        raise ValueError(
            "The article contains too little readable text."
        )

    article = {
        "url": url,
        "final_url": final_url,
        "title": data.get("title") or parsed.hostname,
        "author": data.get("author"),
        "date": data.get("date"),
        "text": text
    }

    # Save the extracted source locally.
    saved_file.write_text(
        json.dumps(
            article,
            ensure_ascii=False,
            indent=2
        ),
        encoding="utf-8"
    )

    return article


# =========================================
# READ THE CITY'S OWN NOTES AND URLS
# =========================================

def load_city_research(city):

    notes_file = NOTES / f"{city.lower()}.txt"

    if not notes_file.exists():
        return (
            "No additional city research supplied.",
            []
        )

    contents = notes_file.read_text(
        encoding="utf-8"
    )

    written_notes = []
    urls = []

    for line in contents.splitlines():
        value = line.strip()

        if value.startswith("https://"):
            if value not in urls:
                urls.append(value)
        else:
            written_notes.append(line)

    sections = []
    source_records = []

    personal_notes = "\n".join(written_notes).strip()

    if personal_notes:
        sections.append(
            "USER-SUPPLIED RESEARCH NOTES:\n"
            + personal_notes
        )

    for url in urls[:MAX_SOURCES]:

        try:
            article = get_article(url)

            sections.append(
                f"SOURCE: {article['title']}\n"
                f"URL: {article['final_url']}\n"
                f"EXTRACTED ARTICLE TEXT:\n"
                f"{article['text'][:EXCERPT_CHARACTERS]}"
            )

            source_records.append({
                "title": article["title"],
                "url": article["final_url"],
                "author": article["author"],
                "date": article["date"],
                "status": "retrieved"
            })

        except Exception as error:

            print(
                f"Could not retrieve {url}: {error}",
                flush=True
            )

            source_records.append({
                "url": url,
                "status": "failed",
                "error": str(error)
            })

    combined = "\n\n".join(sections)

    if not combined:
        combined = "No usable city research found."

    return combined, source_records


# =========================================
# TEST WITHOUT RUNNING QWEN
# =========================================

if __name__ == "__main__":

    city = sys.argv[1] if len(sys.argv) > 1 else "sofia"

    research, sources = load_city_research(city)

    print("\nARTICLE RESULTS:\n")

    for source in sources:
        print(
            source.get("status"),
            source.get("title", source["url"])
        )

    print("\nTEXT SENT TO QWEN (PREVIEW):\n")
    print(research[:2500])
