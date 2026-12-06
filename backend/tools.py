from langchain.tools import tool
import requests
from bs4 import BeautifulSoup
from tavily import TavilyClient
import os
import time
from functools import lru_cache
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()

# Tool 1 : Tavily -> For extracting the information and getting the URLs

MAX_RESULTS = 5
SNIPPET_CHARS = 600
SCRAPE_CHARS = 6000
MAX_PAGE_BYTES = 1_000_000
SEARCH_CACHE_SECONDS = 15 * 60
SCRAPE_CACHE_SECONDS = 60 * 60


@lru_cache(maxsize=1)
def _tavily_client():
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        raise ValueError("TAVILY_API_KEY is not set.")
    return TavilyClient(api_key=api_key)


@lru_cache(maxsize=128)
def _search(query: str, cache_bucket: int) -> str:
    results = _tavily_client().search(query=query, max_results=MAX_RESULTS)
    out = []
    for r in results["results"]:
        out.append(
            f"Title: {r['title']}\n URL: {r['url']}\n "
            f"Snippet: {r['content'][:SNIPPET_CHARS]}\n"
        )
    return "\n----\n".join(out)

@tool
def web_search(query : str) -> str:
    """
    Search the web for recent and reliable information on a topic. Returns Titles, URLs and Snippets.
    """
    query = query.strip()
    if not query:
        raise ValueError("Search query cannot be empty.")
    return _search(query, int(time.time() // SEARCH_CACHE_SECONDS))


# Tool 2 : BeautifulSoup -> To extract website data with the help of URLs

@lru_cache(maxsize=128)
def _scrape(url: str, cache_bucket: int) -> str:
    with requests.get(
        url,
        timeout=(5, 10),
        headers={"User-Agent": "Mozilla/5.0"},
        stream=True,
    ) as resp:
        resp.raise_for_status()
        content_type = resp.headers.get("Content-Type", "").split(";", 1)[0].lower()
        if content_type and content_type not in (
            "text/html", "application/xhtml+xml", "text/plain"
        ):
            raise ValueError(f"Unsupported content type: {content_type}")
        chunks = []
        size = 0
        for chunk in resp.iter_content(chunk_size=65536):
            size += len(chunk)
            if size > MAX_PAGE_BYTES:
                raise ValueError("Page exceeds the 1 MB size limit.")
            chunks.append(chunk)
        html = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript"]):
        tag.decompose()
    text = soup.get_text(separator=" ", strip=True)
    if len(text) < 200:
        raise ValueError("Page returned too little readable text.")
    return f"Source: {url}\n\n{text[:SCRAPE_CHARS]}"


@tool
def scrape_url(url: str) -> str:
    """Scrape and return clean text content from a given URL for deeper reading."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("Only absolute HTTP and HTTPS URLs are supported.")
        return _scrape(url, int(time.time() // SCRAPE_CACHE_SECONDS))
    except (requests.RequestException, ValueError) as e:
        return f"Could not scrape URL: {str(e)}"
    