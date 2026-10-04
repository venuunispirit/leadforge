import re
import ssl
import urllib.request
import urllib.parse
import urllib.error
from html.parser import HTMLParser
from collections import Counter
from urllib.parse import urlparse, urljoin

STOPWORDS = set('the a an and or of to in for on with is are was were this that it its as at by from be have has not your our we you they he she i his her their you\'re we\'re it\'s www com http https'.split())


class PageAnalyzer(HTMLParser):
    def __init__(self, base_url):
        super().__init__(convert_charrefs=True)
        self.base_url = base_url
        self.title = ''
        self.meta_description = ''
        self.meta_keywords = ''
        self.headings = {'h1': [], 'h2': [], 'h3': []}
        self.links = []
        self.images = 0
        self.text_chunks = []
        self._capture = None
        self._skip_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('script', 'style', 'noscript'):
            self._skip_depth += 1
        if tag == 'title':
            self._capture = 'title'
        elif tag == 'meta':
            name = (attrs.get('name') or '').lower()
            if name == 'description':
                self.meta_description = attrs.get('content', '').strip()
            elif name == 'keywords':
                self.meta_keywords = attrs.get('content', '').strip()
        elif tag in ('h1', 'h2', 'h3'):
            self._capture = tag
        elif tag == 'a' and attrs.get('href'):
            self.links.append(urljoin(self.base_url, attrs['href']))
        elif tag == 'img':
            self.images += 1

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self._skip_depth > 0:
            self._skip_depth -= 1
        if tag == self._capture:
            self._capture = None
        if tag in ('h1', 'h2', 'h3') and self._capture == tag:
            self._capture = None

    def handle_data(self, data):
        if self._skip_depth > 0:
            return
        text = data.strip()
        if not text:
            return
        if self._capture == 'title':
            self.title += text + ' '
        elif self._capture in ('h1', 'h2', 'h3'):
            self.headings[self._capture].append(text)
        else:
            self.text_chunks.append(text)


def fetch_page(url, timeout=15):
    if not urlparse(url).scheme:
        url = 'https://' + url
    req = urllib.request.Request(url, headers={
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml',
    })
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        charset = resp.headers.get_content_charset() or 'utf-8'
        body = resp.read().decode(charset, errors='replace')
        return url, body


def search_existing_backlinks(domain, keywords, max_queries=4, results_per_query=8):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return {'error': 'playwright not installed', 'queries': []}

    queries = [f'"{domain}"']
    for kw in (keywords or [])[: max_queries - 1]:
        queries.append(f'"{domain}" {kw}')

    found = []
    seen = set()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(locale='en-US', user_agent='Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36')
            page = ctx.new_page()
            for q in queries:
                try:
                    page.goto('https://www.bing.com/search?q=' + urllib.parse.quote(q) + '&count=10&setlang=en', timeout=20000, wait_until='domcontentloaded')
                    page.wait_for_timeout(1500)
                    items = page.eval_on_selector_all('li.b_algo h2 a', '''els => els.map(a => ({href: a.href, title: a.innerText}))''')
                    for it in items:
                        href = it['href']
                        if 'bing.com/ck/a' in href:
                            m = re.search(r'[?&]u=a1([^&]+)', href)
                            if m:
                                try:
                                    import base64
                                    href = base64.urlsafe_b64decode(urllib.parse.unquote(m.group(1)) + '==').decode('utf-8', 'replace')
                                except Exception:
                                    continue
                        host = urlparse(href).netloc.replace('www.', '')
                        if domain in host or href in seen:
                            continue
                        seen.add(href)
                        found.append({'title': it['title'], 'url': href, 'query': q})
                        if len([f for f in found if f['query'] == q]) >= results_per_query:
                            break
                except Exception:
                    continue
            browser.close()
    except Exception as e:
        return {'error': str(e), 'queries': queries, 'results': found}

    return {'queries': queries, 'results': found, 'count': len(found), 'source': 'Bing (Google blocks automated scraping)'}


def analyze_site(url):
    final_url, html = fetch_page(url)
    parser = PageAnalyzer(final_url)
    parser.feed(html)

    full_text = ' '.join(parser.text_chunks)
    words = re.findall(r"[a-zA-Z']{4,}", full_text.lower())
    top_keywords = [w for w, _ in Counter(w for w in words if w not in STOPWORDS).most_common(15)]

    host = urlparse(final_url).netloc
    internal_links = [l for l in parser.links if urlparse(l).netloc == host]
    external_links = [l for l in parser.links if urlparse(l).netloc and urlparse(l).netloc != host]

    analysis = {
        'url': final_url,
        'domain': host,
        'title': parser.title.strip(),
        'meta_description': parser.meta_description,
        'meta_keywords': parser.meta_keywords,
        'h1': parser.headings['h1'][:5],
        'h2': parser.headings['h2'][:10],
        'word_count': len(words),
        'images': parser.images,
        'internal_links': len(internal_links),
        'external_links': len(external_links),
        'top_keywords': top_keywords,
        'sample_text': ' '.join(parser.text_chunks)[:400],
    }
    analysis['backlinks'] = generate_backlinks(analysis)
    analysis['existing_backlinks'] = search_existing_backlinks(host, top_keywords)
    return analysis


def generate_backlinks(a):
    domain = a['domain']
    main_kw = a['top_keywords'][0] if a['top_keywords'] else domain
    topic = a['title'] or domain
    anchors = []
    for kw in a['top_keywords'][:5]:
        anchors.append(kw)
    anchors += [f"{main_kw} services", f"best {main_kw} site", domain]

    guest_posts = [f"Why {kw} is changing the industry" for kw in a['top_keywords'][1:4]]
    guest_posts += [f"A beginner's guide to {main_kw}", f"How {domain} solves {main_kw} problems"]

    return {
        'anchor_texts': anchors,
        'guest_post_titles': guest_posts,
        'directories': [
            {'name': 'Google Business Profile', 'note': 'Claim and verify listing; add website link.'},
            {'name': 'Bing Places', 'note': 'Free listing with website URL.'},
            {'name': 'Yelp', 'note': 'Business profile with website link.'},
            {'name': 'Crunchbase', 'note': 'Company profile with homepage link.'},
            {'name': 'Product Hunt', 'note': 'Launch page linking back to site.'},
            {'name': 'Indie Hackers / Reddit r/sideproject', 'note': 'Share launch posts with link.'},
        ],
        'social_profiles': [
            'LinkedIn company page', 'Twitter/X bio link', 'YouTube channel "About"',
            'Instagram bio', 'GitHub organization profile', 'Medium author bio',
        ],
        'forum_comment_template': (
            f"Great point about {main_kw}. We covered a related angle on our site "
            f"({domain}) — thought it might add perspective here."
        ),
        'outreach_pitch': (
            f"Subject: Quick idea for your {main_kw} post\n\nHi,\n\nI read your content on {main_kw} on {topic}. "
            f"We recently published a detailed resource on {main_kw} that your readers might find useful: {a['url']}\n\n"
            "Would you consider linking to it as an additional resource? Happy to share our stats with you.\n\nBest regards"
        ),
        'recommended_target_pages': a['h2'][:5] or [a['url']],
    }
