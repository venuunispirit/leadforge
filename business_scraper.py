#!/usr/bin/env python3
"""
Business Scraper - Google Maps website scraper (no API key needed)
Gets business name, phone, address, type, website, gmaps_url, coordinates, distance
"""

import asyncio
import re
import csv
import math
import random
import urllib.parse
from playwright.async_api import async_playwright
from typing import List, Dict, Optional, Set
from datetime import datetime


STEALTH_SCRIPT = """
Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
"""


def extract_phones(text: str) -> List[str]:
    if not text:
        return []
    phones = re.findall(r'(?:\+?91[-\s]?)?\d{10}', text)
    seen = set()
    unique = []
    for p in phones:
        clean = re.sub(r'[^\d]', '', p)
        if len(clean) >= 10 and clean not in seen:
            seen.add(clean)
            unique.append(clean)
    return unique


def parse_gmaps_url(url: str) -> Optional[tuple]:
    """Extract (lat, lng) from a Google Maps URL like @12.9715,77.5945,15z"""
    if not url:
        return None
    m = re.search(r'@([\d.-]+),([\d.-]+)', url)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    return None


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    """Distance between two lat/lng points in km."""
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def extract_coords_from_result_url(url: str) -> Optional[tuple]:
    """Extract (lat, lng) from a place URL.
    Tries multiple formats:
      - @lat,lng,z
      - !3dLAT ... !4dLNG  (data URL format, any order)
      - 3dLAT 4dLNG  (URL-encoded)
    """
    if not url:
        return None
    # Format 1: @12.345,67.890
    m = re.search(r'@([\d.-]+),([\d.-]+)', url)
    if m:
        return (float(m.group(1)), float(m.group(2)))
    # Format 2: !3d12.345 ... !4d67.890 (possibly with other segments between)
    lat_m = re.search(r'!3d([\d.-]+)', url)
    lng_m = re.search(r'!4d([\d.-]+)', url)
    if lat_m and lng_m:
        return (float(lat_m.group(1)), float(lng_m.group(1)))
    # Format 3: 3d12.345 4d67.890 (URL-encoded, no ! prefix)
    lat_m = re.search(r'(?<![!\w])3d([\d.-]+)', url)
    lng_m = re.search(r'(?<![!\w])4d([\d.-]+)', url)
    if lat_m and lng_m:
        return (float(lat_m.group(1)), float(lng_m.group(1)))
    return None


def suggest_sources(query: str) -> tuple:
    """
    Suggest (sources, property_sources) based on query keywords.
    """
    q = query.lower()
    sources = ['google_maps']
    property_sources = []

    property_kw = ['apartment', 'flat', 'property', 'house', 'villa', 'plot',
                   'land', 'real estate', 'rental', 'pg', 'hostel', 'bhk',
                   '1bhk', '2bhk', '3bhk', 'studio', 'condo', 'townhouse',
                   'duplex', 'penthouse', 'farmhouse']
    restaurant_kw = ['restaurant', 'cafe', 'food', 'dining', 'eat', 'bakery',
                     'pizza', 'burger', 'biryani', 'coffee', 'tea', 'bar',
                     'pub', 'hotel', 'lunch', 'dinner', 'breakfast',
                     'chinese', 'south indian', 'north indian', 'fast food',
                     'snacks', 'ice cream', 'dessert', 'juice', 'mocktail',
                     'cocktail', 'wine', 'beer', 'brewery', 'restro']

    if any(kw in q for kw in property_kw):
        property_sources = ['commonfloor']

    if any(kw in q for kw in restaurant_kw):
        sources.extend(['zomato', 'swiggy'])

    return sources, property_sources


