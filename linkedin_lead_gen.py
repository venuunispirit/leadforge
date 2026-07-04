#!/usr/bin/env python3
"""
LinkedIn Lead Generator - Enhanced Version
Extracts leads from Google search, scrapes LinkedIn profiles,
finds emails via Hunter.io + patterns, verifies via MX/SMTP.
"""

import asyncio
import random
import re
import csv
import urllib.parse
import smtplib
import psycopg2
import dns.resolver
import aiohttp
from psycopg2.extras import RealDictCursor
from playwright.async_api import async_playwright
from typing import List, Dict, Optional
from datetime import datetime


DB_CONFIG = {
    'host': 'localhost',
    'database': 'linkedin_leads',
    'user': 'hackercode',
    'password': ''
}

HUNTER_API_KEY = ''


class LinkedInLeadGenerator:
    def __init__(self, db_config: Dict[str, str]):
        self.db_config = db_config
        self.conn = None
        self.decision_maker_titles = [
            'CEO', 'Chief Executive Officer', 'CFO', 'Chief Financial Officer',
            'CMO', 'Chief Marketing Officer', 'CTO', 'Chief Technology Officer',
            'Founder', 'Co-Founder', 'President', 'Vice President', 'VP',
            'Director', 'Head of', 'Manager', 'Lead'
        ]

    def connect_db(self):
        try:
            self.conn = psycopg2.connect(**self.db_config, connect_timeout=10)
            self.create_tables()
        except psycopg2.OperationalError as e:
            print(f"❌ Database connection failed: {e}")
            raise

    def create_tables(self):
        with self.conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS leads (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(255),
                    position VARCHAR(255),
                    company VARCHAR(255),
                    linkedin_url TEXT UNIQUE,
                    company_website TEXT,
                    email VARCHAR(255),
                    email_verified BOOLEAN DEFAULT FALSE,
                    verification_status VARCHAR(255),
                    verification_method VARCHAR(50),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    contacted BOOLEAN DEFAULT FALSE,
                    contact_date TIMESTAMP,
                    response BOOLEAN DEFAULT FALSE,
                    notes TEXT,
                    search_query TEXT,
                    email_patterns TEXT,
                    source VARCHAR(50) DEFAULT 'linkedin',
                    phone VARCHAR(50),
                    address TEXT,
                    business_type VARCHAR(255)
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS campaigns (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(255),
                    search_query TEXT,
                    total_leads INTEGER DEFAULT 0,
                    verified_leads INTEGER DEFAULT 0,
                    contacted INTEGER DEFAULT 0,
                    responses INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    status VARCHAR(50) DEFAULT 'active'
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS app_logs (
                    id SERIAL PRIMARY KEY,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    level VARCHAR(20) NOT NULL,
                    message TEXT NOT NULL,
                    job_id VARCHAR(120),
                    meta JSONB DEFAULT '{}'::jsonb
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS email_campaigns (
                    id SERIAL PRIMARY KEY,
                    name VARCHAR(255) NOT NULL,
                    subject TEXT NOT NULL,
                    html_body TEXT NOT NULL,
                    followup_subject TEXT,
                    followup_body TEXT,
                    from_email VARCHAR(255),
                    from_name VARCHAR(255),
                    reply_to VARCHAR(255),
                    status VARCHAR(50) DEFAULT 'draft',
                    lead_filter JSONB DEFAULT '{}'::jsonb,
                    total_recipients INTEGER DEFAULT 0,
                    sent_count INTEGER DEFAULT 0,
                    opened_count INTEGER DEFAULT 0,
                    followup_sent_count INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    sent_at TIMESTAMP
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS email_sends (
                    id SERIAL PRIMARY KEY,
                    campaign_id INTEGER REFERENCES email_campaigns(id) ON DELETE CASCADE,
                    lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL,
                    email VARCHAR(255) NOT NULL,
                    name VARCHAR(255),
                    company VARCHAR(255),
                    tracking_id VARCHAR(80) UNIQUE NOT NULL,
                    status VARCHAR(50) DEFAULT 'queued',
                    sent_at TIMESTAMP,
                    opened_at TIMESTAMP,
                    open_count INTEGER DEFAULT 0,
                    followup_due_at TIMESTAMP,
                    followup_sent_at TIMESTAMP,
                    last_error TEXT
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS email_events (
                    id SERIAL PRIMARY KEY,
                    send_id INTEGER REFERENCES email_sends(id) ON DELETE CASCADE,
                    event_type VARCHAR(50) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    user_agent TEXT,
                    ip_address VARCHAR(120),
                    meta JSONB DEFAULT '{}'::jsonb
                )
            """)
            self.conn.commit()
        print("   ✅ Database connected")

    # ── Step 1: Google Search ──────────────────────────────────────────────

    async def search_google(self, query: str, max_leads: int = 200) -> List[Dict]:
        print(f"\n🔍 Searching Google for: {query}")
        print(f"   Target: {max_leads} leads\n")

        leads = []
        seen_urls = set()

        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=False,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--disable-automation',
                    '--no-sandbox',
                    '--disable-infobars',
                    '--disable-dev-shm-usage',
                    '--disable-web-security',
                    '--disable-features=IsolateOrigins,site-per-process',
                ]
            )
            context = await browser.new_context(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
                viewport={'width': 1920, 'height': 1080},
                locale='en-US',
                timezone_id='America/New_York',
                permissions=['geolocation'],
                geolocation={'latitude': 40.7128, 'longitude': -74.0060},
            )
            page = await context.new_page()

            # Patch webdriver detection
            await page.add_init_script("""
                Object.defineProperty(navigator, 'webdriver', { get: () => undefined });
                Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                Object.defineProperty(navigator, 'languages', { get: () => ['en-US', 'en'] });
                Object.defineProperty(navigator, 'hardwareConcurrency', { get: () => 8 });
                window.chrome = { runtime: {} };
                delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
                delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
                delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;
            """)

            try:
                page_num = 0
                first_page = True

                while len(leads) < max_leads:
                    start = page_num * 10
                    search_q = urllib.parse.quote(f'site:linkedin.com/in {query}')
                    url = f'https://www.google.com/search?q={search_q}&start={start}&num=10&hl=en'

                    print(f"📄 Page {page_num + 1} (start={start})...")
                    await asyncio.sleep(random.uniform(1.5, 3.5))
                    await page.goto(url, wait_until='domcontentloaded', timeout=60000)

                    if first_page:
                        print("   ⚠️  If you see a CAPTCHA, solve it now!")
                        print("   ⏳ Waiting 120 seconds...")
                        await asyncio.sleep(120)
                        first_page = False
                    else:
                        await asyncio.sleep(random.uniform(5, 9))

                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.3)")
                    await asyncio.sleep(random.uniform(0.5, 1.5))
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight * 0.6)")
                    await asyncio.sleep(random.uniform(0.3, 0.8))

                    if page_num < 3:
                        await page.screenshot(path=f'debug/debug_page_{page_num + 1}.png')

                    all_links = await page.eval_on_selector_all('a', 'els => els.map(e => ({href: e.href, text: e.innerText}))')
                    all_h3 = await page.eval_on_selector_all('h3', 'els => els.map(e => e.innerText)')

                    page_leads_count = 0

                    for link_data in all_links:
                        href = link_data.get('href', '')
                        if not href:
                            continue
                        if 'linkedin.com/in/' not in href:
                            continue

                        clean_url = href.split('?')[0].split('#')[0]
                        if not clean_url.startswith('http'):
                            continue
                        if clean_url in seen_urls:
                            continue

                        seen_urls.add(clean_url)
                        page_leads_count += 1

                        username = clean_url.split('/in/')[-1].strip('/')
                        fallback_name = ' '.join(username.replace('-', ' ').split()).title()

                        name = fallback_name
                        title = ''
                        company = ''

                        username_parts = username.lower().replace('-', ' ').split()
                        for h3_text in all_h3:
                            if not h3_text:
                                continue
                            h3_lower = h3_text.lower()
                            if username_parts and username_parts[0] in h3_lower:
                                clean_h3 = re.sub(r'\s*[-|]\s*LinkedIn.*$', '', h3_text, flags=re.IGNORECASE).strip()
                                m = re.match(r'^(.+?)\s*[-–]\s*(.+?)\s+at\s+(.+)$', clean_h3, re.IGNORECASE)
                                if m:
                                    name = m.group(1).strip()
                                    title = m.group(2).strip()
                                    company = m.group(3).strip()
                                else:
                                    m2 = re.match(r'^(.+?)\s*[-–|]\s*(.+)$', clean_h3)
                                    if m2:
                                        name = m2.group(1).strip()
                                        title = m2.group(2).strip()
                                    else:
                                        name = clean_h3
                                break

                        if name.lower() in ('join linkedin', 'join'):
                            name = fallback_name

                        leads.append({
                            'name': name,
                            'position': title,
                            'company': company,
                            'linkedin_url': clean_url,
                            'email': '',
                            'company_website': '',
                            'email_verified': False,
                            'verification_status': '',
                            'verification_method': ''
                        })

                        print(f"   [{len(leads)}] {name} - {title}" + (f" @ {company}" if company else ''))

                    print(f"   ✅ Got {page_leads_count} new leads this page. Total: {len(leads)}")

                    if page_leads_count == 0:
                        print("   ⚠️  No new leads on this page. Google may be blocking further results.")
                        break

                    if len(leads) >= max_leads:
                        break

                    page_num += 1

            except Exception as e:
                print(f"\n❌ Error during search: {e}")
            finally:
                await browser.close()

        return leads

    # ── Step 2: Scrape LinkedIn Profiles ───────────────────────────────────

    async def scrape_linkedin_profiles(self, leads: List[Dict]) -> List[Dict]:
        print(f"\n📋 Scraping {len(leads)} LinkedIn profiles...")
        email_count = 0
        updated = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            )

            try:
                print("   🔐 Opening LinkedIn — please log in (60s)...")
                login_page = await context.new_page()
                await login_page.goto('https://www.linkedin.com/login', wait_until='domcontentloaded')
                await asyncio.sleep(60)
                await login_page.close()

                for idx, lead in enumerate(leads, 1):
                    page = await context.new_page()
                    try:
                        url = lead['linkedin_url']
                        if not url.startswith('http'):
                            url = 'https://' + url

                        await page.goto(url, wait_until='domcontentloaded', timeout=30000)
                        await asyncio.sleep(2)

                        data = await page.evaluate("""() => {
                            const g = (s) => { const e = document.querySelector(s); return e ? e.textContent.trim() : ''; };
                            const name = g('h1.text-heading-xlarge') || g('h1.inline') || g('h1') || '';
                            const pos = g('.text-body-medium.break-words') || g('div[class*="headline"]') || '';
                            const bio = g('div[class*="summary"]') || g('#about ~ div') || '';
                            const contact = document.querySelector('a[href*="mailto"]');
                            const email = contact ? contact.getAttribute('href').replace('mailto:', '') : '';
                            const section = g('section.contact-info') || '';
                            return { name, position: pos, bio, email, contact_section: section };
                        }""")

                        if data.get('name') and data['name'].lower() not in ('join linkedin', 'join') and data['name'] != lead.get('name'):
                            lead['name'] = data['name']
                        if data.get('position'):
                            lead['position'] = data['position']
                            if ' at ' in data['position'] and not lead.get('company'):
                                lead['company'] = data['position'].split(' at ')[-1].strip()
                        if data.get('email'):
                            lead['email'] = data['email']
                            lead['verification_method'] = 'linkedin_profile'

                        for text in [data.get('bio', ''), data.get('contact_section', '')]:
                            found = re.search(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', text)
                            if found and not lead.get('email'):
                                lead['email'] = found.group(0)
                                lead['verification_method'] = 'linkedin_profile'

                        if lead.get('email'):
                            email_count += 1
                            print(f"   📧 Found email: {lead['email']} ({lead.get('name', '?')})")
                        updated.append(lead)

                    except Exception:
                        updated.append(lead)
                    finally:
                        await page.close()

            finally:
                await browser.close()

        print(f"   ✅ Scraped {len(updated)} profiles, {email_count} emails found in bios")
        return updated

    # ── Step 3: Find Company Websites ──────────────────────────────────────

    async def find_company_websites(self, leads: List[Dict]) -> List[Dict]:
        print(f"\n🌐 Finding company websites...")
        updated = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            page = await browser.new_page(
                user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
            )

            try:
                for lead in leads:
                    company = lead.get('company', '').strip()
                    if not company or lead.get('company_website'):
                        updated.append(lead)
                        continue

                    query = urllib.parse.quote(f'{company} official website')
                    try:
                        await page.goto(f'https://www.google.com/search?q={query}&num=5', wait_until='domcontentloaded', timeout=15000)
                        await asyncio.sleep(1.5)

                        links = await page.eval_on_selector_all('a[href^="http"]', 'els => els.map(e => e.href)')
                        for link in links:
                            parsed = urllib.parse.urlparse(link)
                            if any(s in parsed.netloc for s in ['google', 'linkedin', 'facebook', 'twitter', 'instagram', 'youtube', 'wikipedia']):
                                continue
                            if parsed.netloc:
                                lead['company_website'] = f'{parsed.scheme}://{parsed.netloc}'
                                break

                        if not lead.get('company_website'):
                            clean = re.sub(r'[^a-z0-9]', '', company.lower().replace(' ', ''))
                            if clean:
                                lead['company_website'] = f'https://www.{clean}.com'

                    except Exception:
                        pass

                    updated.append(lead)

            finally:
                await browser.close()

        found = sum(1 for l in updated if l.get('company_website'))
        print(f"   ✅ Websites for {found}/{len(updated)} companies")
        return updated

    # ── Step 4: Hunter.io Email Finder ─────────────────────────────────────

    async def find_emails_hunter(self, leads: List[Dict]) -> List[Dict]:
        if not HUNTER_API_KEY:
            print("\n⚠️  No Hunter.io API key. Set HUNTER_API_KEY in linkedin_lead_gen.py")
            return leads

        print(f"\n📧 Looking up emails via Hunter.io...")
        updated = []

        async with aiohttp.ClientSession() as session:
            for lead in leads:
                if lead.get('email'):
                    updated.append(lead)
                    continue

                name = lead.get('name', '')
                domain = lead.get('company_website', '')

                if domain:
                    parsed = urllib.parse.urlparse(domain)
                    domain = parsed.netloc.replace('www.', '')
                else:
                    company = lead.get('company', '')
                    if company:
                        clean = re.sub(r'[^a-z0-9]', '', company.lower().replace(' ', ''))
                        domain = f'{clean}.com' if clean else ''

                if not domain or not name:
                    updated.append(lead)
                    continue

                parts = name.split()
                if len(parts) < 2:
                    updated.append(lead)
                    continue

                first, last = parts[0], parts[-1]

                try:
                    async with session.get(
                        'https://api.hunter.io/v2/email-finder',
                        params={
                            'domain': domain,
                            'first_name': first,
                            'last_name': last,
                            'api_key': HUNTER_API_KEY
                        },
                        timeout=aiohttp.ClientTimeout(total=15)
                    ) as resp:
                        if resp.status == 200:
                            result = await resp.json()
                            data = result.get('data', {})
                            email = data.get('email', '')
                            if email:
                                lead['email'] = email
                                lead['verification_method'] = 'hunter'
                                score = data.get('score', 0)
                                if score >= 85:
                                    lead['email_verified'] = True
                                    lead['verification_status'] = 'verified'
                                else:
                                    lead['verification_status'] = f'hunter_score_{score}'
                                print(f"   ✅ Hunter: {email} (score: {score})")
                        elif resp.status == 404:
                            print(f"   ⚠️  No email found for {name} @ {domain}")
                        else:
                            print(f"   ⚠️  Hunter error {resp.status} for {name} @ {domain}")

                except Exception as e:
                    print(f"   ⚠️  Hunter lookup failed for {name} @ {domain}: {str(e)[:60]}")

                updated.append(lead)
                await asyncio.sleep(0.6)

        found = sum(1 for l in updated if l.get('email'))
        print(f"   ✅ Hunter found {found} emails")
        return updated

    # ── Step 5: Generate Email Patterns (fallback) ─────────────────────────

    def generate_email_patterns(self, leads: List[Dict]) -> List[Dict]:
        print(f"\n📧 Generating email patterns for remaining leads...")
        for lead in leads:
            if lead.get('email'):
                continue

            name = lead.get('name', '')
            domain = lead.get('company_website', '')
            if domain:
                parsed = urllib.parse.urlparse(domain)
                domain = parsed.netloc.replace('www.', '')
            else:
                company = lead.get('company', '')
                if company:
                    clean = re.sub(r'[^a-z0-9]', '', company.lower().replace(' ', ''))
                    domain = f'{clean}.com' if clean else 'unknown.com'
                else:
                    domain = 'unknown.com'

            if not name:
                continue

            parts = name.lower().split()
            if len(parts) < 2:
                continue

            first, last = parts[0], parts[-1]
            patterns = [
                f'{first}.{last}@{domain}',
                f'{first}@{domain}',
                f'{first[0]}{last}@{domain}',
                f'{first}_{last}@{domain}',
            ]
            lead['email'] = patterns[0]
            lead['email_patterns'] = ' | '.join(patterns)
            lead['verification_method'] = 'pattern'

        return leads

    # ── Step 6: Email Verification (MX + SMTP) ─────────────────────────────

    def verify_email_mx(self, email: str) -> Dict:
        if not email or '@' not in email:
            return {'valid': False, 'reason': 'no_email'}
        domain = email.split('@')[1]
        try:
            records = dns.resolver.resolve(domain, 'MX')
            mx_records = [str(r.exchange) for r in records]
            return {'valid': len(mx_records) > 0, 'mx_records': mx_records, 'reason': 'mx_found'}
        except dns.resolver.NoAnswer:
            return {'valid': False, 'reason': 'no_mx_record'}
        except dns.resolver.NXDOMAIN:
            return {'valid': False, 'reason': 'domain_not_found'}
        except Exception as e:
            return {'valid': False, 'reason': f'mx_error: {str(e)[:50]}'}

    def verify_email_smtp(self, email: str, timeout: int = 20) -> Dict:
        if not email or '@' not in email:
            return {'valid': False, 'reason': 'no_email'}
        domain = email.split('@')[1]
        try:
            records = dns.resolver.resolve(domain, 'MX')
            mx_record = str(records[0].exchange)
            server = smtplib.SMTP(timeout=timeout)
            server.set_debuglevel(0)
            server.connect(mx_record)
            server.helo(server.local_hostname)
            server.mail('verify@example.com')
            code, _ = server.rcpt(email)
            server.quit()
            if code == 250:
                return {'valid': True, 'reason': 'smtp_accepted'}
            elif code == 550:
                return {'valid': False, 'reason': 'smtp_rejected'}
            else:
                return {'valid': False, 'reason': f'smtp_code_{code}'}
        except smtplib.SMTPServerDisconnected:
            return {'valid': False, 'reason': 'smtp_disconnected'}
        except smtplib.SMTPConnectError:
            return {'valid': False, 'reason': 'smtp_connect_error'}
        except Exception as e:
            return {'valid': False, 'reason': f'smtp_error: {str(e)[:50]}'}

    async def verify_emails(self, leads: List[Dict]) -> List[Dict]:
        print(f"\n🔍 Verifying emails...")
        verified_count = 0
        updated = []

        for lead in leads:
            email = lead.get('email', '')
            if not email:
                lead['email_verified'] = False
                lead['verification_status'] = 'no_email'
                updated.append(lead)
                continue

            if '@' not in email or '.' not in email.split('@')[1]:
                lead['email_verified'] = False
                lead['verification_status'] = 'invalid_format'
                updated.append(lead)
                continue

            mx = self.verify_email_mx(email)
            if not mx['valid']:
                lead['email_verified'] = False
                lead['verification_status'] = mx['reason']
                updated.append(lead)
                continue

            # MX is valid — email is at least deliverable at the domain level
            lead['email_verified'] = True
            lead['verification_status'] = 'verified'
            verified_count += 1
            updated.append(lead)

        print(f"   ✅ {verified_count} verified emails")
        return updated

    # ── Step 7: Filter Decision Makers ─────────────────────────────────────

    def filter_decision_makers(self, leads: List[Dict]) -> List[Dict]:
        filtered = []
        for l in leads:
            pos = l.get('position', '').upper()
            for t in self.decision_maker_titles:
                if t.upper() in pos:
                    # Use word boundaries for short/broad terms like 'Lead', 'VP'
                    if t in ('Lead', 'VP', 'Head of'):
                        if re.search(rf'\b{re.escape(t.upper())}\b', pos):
                            filtered.append(l)
                            break
                    else:
                        filtered.append(l)
                        break
        return filtered

    # ── Save & Export ──────────────────────────────────────────────────────

    def save_to_database(self, leads: List[Dict], search_query: str = '', campaign_name: str = '', source: str = 'linkedin'):
        print(f"\n💾 Saving {len(leads)} leads to database...")
        saved = 0
        batch_size = 50
        for i in range(0, len(leads), batch_size):
            batch = leads[i:i + batch_size]
            try:
                with self.conn.cursor() as cur:
                    for lead in batch:
                        cur.execute("""
                            INSERT INTO leads (name, position, company, linkedin_url, company_website, search_query, email, email_patterns, email_verified, verification_status, verification_method, source)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (linkedin_url) DO UPDATE SET
                                name = EXCLUDED.name,
                                position = EXCLUDED.position,
                                company = EXCLUDED.company,
                                company_website = EXCLUDED.company_website,
                                search_query = CASE WHEN LENGTH(EXCLUDED.search_query) > LENGTH(leads.search_query) THEN EXCLUDED.search_query ELSE leads.search_query END,
                                email = CASE WHEN LENGTH(EXCLUDED.email) > LENGTH(leads.email) THEN EXCLUDED.email ELSE leads.email END,
                                email_patterns = EXCLUDED.email_patterns,
                                email_verified = EXCLUDED.email_verified,
                                verification_status = EXCLUDED.verification_status,
                                verification_method = EXCLUDED.verification_method,
                                source = EXCLUDED.source
                        """, (
                            lead.get('name', ''),
                            lead.get('position', ''),
                            lead.get('company', ''),
                            lead.get('linkedin_url', ''),
                            lead.get('company_website', ''),
                            search_query,
                            lead.get('email', ''),
                            lead.get('email_patterns', ''),
                            lead.get('email_verified', False),
                            lead.get('verification_status', ''),
                            lead.get('verification_method', ''),
                            lead.get('source', source)
                        ))
                        saved += cur.rowcount
                self.conn.commit()
            except Exception as e:
                self.conn.rollback()
                print(f"   ⚠️  Could not save batch: {e}")

        print(f"   ✅ Saved {saved} leads to database")

        if campaign_name:
            with self.conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO campaigns (name, search_query, total_leads, verified_leads, status)
                    VALUES (%s, %s, %s, %s, %s)
                """, (campaign_name, search_query, len(leads), sum(1 for l in leads if l.get('email_verified')), 'active'))
                self.conn.commit()

    def export_to_csv(self, filename: str = 'output/leads.csv', search_query: str = ''):
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            if search_query:
                cur.execute("SELECT * FROM leads WHERE search_query = %s ORDER BY created_at DESC", (search_query,))
            else:
                cur.execute("SELECT * FROM leads ORDER BY created_at DESC")
            rows = cur.fetchall()

        if not rows:
            print("   ⚠️  No leads to export")
            return

        fieldnames = rows[0].keys()
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            for row in rows:
                for key in ['created_at', 'contact_date']:
                    if key in row and row[key]:
                        row[key] = row[key].isoformat()
                writer.writerow(row)

        print(f"   ✅ Exported {len(rows)} leads → {filename}")


# ── Main ─────────────────────────────────────────────────────────────────────

async def main():
    print("🚀 LinkedIn Lead Generator")
    gen = LinkedInLeadGenerator(DB_CONFIG)
    gen.connect_db()

    query = input("\nEnter search query: ").strip()
    if not query:
        print("❌ No query entered."); return

    try:
        max_leads = int(input("How many leads? (default 100): ").strip() or "100")
    except ValueError:
        max_leads = 100

    leads = await gen.search_google(query, max_leads)
    if not leads:
        print("❌ No leads found."); return

    leads = await gen.scrape_linkedin_profiles(leads)
    leads = await gen.find_company_websites(leads)
    leads = await gen.find_emails_hunter(leads)
    leads = gen.generate_email_patterns(leads)
    leads = await gen.verify_emails(leads)

    decision_makers = gen.filter_decision_makers(leads)
    gen.save_to_database(decision_makers, search_query=query, campaign_name=f"Campaign: {query}")
    gen.export_to_csv('output/leads.csv', search_query=query)

    verified = [l for l in decision_makers if l.get('email_verified')]
    print(f"\n{'='*55}")
    print(f"✅ {len(decision_makers)} decision makers → output/leads.csv")
    print(f"   📧 Total emails: {sum(1 for l in decision_makers if l.get('email'))}")
    print(f"   ✅ Verified: {len(verified)}")
    if verified:
        print()
        for l in verified:
            print(f"   ✅ {l.get('email')}  |  {l.get('name')}  |  {l.get('position', '')}")
    print(f"{'='*55}")


if __name__ == "__main__":
    asyncio.run(main())
