import requests, re
from bs4 import BeautifulSoup

headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122.0.0.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9",
}

# KA - doğru URL formatını bul
url = "https://www.kleinanzeigen.de/s-mietwohnungen/berlin/c203"
r = requests.get(url, headers=headers, timeout=15)
soup = BeautifulSoup(r.text, "lxml")
canonical = soup.find("link", rel="canonical")
print("KA canonical:", canonical.get("href","") if canonical else "none")
loc_match = re.search(r"locationId[\":\s]+(\d+)", r.text[:5000])
print("KA locationId:", loc_match.group(1) if loc_match else "not found")

# Test farklı URL pattern
for test_url in [
    "https://www.kleinanzeigen.de/s-mietwohnungen/berlin-l3331/c203",
    "https://www.kleinanzeigen.de/s-mietwohnungen/berlin-l3378/c203",
    "https://www.kleinanzeigen.de/s-wohnung-mieten/berlin/c203l3331",
]:
    try:
        r2 = requests.get(test_url, headers=headers, timeout=8, allow_redirects=True)
        cards = BeautifulSoup(r2.text, "lxml").select("article.aditem")
        first_addr = ""
        if cards:
            a = cards[0].select_one(".aditem-main--top--left")
            first_addr = a.get_text(strip=True) if a else ""
        print(f"{test_url[-35:]} -> {r2.status_code} final={r2.url[-40:]} cards={len(cards)} first={first_addr}")
    except Exception as e:
        print(f"ERROR {test_url[-30:]}: {e}")

# Immowelt API bul
print("\nImmowelt araştırma:")
url3 = "https://www.immowelt.de/suche/berlin/wohnungen/mieten"
r3 = requests.get(url3, headers=headers, timeout=15)
print(f"Immowelt status: {r3.status_code}")
# API URLs in page
api_urls = re.findall(r'"(https://api\.immowelt\.de[^"]{10,80})"', r3.text[:10000])
print(f"API URLs found: {api_urls[:5]}")
# estateIds
estate_ids = re.findall(r'"estateId":\s*"?([A-Z0-9]{6,})"?', r3.text[:10000])
print(f"estateIds: {estate_ids[:5]}")
# Check for inline data
data_match = re.search(r'(\{"estates":\[.{10,200})', r3.text[:5000])
if data_match:
    print(f"estates data: {data_match.group(1)[:100]}")
