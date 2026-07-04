#!/usr/bin/env python3
"""
Instagram Influencer Scraper - Enhanced Multi-Strategy Version
Finds micro/nano influencers via multiple Google query variations + hashtag pages
"""

import asyncio
import re
import csv
import os
import random
import urllib.parse
from playwright.async_api import async_playwright
from typing import List, Dict, Optional, Set
from datetime import datetime


# ─── CONFIG ──────────────────────────────────────────────────────────────────

# All the different ways to ask Google for the same thing.
# More variety = more unique results.
QUERY_TEMPLATES = [
    'site:instagram.com {topic} {location}',
    'site:instagram.com "{topic}" "{location}"',
    'site:instagram.com {topic} {location} micro influencer',
    'site:instagram.com {topic} {location} fitness blogger',
    'site:instagram.com {topic} {location} personal trainer',
    'site:instagram.com {topic} {location} gym',
    'site:instagram.com {topic} {location} workout',
    'site:instagram.com {topic} {location} transformation',
    'site:instagram.com {topic} {location} diet nutrition',
    'site:instagram.com {topic} {location} weight loss',
    'site:instagram.com {topic} {location} yoga',
    'site:instagram.com {topic} {location} bodybuilding',
    'site:instagram.com {topic} {location} crossfit',
    'site:instagram.com {topic} {location} zumba',
    'site:instagram.com {topic} {location} marathon runner',
    'site:instagram.com {topic} {location} health wellness',
    'site:instagram.com {topic} {location} dietitian',
    'site:instagram.com {topic} {location} nutritionist',
    'site:instagram.com {topic} {location} coach',
    # Kannada / regional angle to find more Bengaluru-specific accounts
    'site:instagram.com fitness namma bangalore',
    'site:instagram.com fitness bengaluru',
    'site:instagram.com health coach bengaluru',
    'site:instagram.com gym trainer bengaluru',
]

# Instagram hashtag pages to crawl for more usernames
HASHTAG_PAGES = [
    'bangalorefitness',
    'bangaloreyoga',
    'bangaloregym',
    'bengalurufitness',
    'bangalorefitnessblogger',
    'bangalorefit',
    'bangaloreworkout',
    'bangalorehealth',
    'bangaloretrainer',
    'bangalorepersonaltrainer',
    'bangalorenutrition',
    'bangalorerunners',
    'bangalorecrossfit',
    'bangaloreyogi',
    'fitnessbangalore',
    'gymsbangalore',
]

SKIP_USERNAMES = {
    'p', 'explore', 'reel', 'reels', 'stories', 'accounts',
    'direct', 'tv', 'about', 'legal', 'privacy', 'safety',
    'press', 'api', 'blog', 'jobs', 'help', 'ar', 'web',
    'support', 'lite', 'topics', 'features', 'tagged', 'mentions',
}

# ─── HELPERS ─────────────────────────────────────────────────────────────────

def parse_count(text: str) -> int:
    if not text:
        return 0
    text = text.strip().replace(',', '').replace(' ', '')
    try:
        if 'M' in text or 'm' in text:
            return int(float(text.lower().replace('m', '')) * 1_000_000)
        elif 'K' in text or 'k' in text:
            return int(float(text.lower().replace('k', '')) * 1_000)
        else:
            return int(float(text))
    except Exception:
        return 0


def extract_email(text: str) -> str:
    if not text:
        return ''
    match = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
    return match.group(0) if match else ''


def extract_usernames_from_html(html: str) -> List[str]:
    """Pull all instagram.com/<username> paths out of raw HTML."""
    raw = re.findall(
        r'https?://(?:www\.)?instagram\.com/([a-zA-Z0-9_.]{2,30})/?(?=["\s&<])',
        html
    )
    return [u for u in raw if u not in SKIP_USERNAMES and not u.startswith('_')]


# ─── SCRAPER ─────────────────────────────────────────────────────────────────

