import csv
import re
import time
import os
import json
import requests
import openai
from urllib.parse import urljoin, quote_plus
from bs4 import BeautifulSoup
from concurrent.futures import ThreadPoolExecutor, TimeoutError as GptTimeout

with open("openai.key", "r") as f:
    api_key = f.read().strip()

client = openai.OpenAI(api_key=api_key)
HEADERS = {"User-Agent": "PlaylistVerifier/1.0 (contact: matt@baya.net)"}
os.makedirs("logs", exist_ok=True)

CACHE_FILE = "track_cache.json"
if os.path.exists(CACHE_FILE):
    with open(CACHE_FILE, "r") as f:
        cache = json.load(f)
else:
    cache = {}

def save_cache():
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2)

def cache_key(artist, title):
    return f"{artist.strip().lower()}|||{title.strip().lower()}"

def simplify_artist_name(artist):
    parts = re.split(r"\s+(?:feat\.?|featuring|with|and|vs\.?)\s+", artist, flags=re.IGNORECASE)
    return parts[0].strip()

def log_failed_artist(artist, title, lines):
    filename = f"logs/{artist} - {title}.log".replace("/", "_")
    with open(filename, "w") as f:
        for line in lines:
            f.write(line + "
")  # ✅ CORRECTED: proper newline syntax

# Stub out remainder to verify syntax and avoid incomplete placeholder errors
def process_playlist():
    pass

if __name__ == "__main__":
    process_playlist()