class BusinessScraper:

    def __init__(self):
        self.seen_businesses: Set[str] = set()

    async def _make_browser(self):
        browser = await async_playwright().__aenter__()
        return browser

    # ── Google Maps Scraper ──────────────────────────────────────────────

    async def scrape_google_maps(self, query: str, location: str = '',
                                  max_results: int = 50,
                                  center_lat: float = None,
                                  center_lng: float = None,
                                  radius_km: float = 0) -> List[Dict]:
        """
        Scrape businesses from Google Maps.
        If center_lat/lng provided, search near those coordinates and filter by radius.
        """
        if center_lat is not None and center_lng is not None:
            search_q = query
            # Use "near" syntax: "restaurants near 12.9715,77.5945"
            encoded = urllib.parse.quote(f'{query}')
            url = f'https://www.google.com/maps/search/{encoded}/@{center_lat},{center_lng},{15 if radius_km <= 5 else 13}z/'
            print(f'\n🗺️  Searching Google Maps near {center_lat},{center_lng}: {query}')
        else:
            search_q = f'{query} in {location}' if location else query
            encoded = urllib.parse.quote(search_q)
            url = f'https://www.google.com/maps/search/{encoded}/'
            print(f'\n🗺️  Searching Google Maps: {search_q}')

        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                args=['--disable-blink-features=AutomationControlled']
            )
            context = await browser.new_context(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36',
                viewport={'width': 1920, 'height': 1080},
                locale='en-IN',
                timezone_id='Asia/Kolkata',
            )
            page = await context.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                print('   Loading results...')
                await asyncio.sleep(5)

                # Handle cookie/sign-in prompts
                try:
                    reject_btn = page.locator('button:has-text("Stay signed out"), button:has-text("Reject all"), button:has-text("No thanks")')
                    if await reject_btn.count() > 0:
                        await reject_btn.click()
                        await asyncio.sleep(1)
                except Exception:
                    pass

                # Scroll to load more
                scroll_count = max(10, min(50, max_results // 2))
                print(f'   Scrolling to load results ({scroll_count} passes)...')
                for i in range(scroll_count):
                    await page.evaluate('''
                        const panel = document.querySelector('[role="feed"], [aria-label*="Results"]');
                        if (panel) panel.scrollBy(0, 800);
                        else window.scrollBy(0, 400);
                    ''')
                    await asyncio.sleep(random.uniform(0.4, 0.8))

                # Click each result to get full details + gmaps_url
                result_links = await page.locator('a[href*="maps/place"]').all()
                print(f'   Found {len(result_links)} clickable result links')

                for idx, link in enumerate(result_links):
                    if len(found) >= max_results:
                        break

                    try:
                        text = await link.inner_text()
                        lines = [l.strip() for l in text.split('\n') if l.strip()]
                        name = lines[0] if lines else ''
                        if not name or len(name) < 3:
                            continue
                        if name.lower() in self.seen_businesses:
                            continue
                        self.seen_businesses.add(name.lower())

                        print(f'   [{idx+1}/{len(result_links)}] {name[:35]:35s}...', end=' ')

                        # Capture href BEFORE clicking (element becomes stale after navigation)
                        link_url = await link.get_attribute('href') or ''

                        # Click to open detail panel
                        await link.click()
                        await asyncio.sleep(random.uniform(2, 3.5))

                        # Extract details + coordinates from the page
                        detail = await page.evaluate("""() => {
                            // Phone
                            let phone = '';
                            const telLink = document.querySelector('a[href^="tel:"]');
                            if (telLink) phone = telLink.getAttribute('href').replace('tel:', '').trim();
                            if (!phone) {
                                const phoneBtn = document.querySelector('button[data-item-id*="phone"]');
                                if (phoneBtn) {
                                    const label = phoneBtn.getAttribute('aria-label') || phoneBtn.textContent;
                                    const m = label.match(/[\\d\\s-]{10,}/);
                                    if (m) phone = m[0].replace(/[\\s-]/g, '');
                                }
                            }

                            // Website
                            let website = '';
                            const webBtn = document.querySelector('a[href*="://"]:not([href*="google"]):not([href*="maps"]):not([href^="tel"])');
                            if (webBtn) website = webBtn.href;

                            // Address
                            let address = '';
                            const addrBtn = document.querySelector('button[data-item-id*="address"]');
                            if (addrBtn) {
                                address = addrBtn.getAttribute('aria-label') || addrBtn.textContent.trim();
                                address = address.replace(/^Address:\\s*/i, '').trim();
                            }

                            const pageUrl = window.location.href;

                            // Aggressive lat/lng extraction: search all script tags
                            let lat = null, lng = null;
                            const bodyText = document.body ? document.body.innerHTML : '';
                            // Search raw HTML for latitude,longitude number pairs near each other
                            let m = bodyText.match(/\\[(-?\\d+\\.\\d+),\\s*(-?\\d+\\.\\d+)\\]/g);
                            if (m) {
                                for (const pair of m) {
                                    const nums = pair.match(/[\\d.-]+/g);
                                    if (nums && nums.length >= 2) {
                                        const a = parseFloat(nums[0]);
                                        const b = parseFloat(nums[1]);
                                        if (a >= -90 && a <= 90 && b >= -180 && b <= 180) {
                                            lat = String(a);
                                            lng = String(b);
                                            break;
                                        }
                                    }
                                }
                            }
                            // Also try JSON patterns in scripts
                            if (!lat || !lng) {
                                const allScripts = document.querySelectorAll('script');
                                for (const s of allScripts) {
                                    const txt = s.textContent || '';
                                    const pair = txt.match(/"latitude":\\s*([\\d.-]+)[,}][\\s\\S]*?"longitude":\\s*([\\d.-]+)/);
                                    if (pair) { lat = pair[1]; lng = pair[2]; break; }
                                    const pair2 = txt.match(/"lat":\\s*(-?\\d+\\.\\d+)[,}][\\s\\S]*?"lng":\\s*(-?\\d+\\.\\d+)/);
                                    if (pair2) { lat = pair2[1]; lng = pair2[2]; break; }
                                }
                            }

                            return { phone, website, address, pageUrl, lat, lng };
                        }""")

                        phone = detail.get('phone', '') or ''
                        address = detail.get('address', '') or ''
                        website = detail.get('website', '') or ''
                        gmaps_url = detail.get('pageUrl', '') or page.url

                        # Try coords: 1) link href (captured before click), 2) page URL, 3) page DOM
                        coords = extract_coords_from_result_url(link_url)
                        if not coords:
                            coords = extract_coords_from_result_url(gmaps_url)
                        page_lat = detail.get('lat')
                        page_lng = detail.get('lng')
                        if not coords and page_lat and page_lng:
                            try:
                                coords = (float(page_lat), float(page_lng))
                            except (ValueError, TypeError):
                                pass

                        lat = coords[0] if coords else None
                        lng = coords[1] if coords else None

                        # Debug: show what we extracted
                        if lat and lng:
                            if center_lat is not None and center_lng is not None:
                                print(f'📍{lat},{lng}', end=' ')
                        else:
                            short_url = link_url[-40:] if link_url else 'no-url'
                            print(f'⚠️ no-coords ({short_url})', end=' ')

                        # Calculate distance from center if available
                        distance = None
                        if center_lat is not None and center_lng is not None and lat and lng:
                            distance = round(haversine_km(center_lat, center_lng, lat, lng), 2)

                        # Filter by radius if set
                        if radius_km > 0 and distance is not None and distance > radius_km:
                            print(f'⏭️  {distance} km (outside {radius_km} km radius)')
                            continue

                        phone_display = f'📞 {phone}' if phone else 'no phone'
                        dist_display = f' 📍{distance}km' if distance else ''
                        print(f'✅{phone_display}{dist_display}')

                        entry = {
                            'name': name,
                            'phone': phone,
                            'address': address,
                            'category': '',
                            'website': website,
                            'gmaps_url': gmaps_url,
                            'lat': lat,
                            'lng': lng,
                            'distance_km': distance,
                            'source': 'google_maps',
                            'scraped_at': datetime.now().isoformat(),
                        }
                        found.append(entry)

                    except Exception as e:
                        print(f'⚠️  error: {str(e)[:40]}')
                        continue

            except Exception as e:
                print(f'   ❌ Google Maps error: {e}')
                import traceback
                traceback.print_exc()
            finally:
                await browser.close()

        print(f'   ✅ Google Maps: {len(found)} businesses found')
        return found

    # ── Property Site Scrapers ───────────────────────────────────────────

    async def scrape_99acres(self, query: str, location: str, max_results: int = 20) -> List[Dict]:
        """Scrape flat listings from 99acres.com."""
        search_q = f'{query} {location}'
        encoded = urllib.parse.quote(search_q)
        url = f'https://www.99acres.com/search/property/buy/{encoded}?city={location}'

        print(f'\n🏠  99acres: {search_q}')
        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
            page = await browser.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(5)

                # Scroll a bit to load results
                for _ in range(5):
                    await page.evaluate('window.scrollBy(0, 600)')
                    await asyncio.sleep(0.5)

                items = await page.evaluate("""() => {
                    const results = [];
                    const cards = document.querySelectorAll('.srpTuple__cardWrap, [data-test="propertyCard"], .propertyCard');
                    cards.forEach(c => {
                        const text = c.textContent.trim();
                        const titleEl = c.querySelector('.srpTuple__title, [data-test="propertyCardTitle"], h2, .projectName');
                        const priceEl = c.querySelector('.srpTuple__price, [data-test="propertyCardPrice"], .price');
                        const bhkEl = c.querySelector('.srpTuple__bhk, [data-test="propertyCardBHK"], .type');
                        const linkEl = c.querySelector('a[href]');
                        const title = titleEl ? titleEl.textContent.trim() : '';
                        const price = priceEl ? priceEl.textContent.trim() : '';
                        const bhk = bhkEl ? bhkEl.textContent.trim() : '';
                        const href = linkEl ? linkEl.href : '';
                        if (title) results.push({ title, price, bhk, href, text: text.substring(0, 300) });
                    });
                    return results;
                }""")

                for item in items[:max_results]:
                    found.append({
                        'flat_no': item.get('title', ''),
                        'project_name': item.get('title', ''),
                        'price': item.get('price', ''),
                        'bhk': item.get('bhk', ''),
                        'source_url': item.get('href', ''),
                        'source_website': '99acres',
                        'listed_by': '',
                    })

            except Exception as e:
                print(f'   ⚠️  99acres error: {e}')
            finally:
                await browser.close()

        print(f'   ✅ 99acres: {len(found)} listings')
        return found

    async def scrape_nobroker(self, query: str, location: str, max_results: int = 20) -> List[Dict]:
        """Scrape flat listings from nobroker.com."""
        search_q = f'{query} {location}'
        encoded = urllib.parse.quote(search_q)
        url = f'https://www.nobroker.in/property/sale/{location}/{encoded}'

        print(f'\n🏠  Nobroker: {search_q}')
        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
            page = await browser.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(5)

                items = await page.evaluate("""() => {
                    const results = [];
                    const cards = document.querySelectorAll('.card, [class*="propertyCard"], [data-test="property-tile"]');
                    cards.forEach(c => {
                        const text = c.textContent.trim();
                        const titleEl = c.querySelector('[class*="title"], h2, .heading');
                        const priceEl = c.querySelector('[class*="price"], .final-price');
                        const bhkEl = c.querySelector('[class*="bhk"], [class*="type"]');
                        const linkEl = c.querySelector('a[href]');
                        const title = titleEl ? titleEl.textContent.trim() : '';
                        const price = priceEl ? priceEl.textContent.trim() : '';
                        const bhk = bhkEl ? bhkEl.textContent.trim() : '';
                        const href = linkEl ? linkEl.href : '';
                        if (title && title.length > 5) results.push({ title, price, bhk, href });
                    });
                    return results;
                }""")

                for item in items[:max_results]:
                    found.append({
                        'flat_no': item.get('title', ''),
                        'project_name': item.get('title', ''),
                        'price': item.get('price', ''),
                        'bhk': item.get('bhk', ''),
                        'source_url': item.get('href', ''),
                        'source_website': 'nobroker',
                        'listed_by': '',
                    })

            except Exception as e:
                print(f'   ⚠️  Nobroker error: {e}')
            finally:
                await browser.close()

        print(f'   ✅ Nobroker: {len(found)} listings')
        return found

    async def scrape_magicbricks(self, query: str, location: str, max_results: int = 20) -> List[Dict]:
        """Scrape flat listings from magicbricks.com."""
        search_q = f'{query} {location}'
        encoded = urllib.parse.quote(search_q)
        url = f'https://www.magicbricks.com/property-for-sale/residential-{location}-{encoded}'

        print(f'\n🏠  MagicBricks: {search_q}')
        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
            page = await browser.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(5)

                items = await page.evaluate("""() => {
                    const results = [];
                    const cards = document.querySelectorAll('[class*="cardWrap"], [class*="propertyCard"], .mb-srp__card');
                    cards.forEach(c => {
                        const titleEl = c.querySelector('[class*="title"], h2, [class*="name"]');
                        const priceEl = c.querySelector('[class*="price"]');
                        const bhkEl = c.querySelector('[class*="bhd"], [class*="type"]');
                        const linkEl = c.querySelector('a[href]');
                        const title = titleEl ? titleEl.textContent.trim() : '';
                        if (title && title.length > 5) results.push({
                            title, price: priceEl ? priceEl.textContent.trim() : '',
                            bhk: bhkEl ? bhkEl.textContent.trim() : '',
                            href: linkEl ? linkEl.href : '',
                        });
                    });
                    return results;
                }""")

                for item in items[:max_results]:
                    found.append({
                        'flat_no': item.get('title', ''),
                        'project_name': item.get('title', ''),
                        'price': item.get('price', ''),
                        'bhk': item.get('bhk', ''),
                        'source_url': item.get('href', ''),
                        'source_website': 'magicbricks',
                        'listed_by': '',
                    })

            except Exception as e:
                print(f'   ⚠️  MagicBricks error: {e}')
            finally:
                await browser.close()

        print(f'   ✅ MagicBricks: {len(found)} listings')
        return found

    # ── Zomato Scraper ──────────────────────────────────────────────────

    async def scrape_zomato(self, query: str, location: str = '',
                             max_results: int = 20) -> List[Dict]:
        """Scrape restaurant listings from zomato.com."""
        search_q = f'{query} {location}'.strip()
        encoded = urllib.parse.quote(search_q)
        url = f'https://www.zomato.com/{urllib.parse.quote(location or "bangalore")}/search?q={encoded}'

        print(f'\n🍽️  Zomato: {search_q}')
        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
            context = await browser.new_context(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                viewport={'width': 1400, 'height': 900},
                locale='en-IN',
            )
            page = await context.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(4)

                # Scroll to load results
                for _ in range(8):
                    await page.evaluate('window.scrollBy(0, 600)')
                    await asyncio.sleep(0.5)

                items = await page.evaluate("""() => {
                    const results = [];
                    const cards = document.querySelectorAll('[class*="search-result"], [class*="result-card"], [data-testid*="restaurant"], .sc-gJgSsF, .sc-jqUVSM');
                    cards.forEach(c => {
                        const nameEl = c.querySelector('[class*="name"], [class*="title"], h4');
                        const phoneEl = c.querySelector('[class*="phone"], [href^="tel:"]');
                        const linkEl = c.querySelector('a[href*="/zomato.com/"]');
                        const addrEl = c.querySelector('[class*="address"], [class*="locality"]');
                        const name = nameEl ? nameEl.textContent.trim() : '';
                        const phone = phoneEl ? (phoneEl.getAttribute('href') || '').replace('tel:', '').trim() : '';
                        const address = addrEl ? addrEl.textContent.trim() : '';
                        const href = linkEl ? linkEl.href : '';
                        if (name && name.length > 2) results.push({ name, phone, address, href });
                    });
                    return results;
                }""")

                for item in items[:max_results]:
                    found.append({
                        'name': item.get('name', ''),
                        'phone': item.get('phone', ''),
                        'address': item.get('address', ''),
                        'category': 'restaurant',
                        'website': item.get('href', ''),
                        'gmaps_url': '',
                        'lat': None,
                        'lng': None,
                        'distance_km': None,
                        'source': 'zomato',
                        'scraped_at': datetime.now().isoformat(),
                    })

            except Exception as e:
                print(f'   ⚠️  Zomato error: {e}')
            finally:
                await browser.close()

        print(f'   ✅ Zomato: {len(found)} restaurants')
        return found

    # ── Swiggy Scraper ──────────────────────────────────────────────────

    async def scrape_swiggy(self, query: str, location: str = '',
                             max_results: int = 20) -> List[Dict]:
        """Scrape restaurant listings from swiggy.com."""
        search_q = f'{query} {location}'.strip()
        encoded = urllib.parse.quote(search_q)
        url = f'https://www.swiggy.com/search?query={encoded}'

        print(f'\n🍽️  Swiggy: {search_q}')
        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
            context = await browser.new_context(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36',
                viewport={'width': 1400, 'height': 900},
                locale='en-IN',
            )
            page = await context.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(4)

                # Scroll to load results
                for _ in range(8):
                    await page.evaluate('window.scrollBy(0, 600)')
                    await asyncio.sleep(0.5)

                items = await page.evaluate("""() => {
                    const results = [];
                    const cards = document.querySelectorAll('[class*="RestaurantCard"], [class*="restaurant-card"], [data-testid*="restaurant"], a[href*="/menu/"]');
                    cards.forEach(c => {
                        const nameEl = c.querySelector('[class*="name"], h3, .RestaurantName');
                        const linkEl = c.tagName === 'A' ? c : c.querySelector('a[href*="/menu/"]');
                        const ratingEl = c.querySelector('[class*="rating"], [class*="star"]');
                        const name = nameEl ? nameEl.textContent.trim() : '';
                        const href = linkEl ? linkEl.href : '';
                        const rating = ratingEl ? ratingEl.textContent.trim() : '';
                        if (name && name.length > 2) results.push({ name, href, rating });
                    });
                    return results;
                }""")

                for item in items[:max_results]:
                    found.append({
                        'name': item.get('name', ''),
                        'phone': '',
                        'address': '',
                        'category': 'restaurant',
                        'website': item.get('href', ''),
                        'gmaps_url': '',
                        'lat': None,
                        'lng': None,
                        'distance_km': None,
                        'source': 'swiggy',
                        'scraped_at': datetime.now().isoformat(),
                    })

            except Exception as e:
                print(f'   ⚠️  Swiggy error: {e}')
            finally:
                await browser.close()

        print(f'   ✅ Swiggy: {len(found)} restaurants')
        return found

    # ── Commonfloor Scraper ─────────────────────────────────────────────

    async def scrape_commonfloor(self, query: str, location: str, max_results: int = 20) -> List[Dict]:
        """Scrape flat/property listings from commonfloor.com via Google search."""
        search_q = f'{query} commonfloor {location}'
        encoded = urllib.parse.quote(search_q)
        url = f'https://www.google.com/search?q={encoded}'

        print(f'\n🏠  Commonfloor (via Google): {search_q}')
        found = []
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False, args=['--disable-blink-features=AutomationControlled'])
            page = await browser.new_page()
            await page.add_init_script(STEALTH_SCRIPT)

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(3)

                # Get Google search results
                links = await page.evaluate("""() => {
                    const results = [];
                    const items = document.querySelectorAll('a[href*="commonfloor"]');
                    items.forEach(a => {
                        const href = a.href;
                        const title = a.textContent.trim();
                        if (title && title.length > 5) results.push({ title, href });
                    });
                    return results;
                }""")

                if not links:
                    print('   ⚠️  No commonfloor links found in Google search')
                    await browser.close()
                    return found

                # Use first relevant link
                target_url = links[0]['href']
                # Clean google redirect
                m = re.search(r'url=([^&]+)', target_url)
                if m:
                    target_url = urllib.parse.unquote(m.group(1))
                if not target_url.startswith('http'):
                    target_url = links[0]['href']

                print(f'   Opening: {target_url}')
                await page.goto(target_url, wait_until='domcontentloaded', timeout=45000)
                await asyncio.sleep(4)

                # Scroll to load
                for _ in range(5):
                    await page.evaluate('window.scrollBy(0, 500)')
                    await asyncio.sleep(0.5)

                # Extract listing details
                items = await page.evaluate("""() => {
                    const results = [];
                    // Commonfloor listing details
                    const titleEl = document.querySelector('h1, [class*="title"], [class*="heading"]');
                    const projectName = titleEl ? titleEl.textContent.trim() : '';

                    // Price
                    let price = '';
                    const priceEl = document.querySelector('[class*="price"], [class*="amount"], [class*="cost"]');
                    if (priceEl) price = priceEl.textContent.trim();

                    // Try to get individual flat listings on the page
                    const cards = document.querySelectorAll('[class*="listing"], [class*="unit"], [class*="flat"], [class*="card"]');
                    cards.forEach(c => {
                        const flatTitle = c.querySelector('[class*="title"], [class*="name"], [class*="type"]');
                        const flatPrice = c.querySelector('[class*="price"], [class*="amount"]');
                        const flatBhk = c.querySelector('[class*="bhk"], [class*="bed"], [class*="type"]');
                        const flatSize = c.querySelector('[class*="size"], [class*="area"], [class*="sqft"]');
                        const flatFloor = c.querySelector('[class*="floor"]');
                        const t = flatTitle ? flatTitle.textContent.trim() : '';
                        const p = flatPrice ? flatPrice.textContent.trim() : '';
                        const b = flatBhk ? flatBhk.textContent.trim() : '';
                        const s = flatSize ? flatSize.textContent.trim() : '';
                        const f = flatFloor ? flatFloor.textContent.trim() : '';
                        if (t && t.length > 3) {
                            results.push({ title: t, price: p || price, bhk: b, size: s, floor: f });
                        }
                    });

                    // If no individual listings, return project info as one result
                    if (results.length === 0 && projectName) {
                        results.push({ title: projectName, price, bhk: '', size: '', floor: '' });
                    }
                    return results;
                }""")

                for item in items[:max_results]:
                    found.append({
                        'flat_no': item.get('title', ''),
                        'project_name': item.get('title', ''),
                        'price': item.get('price', ''),
                        'bhk': item.get('bhk', ''),
                        'sqft': item.get('size', ''),
                        'listed_by': item.get('floor', ''),
                        'source_url': page.url,
                        'source_website': 'commonfloor',
                    })

            except Exception as e:
                print(f'   ⚠️  Commonfloor error: {e}')
            finally:
                await browser.close()

        print(f'   ✅ Commonfloor: {len(found)} listings')
        return found

    # ── Main entry ───────────────────────────────────────────────────────

    async def search(self, query: str, location: str = '', radius_km: int = 0,
                     max_results: int = 50, sources: List[str] = None,
                     center_lat: float = None, center_lng: float = None,
                     property_sources: List[str] = None) -> Dict:
        """
        Run search across available sources.
        Returns dict with 'businesses' and 'properties' keys.
        """
        if sources is None:
            sources = ['google_maps']

        businesses = []
        properties = []

        for source in sources:
            if len(businesses) >= max_results:
                break
            if source == 'google_maps':
                results = await self.scrape_google_maps(
                    query, location,
                    max_results=max_results - len(businesses),
                    center_lat=center_lat, center_lng=center_lng,
                    radius_km=radius_km,
                )
                businesses.extend(results)
            elif source == 'zomato':
                results = await self.scrape_zomato(query, location, max_results - len(businesses))
                businesses.extend(results)
            elif source == 'swiggy':
                results = await self.scrape_swiggy(query, location, max_results - len(businesses))
                businesses.extend(results)

        # Property site scraping
        if property_sources and businesses:
            for prop_source in property_sources:
                for biz in businesses[:5]:  # Limit to first 5 businesses
                    q = biz.get('name', query)
                    loc = location or 'bangalore'
                    if prop_source == 'commonfloor':
                        res = await self.scrape_commonfloor(q, loc, max_results=5)
                    else:
                        continue
                    for r in res:
                        r['business_name'] = q
                        r['business_address'] = biz.get('address', '')
                    properties.extend(res)

        return {
            'businesses': businesses,
            'properties': properties,
        }

    def export_csv(self, results: List[Dict], filename: str):
        if not results:
            print('   ⚠️  Nothing to export')
            return
        fieldnames = ['name', 'phone', 'address', 'category',
                       'website', 'gmaps_url', 'lat', 'lng', 'distance_km',
                       'source', 'scraped_at']
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(results)
        print(f'\n✅ Saved {len(results)} businesses → {filename}')
        print(f'   With phones: {sum(1 for r in results if r.get("phone"))}')
        print(f'   With coords: {sum(1 for r in results if r.get("lat"))}')
        print(f'   With distance: {sum(1 for r in results if r.get("distance_km"))}')


# ── Main (standalone) ────────────────────────────────────────────────────────

async def main():
    print('=' * 65)
    print('🚀  Business Scraper')
    print('=' * 65)

    mode = input('\nURL-based search? (y/n): ').strip().lower()
    center_lat = center_lng = None
    radius_km = 0

    if mode == 'y':
        gmaps_url = input('Google Maps URL: ').strip()
        coords = parse_gmaps_url(gmaps_url)
        if coords:
            center_lat, center_lng = coords
            print(f'   Center: {center_lat}, {center_lng}')
        try:
            radius_km = float(input('Search radius (km): ').strip() or '5')
        except ValueError:
            radius_km = 5

    query = input('\nSearch query (e.g. "apartments", "restaurants"): ').strip() or 'apartments'
    location = input('Location (e.g. "yelahanka bangalore"): ').strip() or 'bangalore'

    try:
        max_res = int(input('Max results: ').strip() or '30')
    except ValueError:
        max_res = 30

    prop_sources_input = input('Property sources (commonfloor — or none): ').strip()
    prop_sources = [s.strip() for s in prop_sources_input.split(',') if s.strip()] if prop_sources_input else []

    scraper = BusinessScraper()
    result = await scraper.search(
        query, location, radius_km=radius_km,
        max_results=max_res,
        center_lat=center_lat, center_lng=center_lng,
        property_sources=prop_sources,
    )

    businesses = result.get('businesses', [])
    properties = result.get('properties', [])

    if businesses:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M')
        filename = f'output/businesses_{timestamp}.csv'
        scraper.export_csv(businesses, filename)

        print(f'\n📊 Businesses: {len(businesses)}')
        for r in businesses[:10]:
            phone_tag = f'📞 {r["phone"]}' if r.get('phone') else 'no phone'
            dist_tag = f' 📍{r["distance_km"]}km' if r.get('distance_km') else ''
            print(f'   {r["name"][:30]:30s} | {phone_tag}{dist_tag}')
        if len(businesses) > 10:
            print(f'   ... and {len(businesses) - 10} more')

    if properties:
        print(f'\n🏠  Properties: {len(properties)}')
        for r in properties[:10]:
            print(f'   {r.get("project_name", "")[:30]:30s} | {r.get("price", "")[:15]:15s} | {r["source_website"]}')

    print('\n🎉 Done!')


if __name__ == '__main__':
    asyncio.run(main())