class InstagramScraper:

    def __init__(self):
        self.seen_usernames: Set[str] = set()

    # ── Google ──────────────────────────────────────────────────────────────

    async def google_search_query(
        self, query: str, page, label: str = '', pages: int = 5
    ) -> List[str]:
        """Run one Google query across `pages` result pages, return new usernames."""
        found = []
        encoded = urllib.parse.quote(query)

        for pg in range(pages):
            start = pg * 10
            url = f'https://www.google.com/search?q={encoded}&start={start}&num=10&hl=en'

            try:
                await page.goto(url, wait_until='domcontentloaded', timeout=30000)
            except Exception as e:
                print(f'      ⚠️  Navigation error: {e}')
                break

            # First page of first query: wait for possible CAPTCHA
            if pg == 0 and not self.seen_usernames:
                print('   ⚠️  Waiting 35 s — solve CAPTCHA if shown...')
                await asyncio.sleep(35)
                await page.screenshot(path='../debug/debug_instagram_google.png')
            else:
                # Human-like random delay between pages
                delay = random.uniform(8, 15)
                await asyncio.sleep(delay)

            html = await page.content()

            # Stop if Google ran out of results
            if 'did not match any documents' in html or 'No results found' in html:
                break

            new_on_page = []
            for username in extract_usernames_from_html(html):
                if username not in self.seen_usernames:
                    self.seen_usernames.add(username)
                    found.append(username)
                    new_on_page.append(username)

            if new_on_page:
                for u in new_on_page:
                    print(f'      + @{u}')
            else:
                break  # No new results → move on to next query

        return found

    async def search_all_queries(
        self, topic: str, location: str, page, max_usernames: int = 3000
    ) -> List[str]:
        """Iterate all query templates until we have enough usernames."""
        all_found = []

        for i, template in enumerate(QUERY_TEMPLATES, 1):
            if len(all_found) >= max_usernames:
                break

            query = template.format(topic=topic, location=location)
            print(f'\n  [{i}/{len(QUERY_TEMPLATES)}] Query: {query}')

            new = await self.google_search_query(query, page, label=query, pages=5)
            all_found.extend(new)
            print(f'      → {len(new)} new  |  total so far: {len(all_found)}')

            # Longer pause between separate query runs to look more human
            if new:
                delay = random.uniform(15, 25)
                print(f'      ⏸  Sleeping {delay:.0f}s before next query...')
                await asyncio.sleep(delay)

        return all_found

    # ── Hashtag pages ───────────────────────────────────────────────────────

    async def scrape_hashtag_page(self, page, hashtag: str) -> List[str]:
        """
        Visit instagram.com/explore/tags/<hashtag>/ and pull account handles
        from the post grid (works only when logged in).
        """
        url = f'https://www.instagram.com/explore/tags/{hashtag}/'
        found = []
        try:
            await page.goto(url, wait_until='domcontentloaded', timeout=25000)
            await asyncio.sleep(random.uniform(4, 7))

            html = await page.content()
            for username in extract_usernames_from_html(html):
                if username not in self.seen_usernames:
                    self.seen_usernames.add(username)
                    found.append(username)

            # Scroll a little to load more posts
            for _ in range(3):
                await page.evaluate('window.scrollBy(0, 800)')
                await asyncio.sleep(1.5)
                html2 = await page.content()
                for username in extract_usernames_from_html(html2):
                    if username not in self.seen_usernames:
                        self.seen_usernames.add(username)
                        found.append(username)

        except Exception as e:
            print(f'      ⚠️  Hashtag page error #{hashtag}: {e}')

        return found

    async def search_hashtags(self, page) -> List[str]:
        all_found = []
        for i, tag in enumerate(HASHTAG_PAGES, 1):
            print(f'\n  [{i}/{len(HASHTAG_PAGES)}] #{tag}')
            new = await self.scrape_hashtag_page(page, tag)
            all_found.extend(new)
            print(f'      → {len(new)} new  |  total so far: {len(self.seen_usernames)}')
            await asyncio.sleep(random.uniform(5, 10))
        return all_found

    # ── Instagram login ──────────────────────────────────────────────────────

    async def login_instagram(self, page):
        print('\n🔐 Opening Instagram login...')
        await page.goto(
            'https://www.instagram.com/accounts/login/', wait_until='domcontentloaded'
        )
        await asyncio.sleep(3)
        # Check if already logged in (session restored from storage state)
        if 'login' not in page.url and 'instagram.com' in page.url:
            print('   ✅ Already logged in (session restored)!')
            await asyncio.sleep(2)
            return
        print('   ⚠️  Log in to Instagram in the browser window!')
        print('   ⏳ Waiting up to 120 seconds...')
        for _ in range(120):
            await asyncio.sleep(1)
            if 'login' not in page.url and 'instagram.com' in page.url:
                print('   ✅ Logged in!')
                await asyncio.sleep(4)
                return
        print('   ⚠️  Timeout — continuing anyway')

    # ── Profile scraping ─────────────────────────────────────────────────────

    async def scrape_profile(
        self, page, username: str, source: str = ''
    ) -> Optional[Dict]:
        profile_url = f'https://www.instagram.com/{username}/'
        try:
            await page.goto(profile_url, wait_until='domcontentloaded', timeout=25000)
            await asyncio.sleep(random.uniform(2, 4))

            content = await page.content()
            if 'Page Not Found' in content or 'Sorry, this page' in content:
                return None

            data = await page.evaluate("""
                () => {
                    const getMeta = (prop) => {
                        const el = document.querySelector('meta[property="' + prop + '"]') ||
                                   document.querySelector('meta[name="' + prop + '"]');
                        return el ? el.getAttribute('content') : '';
                    };
                    return {
                        og_title:       getMeta('og:title'),
                        og_description: getMeta('og:description'),
                        page_text:      document.body.innerText.substring(0, 8000)
                    };
                }
            """)

            og_title  = data.get('og_title', '')
            og_desc   = data.get('og_description', '')
            page_text = data.get('page_text', '')

            # ── Full name
            full_name = ''
            nm = re.match(r'^(.+?)\s*\(@', og_title)
            if nm:
                full_name = nm.group(1).strip()
            else:
                full_name = re.sub(
                    r'\s*[•·|]\s*Instagram.*$', '', og_title, flags=re.IGNORECASE
                ).strip()

            # ── Followers / Following / Posts
            followers = following = post_count = 0
            fm = re.search(r'([\d,\.]+[KMkm]?)\s*Followers?', og_desc,   re.IGNORECASE)
            fi = re.search(r'([\d,\.]+[KMkm]?)\s*Following',  og_desc,   re.IGNORECASE)
            fp = re.search(r'([\d,\.]+[KMkm]?)\s*Posts?',     og_desc,   re.IGNORECASE)
            if fm: followers  = parse_count(fm.group(1))
            if fi: following  = parse_count(fi.group(1))
            if fp: post_count = parse_count(fp.group(1))

            # Fallback: page text
            if followers == 0:
                ft = re.search(r'([\d,\.]+[KMkm]?)\s*followers', page_text, re.IGNORECASE)
                if ft:
                    followers = parse_count(ft.group(1))

            # ── Bio
            bio = ''
            bm = re.search(r'Posts?\s*-\s*(.+)', og_desc, re.DOTALL)
            if bm:
                bio = bm.group(1).strip()[:500]

            # ── Email
            email = extract_email(bio) or extract_email(page_text)

            # ── Category keyword
            category = ''
            cat_m = re.search(
                r'(Blogger|Influencer|Coach|Artist|Entrepreneur|Creator|Brand|'
                r'Photographer|Fitness|Nutritionist|Chef|Designer|Actor|Model|'
                r'Musician|Stylist|Motivational Speaker|Content Creator|'
                r'Personal Trainer|Yoga|Gym|Athlete|Runner|Cyclist|Swimmer|'
                r'CrossFit|Pilates|Zumba|Dietitian|Wellness)[^\n]{0,80}',
                page_text, re.IGNORECASE
            )
            if cat_m:
                category = cat_m.group(0).strip()[:120]

            is_verified = 'Verified' in page_text
            is_business = any(
                w in page_text.lower()
                for w in ['professional account', 'business account', 'creator account']
            )

            return {
                'username':    username,
                'profile_url': profile_url,
                'full_name':   full_name,
                'followers':   followers,
                'following':   following,
                'post_count':  post_count,
                'email':       email,
                'bio':         bio,
                'category':    category,
                'is_verified': is_verified,
                'is_business': is_business,
                'source':      source,
                'scraped_at':  datetime.now().strftime('%Y-%m-%d %H:%M'),
            }

        except Exception as e:
            print(f'      ⚠️  Error @{username}: {str(e)[:80]}')
            return None

    # ── CSV export ───────────────────────────────────────────────────────────

    def export_csv(self, profiles: List[Dict], filename: str):
        if not profiles:
            print('   ⚠️  Nothing to export.')
            return

        fieldnames = [
            'username', 'profile_url', 'full_name', 'followers', 'following',
            'post_count', 'email', 'category', 'is_verified', 'is_business',
            'bio', 'source', 'scraped_at',
        ]
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(profiles)

        print(f'\n✅ Saved {len(profiles)} influencers → {filename}')
        print(f'   With emails:   {sum(1 for p in profiles if p.get("email"))}')
        print(f'   Verified:      {sum(1 for p in profiles if p.get("is_verified"))}')
        print(f'   Business accs: {sum(1 for p in profiles if p.get("is_business"))}')


# ─── MAIN ────────────────────────────────────────────────────────────────────

async def main():
    print('=' * 65)
    print('🚀  Instagram Influencer Scraper  |  Multi-strategy edition')
    print('=' * 65)

    scraper = InstagramScraper()

    print('\nExamples:')
    print('  topic=fitness  location=bangalore')
    print('  topic=food blogger  location=mumbai')
    print()

    topic    = input('Topic (e.g. fitness): ').strip() or 'fitness'
    location = input('Location (e.g. bangalore): ').strip() or 'bangalore'

    try:
        min_followers = int(input('Minimum followers (0 = no limit): ').strip() or '0')
        max_followers = int(input('Maximum followers (0 = no limit): ').strip() or '0')
        max_profiles  = int(input('How many influencers to collect? (default 100): ').strip() or '100')
    except ValueError:
        min_followers, max_followers, max_profiles = 0, 0, 100

    timestamp   = datetime.now().strftime('%Y%m%d_%H%M')
    output_file = f'instagram_influencers_{timestamp}.csv'
    all_profiles: List[Dict] = []
    storage_file = 'instagram_storage_state.json'

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=False)
        context = await browser.new_context(
            user_agent=(
                'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                'AppleWebKit/537.36 (KHTML, like Gecko) '
                'Chrome/124.0.0.0 Safari/537.36'
            ),
            storage_state=storage_file if os.path.exists(storage_file) else None
        )
        page = await context.new_page()

        # 1. Login
        await scraper.login_instagram(page)
        await context.storage_state(path=storage_file)
        print(f'   💾 Session saved to {storage_file}')

        # 2. Collect usernames via Google (all query variations)
        print('\n' + '─' * 55)
        print('PHASE 1 — Google search (multiple query variations)')
        print('─' * 55)
        google_usernames = await scraper.search_all_queries(
            topic, location, page, max_usernames=max_profiles * 5
        )
        print(f'\n  ✅ Google phase done: {len(google_usernames)} unique accounts')

        # 3. Collect usernames via hashtag pages (logged in)
        print('\n' + '─' * 55)
        print('PHASE 2 — Instagram hashtag pages')
        print('─' * 55)
        hashtag_usernames = await scraper.search_hashtags(page)
        print(f'\n  ✅ Hashtag phase done: {len(hashtag_usernames)} additional accounts')

        all_usernames = list(scraper.seen_usernames)
        print(f'\n  📋 Total unique usernames to visit: {len(all_usernames)}')

        # 4. Visit each profile and filter by follower count
        print('\n' + '─' * 55)
        print('PHASE 3 — Visiting profiles & applying follower filter')
        print('─' * 55)

        for idx, username in enumerate(all_usernames, 1):
            if len(all_profiles) >= max_profiles:
                print(f'\n  🎯 Reached target of {max_profiles} influencers!')
                break

            print(f'  [{idx}/{len(all_usernames)}] @{username} ...', end='  ')
            profile = await scraper.scrape_profile(page, username, f'{topic} {location}')

            if not profile:
                print('⏭  not found')
                continue

            f = profile['followers']

            if min_followers > 0 and f < min_followers:
                print(f'⏭  {f:,} < min {min_followers:,}')
                continue
            if max_followers > 0 and f > max_followers:
                print(f'⏭  {f:,} > max {max_followers:,}')
                continue

            email_tag = f'📧 {profile["email"]}' if profile['email'] else 'no email'
            print(f'✅  {profile["full_name"]} | {f:,} followers | {email_tag}')
            all_profiles.append(profile)

            # Save a rolling checkpoint every 20 profiles
            if len(all_profiles) % 20 == 0:
                scraper.export_csv(all_profiles, output_file)
                print(f'  💾 Checkpoint saved ({len(all_profiles)} profiles)')

            await asyncio.sleep(random.uniform(2, 4))

        await browser.close()
        await context.storage_state(path=storage_file)

    print(f'\n📊 Final count: {len(all_profiles)} influencers collected')
    scraper.export_csv(all_profiles, output_file)
    print(f'\n🎉 Done! Open  {output_file}')


if __name__ == '__main__':
    asyncio.run(main())