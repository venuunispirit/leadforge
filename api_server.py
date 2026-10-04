#!/usr/bin/env python3
"""
Flask API Backend for LinkedIn Lead Generation
Connects the web dashboard to the Python automation
"""

from flask import Flask, request, jsonify, send_file, Response, redirect
from flask_cors import CORS
import asyncio
import json
from datetime import datetime, timedelta
import psycopg2
from psycopg2.extras import RealDictCursor
from linkedin_lead_gen import LinkedInLeadGenerator
from maps_scraper import expand_search as maps_expand_search
from business_scraper import BusinessScraper, parse_gmaps_url, suggest_sources
from backlink_engine import analyze_site
import threading
import urllib.request
import urllib.error
import io
import csv
import os
import re
import smtplib
import ssl
import time
import uuid
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from urllib.parse import quote

app = Flask(__name__, static_folder='dist', static_url_path='')
CORS(app, origins=['http://localhost:5173', 'http://localhost:5174', 'http://localhost:8002', 'http://localhost:8080'])

DB_CONFIG = {
    'host': 'localhost',
    'database': 'linkedin_leads',
    'user': 'hackercode',
    'password': ''
}

active_jobs = {}
app_logs = []
log_lock = threading.Lock()
verify_lock = threading.Lock()
followup_worker_started = False
email_verify_state = {
    'last_id': 0,
    'processed': 0,
    'verified': 0,
    'failed': 0,
    'remaining': 0,
    'status': 'idle',
    'job_id': None,
    'started_at': None,
    'completed_at': None,
    'last_batch_size': 100,
}

# Simple in-memory rate limiter
rate_limit_data = {}
RATE_LIMIT_WINDOW = 60  # seconds
RATE_LIMIT_MAX = 30  # requests per window


def check_rate_limit(endpoint, max_requests=None):
    """Check if request is rate limited. Returns True if allowed."""
    max_requests = max_requests or RATE_LIMIT_MAX
    now = time.time()
    key = endpoint

    if key not in rate_limit_data:
        rate_limit_data[key] = []

    # Remove old entries
    rate_limit_data[key] = [t for t in rate_limit_data[key] if now - t < RATE_LIMIT_WINDOW]

    if len(rate_limit_data[key]) >= max_requests:
        return False

    rate_limit_data[key].append(now)
    return True

CHECKPOINT_FILE = 'verify_checkpoint.json'
SMTP_CONFIG_FILE = 'smtp_config.json'

def load_checkpoint():
    global email_verify_state
    if os.path.exists(CHECKPOINT_FILE):
        try:
            with open(CHECKPOINT_FILE, 'r') as f:
                data = json.load(f)
                email_verify_state['last_id'] = data.get('last_id', 0)
        except Exception as e:
            print(f"Error loading checkpoint: {e}")

def save_checkpoint():
    try:
        with open(CHECKPOINT_FILE, 'w') as f:
            json.dump({'last_id': email_verify_state['last_id']}, f)
    except Exception as e:
        print(f"Error saving checkpoint: {e}")

def load_smtp_config():
    if os.path.exists(SMTP_CONFIG_FILE):
        try:
            with open(SMTP_CONFIG_FILE, 'r') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading SMTP config: {e}")
    return {}

def save_smtp_config(config):
    try:
        with open(SMTP_CONFIG_FILE, 'w') as f:
            json.dump(config, f)
    except Exception as e:
        print(f"Error saving SMTP config: {e}")

load_checkpoint()

MAPS_API_KEY_FILE = 'maps_api_key.txt'

def load_maps_api_key():
    key = ''
    if os.path.exists(MAPS_API_KEY_FILE):
        with open(MAPS_API_KEY_FILE, 'r') as f:
            key = f.read().strip()
    env_key = os.environ.get('GOOGLE_MAPS_API_KEY', '')
    if env_key:
        key = env_key
    import maps_scraper
    maps_scraper.MAPBOX_ACCESS_TOKEN = key
    return key

maps_api_key = load_maps_api_key()

PUBLIC_BASE_URL = os.environ.get('PUBLIC_BASE_URL', 'http://localhost:8080')

EMAILFLOW_URL = os.environ.get('EMAILFLOW_URL', '')


def _emailflow_api(method, path, data=None):
    """Call the EmailFlow API. Returns empty dict if not configured."""
    if not EMAILFLOW_URL:
        return {}
    url = f'{EMAILFLOW_URL}{path}'
    try:
        req_data = json.dumps(data).encode() if data else None
        req = urllib.request.Request(url, data=req_data, method=method)
        req.add_header('Content-Type', 'application/json')
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())
    except Exception as e:
        log_event('warning', f'EmailFlow API error: {e}')
        return {}


TRACKING_PIXEL = (
    b'GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00'
    b'\xff\xff\xff!\xf9\x04\x01\x00\x00\x00\x00,'
    b'\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;'
)

EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')


def validate_email(email):
    """Validate email format. Returns True if valid."""
    if not email or not isinstance(email, str):
        return False
    return bool(EMAIL_REGEX.match(email.strip()))


def sanitize_input(value, max_length=500):
    """Sanitize string input - strip, limit length, remove null bytes."""
    if not value or not isinstance(value, str):
        return ''
    return value.strip()[:max_length].replace('\x00', '')


def get_db_connection():
    return psycopg2.connect(**DB_CONFIG, connect_timeout=10, options='-c statement_timeout=30000')


class DBConnection:
    """Context manager for database connections that ensures proper cleanup."""

    def __init__(self):
        self.conn = None

    def __enter__(self):
        self.conn = get_db_connection()
        ensure_app_tables(self.conn)
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.conn:
            try:
                if exc_type is None:
                    self.conn.commit()
                else:
                    self.conn.rollback()
            except Exception:
                pass
            finally:
                self.conn.close()
        return False


def log_event(level, message, job_id=None, meta=None):
    entry = {
        'ts': datetime.now().isoformat(),
        'level': level,
        'message': message,
        'job_id': job_id,
        'meta': meta or {}
    }
    with log_lock:
        app_logs.append(entry)
        if len(app_logs) > 500:
            app_logs[:] = app_logs[-500:]

    try:
        with DBConnection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO app_logs (level, message, job_id, meta) VALUES (%s, %s, %s, %s)",
                    (level, message, job_id, json.dumps(meta or {}))
                )
    except Exception:
        pass


def ensure_app_tables(conn):
    with conn.cursor() as cur:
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
        cur.execute("""
            CREATE TABLE IF NOT EXISTS property_listings (
                id SERIAL PRIMARY KEY,
                business_name TEXT,
                business_address TEXT,
                gmaps_url TEXT,
                phone VARCHAR(50),
                flat_no TEXT,
                project_name TEXT,
                price TEXT,
                bhk TEXT,
                sqft TEXT,
                listed_by TEXT,
                source_website VARCHAR(100),
                source_url TEXT,
                search_query TEXT,
                lat DOUBLE PRECISION,
                lng DOUBLE PRECISION,
                distance_km DOUBLE PRECISION,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
    conn.commit()
    # Add missing columns if table already exists
    for col, col_type in [
        ('phone', 'VARCHAR(50)'),
        ('address', 'TEXT'),
        ('business_type', 'VARCHAR(255)'),
        ('gmaps_url', 'TEXT'),
        ('lat', 'DOUBLE PRECISION'),
        ('lng', 'DOUBLE PRECISION'),
        ('distance_km', 'DOUBLE PRECISION'),
    ]:
        try:
            with conn.cursor() as cur:
                cur.execute(f"ALTER TABLE leads ADD COLUMN IF NOT EXISTS {col} {col_type}")
            conn.commit()
        except Exception:
            conn.rollback()


def smtp_settings_from_payload(data):
    smtp = data.get('smtp', {}) if data else {}
    saved = load_smtp_config()
    return {
        'host': smtp.get('host') or saved.get('host') or os.environ.get('SMTP_HOST', ''),
        'port': int(smtp.get('port') or saved.get('port') or os.environ.get('SMTP_PORT', 587)),
        'username': smtp.get('username') or saved.get('username') or os.environ.get('SMTP_USERNAME', ''),
        'password': smtp.get('password') or saved.get('password') or os.environ.get('SMTP_PASSWORD', ''),
        'use_tls': smtp.get('use_tls', saved.get('use_tls', os.environ.get('SMTP_USE_TLS', 'true').lower() != 'false')),
        'from_email': smtp.get('from_email') or saved.get('from_email') or os.environ.get('SMTP_FROM_EMAIL', ''),
        'from_name': smtp.get('from_name') or saved.get('from_name') or os.environ.get('SMTP_FROM_NAME', ''),
        'reply_to': smtp.get('reply_to') or saved.get('reply_to') or os.environ.get('SMTP_REPLY_TO', ''),
    }

@app.route('/api/settings/smtp', methods=['GET', 'POST'])
def smtp_settings_endpoint():
    if request.method == 'POST':
        data = request.json
        save_smtp_config(data)
        return jsonify({'success': True, 'message': 'SMTP settings saved'})
    else:
        return jsonify({'success': True, 'settings': load_smtp_config()})


@app.route('/api/settings/maps-key', methods=['GET', 'POST'])
def maps_key_endpoint():
    if request.method == 'POST':
        data = request.json
        key = (data or {}).get('key', '')
        with open(MAPS_API_KEY_FILE, 'w') as f:
            f.write(key)
        load_maps_api_key()
        return jsonify({'success': True, 'message': 'Maps API key saved'})
    else:
        return jsonify({'success': True, 'key': maps_api_key})



def render_template(text, lead, tracking_id=None):
    text = text or ''
    values = {
        'name': lead.get('name') or '',
        'first_name': (lead.get('name') or '').split(' ')[0],
        'company': lead.get('company') or '',
        'position': lead.get('position') or '',
        'email': lead.get('email') or '',
        'platform': lead.get('source') or '',
        'search_query': lead.get('search_query') or '',
        'tracking_id': tracking_id or '',
    }
    for key, value in values.items():
        text = text.replace('{' + key + '}', str(value))
    return text


def append_tracking_pixel(html_body, tracking_id):
    pixel = f'<img src="{PUBLIC_BASE_URL}/api/email/open/{quote(tracking_id)}" width="1" height="1" style="display:none" alt="">'
    return f'{html_body or ""}\n{pixel}'


def sanitize_email(addr):
    if not addr:
        return ''
    addr = addr.strip()
    return re.sub(r'[^\x00-\x7F]+', '', addr)


def send_smtp_email(settings, to_email, subject, html_body, text_body=''):
    to_email = sanitize_email(to_email)
    if not to_email or '@' not in to_email:
        raise Exception(f'Invalid email address: {to_email}')
    if not settings['host'] or not settings['from_email']:
        raise Exception('SMTP host and from email are required')

    msg = MIMEMultipart('alternative')
    sender_label = settings['from_email']
    if settings.get('from_name'):
        sender_label = f"{settings['from_name']} <{settings['from_email']}>"
    msg['From'] = sender_label
    msg['To'] = to_email
    msg['Subject'] = subject
    if settings.get('reply_to'):
        msg['Reply-To'] = settings['reply_to']
    msg.attach(MIMEText(text_body or re.sub('<[^<]+?>', '', html_body or ''), 'plain'))
    msg.attach(MIMEText(html_body or '', 'html'))

    if settings['use_tls']:
        server = smtplib.SMTP(settings['host'], settings['port'], timeout=30)
        server.starttls(context=ssl.create_default_context())
    else:
        server = smtplib.SMTP_SSL(settings['host'], settings['port'], timeout=30)
    try:
        if settings['username']:
            server.login(settings['username'], settings['password'])
        server.sendmail(settings['from_email'], [to_email], msg.as_string())
    finally:
        server.quit()


def fetch_selected_leads(conn, lead_selection):
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        sel_type = (lead_selection or {}).get('type', 'all_with_email')
        source = (lead_selection or {}).get('source')
        query_value = (lead_selection or {}).get('query')

        where = ["email IS NOT NULL", "email != ''"]
        params = []

        if sel_type == 'by_ids':
            ids = (lead_selection or {}).get('leadIds', [])
            if not ids:
                raise Exception('No lead IDs provided')
            placeholders = ','.join(['%s'] * len(ids))
            where.append(f"id IN ({placeholders})")
            params.extend(ids)
        elif sel_type == 'verified':
            where.append("email_verified = TRUE")
        elif sel_type == 'by_query':
            where.append("search_query = %s")
            params.append(query_value or '')

        if source and source != 'all':
            where.append("source = %s")
            params.append(source)

        cur.execute(f"SELECT * FROM leads WHERE {' AND '.join(where)} ORDER BY created_at DESC", params)
        return cur.fetchall()


@app.route('/')
def index():
    return send_file('frontend/dist/index.html')


@app.route('/<path:path>')
def catch_all(path):
    if path.startswith('api/'):
        return jsonify({'error': 'Not found'}), 404
    import os
    file_path = os.path.join(app.static_folder, path)
    if os.path.exists(file_path):
        return send_file(file_path)
    return send_file('frontend/dist/index.html')


@app.route('/api/backlink-creator', methods=['POST'])
def backlink_creator():
    try:
        data = request.json or {}
        url = (data.get('url') or '').strip()
        if not url:
            return jsonify({'success': False, 'error': 'URL is required'}), 400
        if not check_rate_limit('backlink-creator', 10):
            return jsonify({'success': False, 'error': 'Rate limit exceeded'}), 429
        analysis = analyze_site(url)
        log_event('info', f'Backlink analysis done for {analysis["url"]}')
        return jsonify({'success': True, 'analysis': analysis})
    except urllib.error.URLError as e:
        return jsonify({'success': False, 'error': f'Could not fetch URL: {e.reason}'}), 400
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/health', methods=['GET'])
def health_check():
    try:
        with DBConnection() as conn:
            return jsonify({
                'status': 'healthy',
                'database': 'connected',
                'timestamp': datetime.now().isoformat()
            })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'database': 'disconnected',
            'error': str(e)
        }), 500


@app.route('/api/campaigns', methods=['GET'])
def get_campaigns():
    try:
        with DBConnection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("SELECT * FROM campaigns ORDER BY created_at DESC")
                campaigns = cur.fetchall()

        for campaign in campaigns:
            campaign['created_at'] = campaign['created_at'].isoformat()

        return jsonify({'success': True, 'campaigns': campaigns})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/leads', methods=['GET'])
def get_leads():
    try:
        verified_only = request.args.get('verified', 'false').lower() == 'true'
        source = request.args.get('source', '')
        search_query = request.args.get('search_query', '')
        limit = int(request.args.get('limit', 100))

        with DBConnection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                query = "SELECT * FROM leads WHERE 1=1"
                params = []
                if verified_only:
                    query += " AND email_verified = TRUE"
                if source:
                    query += " AND source = %s"
                    params.append(source)
                if search_query:
                    query += " AND search_query = %s"
                    params.append(search_query)
                query += " ORDER BY created_at DESC LIMIT %s"
                params.append(limit)

                cur.execute(query, params)
                leads = cur.fetchall()

        for lead in leads:
            lead['created_at'] = lead['created_at'].isoformat()
            if lead['contact_date']:
                lead['contact_date'] = lead['contact_date'].isoformat()

        return jsonify({'success': True, 'count': len(leads), 'leads': leads})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/stats', methods=['GET'])
def get_stats():
    try:
        with DBConnection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("""
                    SELECT
                        COUNT(*) as total_leads,
                        SUM(CASE WHEN email_verified THEN 1 ELSE 0 END) as verified_leads,
                        SUM(CASE WHEN contacted THEN 1 ELSE 0 END) as contacted,
                        SUM(CASE WHEN response THEN 1 ELSE 0 END) as responses,
                        COUNT(DISTINCT company) as unique_companies
                    FROM leads
                """)
                stats = cur.fetchone()

                cur.execute("""
                    SELECT COUNT(*) as total_campaigns,
                           SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) as active_campaigns
                    FROM campaigns
                """)
                campaign_stats = cur.fetchone()

                cur.execute("""
                    SELECT source, search_query, COUNT(*) total,
                           SUM(CASE WHEN email IS NOT NULL AND email != '' THEN 1 ELSE 0 END) emails,
                           SUM(CASE WHEN email_verified THEN 1 ELSE 0 END) verified
                    FROM leads
                    GROUP BY source, search_query
                    ORDER BY total DESC
                    LIMIT 20
                """)
                groups = cur.fetchall()

                cur.execute("""
                    SELECT
                        COUNT(*) as total_email_sends,
                        SUM(CASE WHEN status = 'sent' THEN 1 ELSE 0 END) as sent_email_count,
                        SUM(CASE WHEN opened_at IS NOT NULL THEN 1 ELSE 0 END) as opened_email_count,
                        SUM(CASE WHEN followup_sent_at IS NOT NULL THEN 1 ELSE 0 END) as followup_email_count
                    FROM email_sends
                """)
                email_stats = cur.fetchone()

        return jsonify({
            'success': True,
            'stats': {**stats, **campaign_stats, **email_stats},
            'groups': groups
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/leads/grouped', methods=['GET'])
def get_grouped_leads():
    try:
        conn = get_db_connection()
        ensure_app_tables(conn)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    COALESCE(source, 'linkedin') AS platform,
                    COALESCE(NULLIF(search_query, ''), 'uncategorized') AS search_category,
                    COUNT(*) AS total,
                    SUM(CASE WHEN email IS NOT NULL AND email != '' THEN 1 ELSE 0 END) AS with_email,
                    SUM(CASE WHEN email_verified THEN 1 ELSE 0 END) AS verified,
                    MAX(created_at) AS latest_at
                FROM leads
                GROUP BY platform, search_category
                ORDER BY latest_at DESC
            """)
            groups = cur.fetchall()
        conn.close()

        for group in groups:
            if group.get('latest_at'):
                group['latest_at'] = group['latest_at'].isoformat()

        return jsonify({'success': True, 'groups': groups})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/logs', methods=['GET'])
def get_logs():
    try:
        limit = int(request.args.get('limit', 200))
        conn = get_db_connection()
        ensure_app_tables(conn)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT id, created_at, level, message, job_id, meta
                FROM app_logs
                ORDER BY created_at DESC
                LIMIT %s
            """, (limit,))
            rows = cur.fetchall()
        conn.close()

        for row in rows:
            row['created_at'] = row['created_at'].isoformat()
        rows.reverse()

        with log_lock:
            memory_logs = list(app_logs)[-limit:]

        return jsonify({'success': True, 'logs': rows or memory_logs})
    except Exception as e:
        with log_lock:
            return jsonify({'success': True, 'logs': list(app_logs)[-limit:], 'warning': str(e)})


@app.route('/api/email-campaigns', methods=['GET'])
def list_email_campaigns():
    try:
        conn = get_db_connection()
        ensure_app_tables(conn)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT c.*,
                       COALESCE(COUNT(s.id), 0) sends,
                       COALESCE(SUM(CASE WHEN s.opened_at IS NOT NULL THEN 1 ELSE 0 END), 0) opens,
                       COALESCE(SUM(CASE WHEN s.followup_sent_at IS NOT NULL THEN 1 ELSE 0 END), 0) followups
                FROM email_campaigns c
                LEFT JOIN email_sends s ON s.campaign_id = c.id
                GROUP BY c.id
                ORDER BY c.created_at DESC
                LIMIT 100
            """)
            campaigns = cur.fetchall()
        conn.close()

        for c in campaigns:
            for key in ['created_at', 'sent_at']:
                if c.get(key):
                    c[key] = c[key].isoformat()
        return jsonify({'success': True, 'campaigns': campaigns})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/email-sends', methods=['GET'])
def list_email_sends():
    try:
        campaign_id = request.args.get('campaign_id')
        conn = get_db_connection()
        ensure_app_tables(conn)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            if campaign_id:
                cur.execute("""
                    SELECT s.*, c.name campaign_name
                    FROM email_sends s
                    JOIN email_campaigns c ON c.id = s.campaign_id
                    WHERE s.campaign_id = %s
                    ORDER BY s.sent_at DESC NULLS LAST, s.id DESC
                """, (campaign_id,))
            else:
                cur.execute("""
                    SELECT s.*, c.name campaign_name
                    FROM email_sends s
                    JOIN email_campaigns c ON c.id = s.campaign_id
                    ORDER BY s.sent_at DESC NULLS LAST, s.id DESC
                    LIMIT 200
                """)
            sends = cur.fetchall()
        conn.close()
        for send in sends:
            for key in ['sent_at', 'opened_at', 'followup_due_at', 'followup_sent_at']:
                if send.get(key):
                    send[key] = send[key].isoformat()
        return jsonify({'success': True, 'sends': sends})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/send-smtp-campaign', methods=['POST'])
def send_smtp_campaign():
    try:
        if not check_rate_limit('send-smtp', 3):  # 3 requests per minute
            return jsonify({'success': False, 'error': 'Rate limit exceeded. Try again later.'}), 429

        data = request.get_json(silent=True) or {}
        subject = sanitize_input(data.get('subject', ''), 200)
        html_body = data.get('htmlBody') or data.get('html_body') or ''
        campaign_name = sanitize_input(data.get('campaignName', ''), 200) or f'SMTP Campaign {datetime.now().strftime("%Y-%m-%d %H:%M")}'
        lead_selection = data.get('leadSelection', {})
        followup_subject = sanitize_input(data.get('followupSubject', ''), 200) or subject
        followup_body = data.get('followupBody') or ''
        followup_delay_hours = min(max(float(data.get('followupDelayHours') or 24), 1), 168)  # 1-168 hours
        settings = smtp_settings_from_payload(data)

        if not subject or not html_body:
            return jsonify({'success': False, 'error': 'subject and htmlBody are required'}), 400

        # Validate lead selection
        if lead_selection.get('type') == 'by_ids':
            ids = lead_selection.get('leadIds', [])
            if not isinstance(ids, list) or len(ids) > 1000:
                return jsonify({'success': False, 'error': 'Invalid lead selection (max 1000 IDs)'}), 400

        job_id = f"smtp_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_smtp_job():
            conn = None
            try:
                active_jobs[job_id] = {'status': 'running', 'progress': 'Preparing SMTP campaign...', 'started_at': datetime.now().isoformat()}
                log_event('info', 'Preparing SMTP campaign', job_id)
                conn = get_db_connection()
                ensure_app_tables(conn)
                leads = fetch_selected_leads(conn, lead_selection)

                if not leads:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = 'No leads with email matched the selection'
                    log_event('error', 'No leads with email matched the selection', job_id)
                    return

                with conn.cursor() as cur:
                    cur.execute("""
                        INSERT INTO email_campaigns
                            (name, subject, html_body, followup_subject, followup_body, from_email, from_name, reply_to, status, lead_filter, total_recipients)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'sending', %s, %s)
                        RETURNING id
                    """, (
                        campaign_name, subject, html_body, followup_subject, followup_body,
                        settings['from_email'], settings['from_name'], settings['reply_to'],
                        json.dumps(lead_selection), len(leads)
                    ))
                    campaign_id = cur.fetchone()[0]
                    conn.commit()

                sent = 0
                failed = 0
                for idx, lead in enumerate(leads, 1):
                    tracking_id = uuid.uuid4().hex
                    to_email = sanitize_email(lead.get('email', ''))
                    if not to_email or '@' not in to_email:
                        log_event('warning', f'Skipping invalid email for lead {lead.get("id")}: {lead.get("email")}', job_id)
                        continue
                    active_jobs[job_id]['progress'] = f'Sending {idx}/{len(leads)} to {to_email}'
                    log_event('info', f'Sending email to {to_email}', job_id, {'lead_id': lead.get('id'), 'campaign_id': campaign_id})
                    personalized_subject = render_template(subject, lead, tracking_id)
                    personalized_html = append_tracking_pixel(render_template(html_body, lead, tracking_id), tracking_id)
                    followup_due = datetime.now() + timedelta(hours=followup_delay_hours)

                    with conn.cursor() as cur:
                        cur.execute("""
                            INSERT INTO email_sends (campaign_id, lead_id, email, name, company, tracking_id, status, followup_due_at)
                            VALUES (%s, %s, %s, %s, %s, %s, 'queued', %s)
                            RETURNING id
                        """, (campaign_id, lead.get('id'), to_email, lead.get('name'), lead.get('company'), tracking_id, followup_due))
                        send_id = cur.fetchone()[0]
                        conn.commit()

                    try:
                        send_smtp_email(settings, to_email, personalized_subject, personalized_html)
                        with conn.cursor() as cur:
                            cur.execute("UPDATE email_sends SET status = 'sent', sent_at = CURRENT_TIMESTAMP WHERE id = %s", (send_id,))
                            cur.execute("UPDATE leads SET contacted = TRUE, contact_date = CURRENT_TIMESTAMP WHERE id = %s", (lead.get('id'),))
                            cur.execute("INSERT INTO email_events (send_id, event_type, meta) VALUES (%s, 'sent', %s)", (send_id, json.dumps({'job_id': job_id})))
                            conn.commit()
                        sent += 1
                    except Exception as e:
                        failed += 1
                        with conn.cursor() as cur:
                            cur.execute("UPDATE email_sends SET status = 'failed', last_error = %s WHERE id = %s", (str(e), send_id))
                            cur.execute("INSERT INTO email_events (send_id, event_type, meta) VALUES (%s, 'failed', %s)", (send_id, json.dumps({'error': str(e)})))
                            conn.commit()
                        log_event('error', f'Email failed for {to_email}: {e}', job_id, {'send_id': send_id})

                with conn.cursor() as cur:
                    cur.execute("""
                        UPDATE email_campaigns
                        SET status = 'sent', sent_at = CURRENT_TIMESTAMP, sent_count = %s
                        WHERE id = %s
                    """, (sent, campaign_id))
                    conn.commit()

                active_jobs[job_id]['status'] = 'completed'
                active_jobs[job_id]['progress'] = 'Complete!'
                active_jobs[job_id]['results'] = {'campaign_id': campaign_id, 'sent': sent, 'failed': failed, 'followup_delay_hours': followup_delay_hours}
                active_jobs[job_id]['completed_at'] = datetime.now().isoformat()
                log_event('info', f'SMTP campaign complete: {sent} sent, {failed} failed', job_id, {'campaign_id': campaign_id})
            except Exception as e:
                active_jobs[job_id] = {'status': 'failed', 'error': str(e), 'completed_at': datetime.now().isoformat()}
                log_event('error', f'SMTP campaign failed: {e}', job_id)
            finally:
                if conn:
                    conn.close()

        thread = threading.Thread(target=run_smtp_job)
        thread.daemon = True
        thread.start()

        return jsonify({'success': True, 'job_id': job_id, 'status_url': f'/api/job-status/{job_id}'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/email/open/<tracking_id>', methods=['GET'])
def track_email_open(tracking_id):
    try:
        conn = get_db_connection()
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id, campaign_id FROM email_sends WHERE tracking_id = %s", (tracking_id,))
            send = cur.fetchone()
            if send:
                cur.execute("""
                    UPDATE email_sends
                    SET opened_at = COALESCE(opened_at, CURRENT_TIMESTAMP),
                        open_count = open_count + 1
                    WHERE id = %s
                """, (send['id'],))
                cur.execute("""
                    INSERT INTO email_events (send_id, event_type, user_agent, ip_address)
                    VALUES (%s, 'open', %s, %s)
                """, (send['id'], request.headers.get('User-Agent', ''), request.remote_addr))
                cur.execute("""
                    UPDATE email_campaigns
                    SET opened_count = (
                        SELECT COUNT(*) FROM email_sends
                        WHERE campaign_id = %s AND opened_at IS NOT NULL
                    )
                    WHERE id = %s
                """, (send['campaign_id'], send['campaign_id']))
                conn.commit()
        conn.close()
    except Exception as e:
        log_event('error', f'Open tracking failed: {e}', '', {})
    resp = Response(TRACKING_PIXEL, mimetype='image/gif')
    resp.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate, max-age=0'
    resp.headers['Pragma'] = 'no-cache'
    resp.headers['Expires'] = '0'
    return resp


@app.route('/api/run-followups', methods=['POST'])
def run_followups_endpoint():
    try:
        result = run_due_followups()
        return jsonify({'success': True, **result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def run_due_followups():
    conn = get_db_connection()
    ensure_app_tables(conn)
    sent = 0
    skipped = 0
    failed = 0
    settings = smtp_settings_from_payload({})

    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("""
            SELECT s.*, c.subject, c.followup_subject, c.followup_body, c.from_email, c.from_name, c.reply_to
            FROM email_sends s
            JOIN email_campaigns c ON c.id = s.campaign_id
            WHERE s.status = 'sent'
              AND s.opened_at IS NULL
              AND s.followup_sent_at IS NULL
              AND s.followup_due_at <= CURRENT_TIMESTAMP
              AND c.followup_body IS NOT NULL
              AND c.followup_body != ''
            ORDER BY s.followup_due_at ASC
            LIMIT 50
        """)
        due = cur.fetchall()

    for row in due:
        lead = {
            'name': row.get('name') or '',
            'company': row.get('company') or '',
            'email': sanitize_email(row.get('email') or ''),
            'source': '',
            'search_query': ''
        }
        if row.get('opened_at'):
            skipped += 1
            continue
        try:
            subject = render_template(row.get('followup_subject') or row.get('subject'), lead, row.get('tracking_id'))
            html_body = append_tracking_pixel(render_template(row.get('followup_body'), lead, row.get('tracking_id')), row.get('tracking_id'))
            send_smtp_email(settings, row['email'], subject, html_body)
            with conn.cursor() as cur:
                cur.execute("UPDATE email_sends SET followup_sent_at = CURRENT_TIMESTAMP WHERE id = %s", (row['id'],))
                cur.execute("INSERT INTO email_events (send_id, event_type, meta) VALUES (%s, 'followup_sent', %s)", (row['id'], json.dumps({})))
                cur.execute("""
                    UPDATE email_campaigns
                    SET followup_sent_count = (
                        SELECT COUNT(*) FROM email_sends
                        WHERE campaign_id = %s AND followup_sent_at IS NOT NULL
                    )
                    WHERE id = %s
                """, (row['campaign_id'], row['campaign_id']))
                conn.commit()
            sent += 1
            log_event('info', f'Follow-up sent to {row["email"]}', None, {'send_id': row['id']})
        except Exception as e:
            failed += 1
            with conn.cursor() as cur:
                cur.execute("UPDATE email_sends SET last_error = %s, followup_sent_at = NULL WHERE id = %s", (str(e), row['id']))
                cur.execute("INSERT INTO email_events (send_id, event_type, meta) VALUES (%s, 'followup_failed', %s)", (row['id'], json.dumps({'error': str(e)})))
                conn.commit()
            log_event('error', f'Follow-up failed for {row["email"]}: {e}', None, {'send_id': row['id']})
    conn.close()
    return {'sent': sent, 'skipped': skipped, 'failed': failed}


def followup_worker():
    while True:
        try:
            run_due_followups()
        except Exception as e:
            log_event('error', f'Follow-up worker error: {e}')
        time.sleep(60)


def start_followup_worker():
    global followup_worker_started
    if followup_worker_started:
        return
    followup_worker_started = True
    thread = threading.Thread(target=followup_worker)
    thread.daemon = True
    thread.start()


@app.route('/api/generate-leads', methods=['POST'])
def generate_leads():
    try:
        if not check_rate_limit('generate-leads', 5):  # 5 requests per minute
            return jsonify({'success': False, 'error': 'Rate limit exceeded. Try again later.'}), 429

        data = request.json
        query = sanitize_input(data.get('query', ''), 200)
        max_results = min(int(data.get('max_results', 20)), 500)  # Cap at 500
        location = sanitize_input(data.get('location', ''), 200)
        industry = sanitize_input(data.get('industry', ''), 200)
        title_keywords = sanitize_input(data.get('title_keywords', ''), 500)
        campaign_name = sanitize_input(data.get('campaign_name', ''), 200) or f"Campaign_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        if not query:
            return jsonify({'success': False, 'error': 'Query is required'}), 400

        job_id = f"job_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_automation():
            async def async_job():
                try:
                    active_jobs[job_id] = {
                        'status': 'running',
                        'progress': 'Initializing...',
                        'started_at': datetime.now().isoformat()
                    }
                    log_event('info', f'LinkedIn lead generation started: {query}', job_id, {'platform': 'linkedin', 'max_results': max_results})

                    # Build enhanced query with filters
                    full_query = query
                    if location:
                        full_query += f" {location}"
                    if industry:
                        full_query += f" {industry}"

                    generator = LinkedInLeadGenerator(DB_CONFIG)
                    generator.connect_db()

                    # Override decision maker titles if provided
                    if title_keywords:
                        generator.decision_maker_titles = [t.strip() for t in title_keywords.split(',') if t.strip()]

                    # Step 1: Google Search
                    active_jobs[job_id]['progress'] = 'Searching Google for LinkedIn profiles...'
                    log_event('info', 'Searching Google for LinkedIn profiles', job_id)
                    leads = await generator.search_google(full_query, max_results)

                    if not leads:
                        active_jobs[job_id]['status'] = 'failed'
                        active_jobs[job_id]['error'] = 'No profiles found'
                        log_event('error', 'No LinkedIn profiles found', job_id)
                        return

                    # Step 2: Scrape LinkedIn profiles
                    active_jobs[job_id]['progress'] = f'Scraping {len(leads)} LinkedIn profiles...'
                    log_event('info', f'Scraping {len(leads)} LinkedIn profiles', job_id)
                    leads = await generator.scrape_linkedin_profiles(leads)

                    # Step 3: Find company websites
                    active_jobs[job_id]['progress'] = 'Finding company websites...'
                    log_event('info', 'Finding company websites', job_id)
                    leads = await generator.find_company_websites(leads)

                    # Step 4: Hunter.io email lookup
                    active_jobs[job_id]['progress'] = 'Looking up emails via Hunter.io...'
                    log_event('info', 'Looking up emails', job_id)
                    leads = await generator.find_emails_hunter(leads)

                    # Step 5: Generate email patterns (fallback)
                    active_jobs[job_id]['progress'] = 'Generating email patterns...'
                    log_event('info', 'Generating email patterns', job_id)
                    leads = generator.generate_email_patterns(leads)

                    # Step 6: Verify emails (MX + SMTP)
                    active_jobs[job_id]['progress'] = 'Verifying emails...'
                    log_event('info', 'Verifying emails', job_id)
                    leads = await generator.verify_emails(leads)

                    # Step 7: Filter decision makers
                    active_jobs[job_id]['progress'] = 'Filtering decision makers...'
                    log_event('info', 'Filtering decision makers', job_id)
                    leads = generator.filter_decision_makers(leads)

                    # Step 8: Save to database
                    active_jobs[job_id]['progress'] = 'Saving to database...'
                    log_event('info', f'Saving {len(leads)} leads to database', job_id)
                    generator.save_to_database(leads, search_query=query, campaign_name=campaign_name, source='linkedin')

                    # Step 9: Export CSV
                    active_jobs[job_id]['progress'] = 'Exporting CSV...'
                    csv_filename = f'output/leads_{job_id}.csv'
                    generator.export_to_csv(csv_filename, search_query=query)

                    active_jobs[job_id]['status'] = 'completed'
                    active_jobs[job_id]['progress'] = 'Complete!'
                    active_jobs[job_id]['results'] = {
                        'total_leads': len(leads),
                        'emails_found': sum(1 for l in leads if l.get('email')),
                        'verified_emails': sum(1 for l in leads if l.get('email_verified')),
                        'csv_file': csv_filename
                    }
                    active_jobs[job_id]['completed_at'] = datetime.now().isoformat()
                    log_event('info', f'LinkedIn lead generation completed: {len(leads)} leads', job_id, active_jobs[job_id]['results'])

                except Exception as e:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = str(e)
                    log_event('error', f'LinkedIn lead generation failed: {e}', job_id)

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(async_job())
            loop.close()

        thread = threading.Thread(target=run_automation)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True,
            'job_id': job_id,
            'message': 'Lead generation started',
            'status_url': f'/api/job-status/{job_id}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/job-status/<job_id>', methods=['GET'])
def get_job_status(job_id):
    if job_id not in active_jobs:
        return jsonify({'success': False, 'error': 'Job not found'}), 404

    return jsonify({'success': True, 'job': active_jobs[job_id]})


def cleanup_old_jobs():
    """Remove completed/failed jobs older than 1 hour."""
    cutoff = datetime.now() - timedelta(hours=1)
    to_remove = []
    for job_id, job in active_jobs.items():
        if job.get('status') in ('completed', 'failed'):
            completed_at = job.get('completed_at')
            if completed_at:
                try:
                    job_time = datetime.fromisoformat(completed_at)
                    if job_time < cutoff:
                        to_remove.append(job_id)
                except (ValueError, TypeError):
                    pass
    for job_id in to_remove:
        del active_jobs[job_id]


@app.route('/api/jobs', methods=['GET'])
def get_jobs():
    cleanup_old_jobs()
    jobs = []
    for job_id, job in active_jobs.items():
        jobs.append({'job_id': job_id, **job})
    # Reconstruct past scrape jobs from the database
    existing_ids = {j.get('job_id') for j in jobs}
    existing_progress = {str(j.get('progress', '')) for j in jobs}
    try:
        conn = get_db_connection()
        # google_business → biz_ jobs
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT search_query, COUNT(*) AS total,
                       COUNT(phone) FILTER (WHERE phone IS NOT NULL AND phone != '') AS with_phones
                FROM leads WHERE source = 'google_business' AND search_query IS NOT NULL
                GROUP BY search_query ORDER BY MAX(created_at) DESC
            """)
            for row in cur.fetchall():
                q = row['search_query']
                jid = f'biz_db_{q.replace(" ", "_")[:30]}'
                if jid in existing_ids:
                    continue
                with conn.cursor(cursor_factory=RealDictCursor) as cur2:
                    cur2.execute("""
                        SELECT name, phone, address, business_type AS category, company_website AS website
                        FROM leads WHERE source = 'google_business' AND search_query = %s
                        ORDER BY created_at DESC LIMIT 20
                    """, (q,))
                    biz_rows = cur2.fetchall()
                businesses = [{
                    'name': b['name'] or '', 'phone': b['phone'] or '',
                    'address': b['address'] or '', 'category': b['category'] or '',
                    'website': b['website'] or '', 'source': 'google_maps',
                } for b in biz_rows]
                jobs.append({'job_id': jid, 'status': 'completed',
                    'progress': f'✅ {row["total"]} businesses saved',
                    'started_at': '', 'completed_at': '',
                    'results': {'total': row['total'], 'saved': row['total'],
                                'with_phones': row['with_phones'], 'businesses': businesses}})
                existing_ids.add(jid)
        # linkedin → job_ jobs
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT search_query, COUNT(*) AS total,
                       COUNT(email) FILTER (WHERE email IS NOT NULL AND email != '' AND email NOT LIKE '%@unknown.com%' AND email NOT LIKE '%join.linkedin%') AS with_emails
                FROM leads WHERE source = 'linkedin' AND search_query IS NOT NULL
                GROUP BY search_query ORDER BY MAX(created_at) DESC
            """)
            for row in cur.fetchall():
                q = row['search_query']
                jid = f'job_db_{q.replace(" ", "_")[:30]}'
                if jid in existing_ids:
                    continue
                jobs.append({'job_id': jid, 'status': 'completed',
                    'progress': f'✅ {row["total"]} profiles scraped',
                    'started_at': '', 'completed_at': '',
                    'results': {'total': row['total'], 'saved': row['total'],
                                'with_emails': row['with_emails']}})
                existing_ids.add(jid)
        conn.close()
    except Exception:
        pass
    jobs.sort(key=lambda item: item.get('started_at') or item.get('completed_at') or '', reverse=True)
    return jsonify({'success': True, 'jobs': jobs})


@app.route('/api/email-verification-state', methods=['GET'])
def get_email_verification_state():
    conn = get_db_connection()
    ensure_app_tables(conn)
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        cur.execute("SELECT COUNT(*) AS remaining FROM leads WHERE id > %s AND email IS NOT NULL AND email != '' AND email_verified = FALSE", (email_verify_state['last_id'],))
        row = cur.fetchone() or {'remaining': 0}
        
        cur.execute("SELECT COUNT(*) AS total_unverified FROM leads WHERE email IS NOT NULL AND email != '' AND email_verified = FALSE")
        total_row = cur.fetchone() or {'total_unverified': 0}
    conn.close()

    state = dict(email_verify_state)
    state['remaining_after_checkpoint'] = row['remaining']
    state['total_unverified'] = total_row['total_unverified']
    return jsonify({'success': True, 'state': state})

@app.route('/api/verify-checkpoint/reset', methods=['POST'])
def reset_verify_checkpoint():
    with verify_lock:
        email_verify_state['last_id'] = 0
        save_checkpoint()
    return jsonify({'success': True, 'last_id': 0})

@app.route('/api/verify-leads-background', methods=['POST'])
def verify_leads_background():
    with verify_lock:
        if email_verify_state['status'] == 'running':
            return jsonify({'success': False, 'error': 'Verification already running'}), 400

        batch_size = request.json.get('batch_size', email_verify_state['last_batch_size'])
        email_verify_state['last_batch_size'] = batch_size

        job_id = f"verify_bg_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        email_verify_state['job_id'] = job_id
        email_verify_state['status'] = 'running'
        email_verify_state['started_at'] = datetime.now().isoformat()
        email_verify_state['processed'] = 0
        email_verify_state['verified'] = 0
        email_verify_state['failed'] = 0

    def run_bg_verify():
        try:
            generator = LinkedInLeadGenerator(DB_CONFIG)
            generator.connect_db()

            log_event('info', f'Background verification started from ID {email_verify_state["last_id"]}', job_id)

            while email_verify_state['status'] == 'running':
                with generator.conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute("""
                        SELECT * FROM leads
                        WHERE id > %s AND email IS NOT NULL AND email != '' AND email_verified = FALSE
                        ORDER BY id ASC LIMIT %s
                    """, (email_verify_state['last_id'], batch_size))
                    leads = cur.fetchall()

                if not leads:
                    break

                for lead in leads:
                    if email_verify_state['status'] != 'running':
                        break

                    email = lead['email'].strip()
                    valid = False
                    status = 'failed'

                    # Simple Verification Logic
                    if '@' not in email:
                        status = 'invalid_format'
                    else:
                        mx = generator.verify_email_mx(email)
                        if mx['valid']:
                            smtp = generator.verify_email_smtp(email)
                            valid = smtp['valid']
                            status = 'verified' if valid else smtp.get('reason', 'smtp_rejected')
                        else:
                            status = mx.get('reason', 'no_mx')
                    
                    with generator.conn.cursor() as cur:
                        cur.execute("UPDATE leads SET email_verified = %s, verification_status = %s WHERE id = %s", (valid, status, lead['id']))
                    generator.conn.commit()

                    with verify_lock:
                        email_verify_state['last_id'] = lead['id']
                        email_verify_state['processed'] += 1
                        if valid:
                            email_verify_state['verified'] += 1
                        else:
                            email_verify_state['failed'] += 1

                    # Save checkpoint every 10 leads
                    if email_verify_state['processed'] % 10 == 0:
                        save_checkpoint()

                save_checkpoint()
                # Tiny sleep to not hog resources
                time.sleep(0.5)

            with verify_lock:
                email_verify_state['status'] = 'completed' if email_verify_state['status'] == 'running' else 'stopped'
                email_verify_state['completed_at'] = datetime.now().isoformat()
            log_event('info', f'Background verification {email_verify_state["status"]}: {email_verify_state["processed"]} processed, {email_verify_state["verified"]} verified', job_id)

        except Exception as e:
            with verify_lock:
                email_verify_state['status'] = 'failed'
                email_verify_state['error'] = str(e)
                email_verify_state['completed_at'] = datetime.now().isoformat()
            log_event('error', f'Background verification failed: {e}', job_id)
            
    thread = threading.Thread(target=run_bg_verify)
    thread.daemon = True
    thread.start()
    
    return jsonify({'success': True, 'job_id': job_id})

@app.route('/api/verify-leads-background/stop', methods=['POST'])
def stop_verify_leads_background():
    with verify_lock:
        if email_verify_state['status'] == 'running':
            email_verify_state['status'] = 'stopping'
            return jsonify({'success': True, 'message': 'Stopping verification...'})
    return jsonify({'success': False, 'error': 'Not running'}), 400






@app.route('/api/send-emails', methods=['POST'])
def send_emails():
    try:
        data = request.json
        subject = data.get('subject')
        html_body = data.get('htmlBody')
        from_name = data.get('fromName', '')
        reply_to = data.get('replyTo', '')
        campaign_name = data.get('campaignName', f'Campaign_{datetime.now().strftime("%Y%m%d_%H%M%S")}')
        lead_selection = data.get('leadSelection', {})

        if not subject or not html_body:
            return jsonify({'success': False, 'error': 'subject and htmlBody are required'}), 400

        job_id = f"email_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_email_job():
            try:
                active_jobs[job_id] = {
                    'status': 'running',
                    'progress': 'Fetching leads...',
                    'started_at': datetime.now().isoformat()
                }

                conn = get_db_connection()
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    sel_type = lead_selection.get('type', 'all_verified')
                    if sel_type == 'by_ids':
                        ids = lead_selection.get('leadIds', [])
                        if not ids:
                            raise Exception('No lead IDs provided')
                        placeholders = ','.join(['%s'] * len(ids))
                        cur.execute(f"SELECT * FROM leads WHERE id IN ({placeholders})", ids)
                    elif sel_type == 'by_query':
                        q = lead_selection.get('query', '')
                        cur.execute("SELECT * FROM leads WHERE search_query = %s AND email_verified = TRUE", (q,))
                    else:
                        cur.execute("SELECT * FROM leads WHERE email_verified = TRUE")
                    leads = cur.fetchall()
                conn.close()

                if not leads:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = 'No leads match the selection'
                    return

                active_jobs[job_id]['progress'] = f'Creating campaign "{campaign_name}" in EmailFlow...'

                campaign = _emailflow_api('POST', '/api/campaigns/', {
                    'name': campaign_name,
                    'subject': subject,
                    'htmlBody': html_body,
                    'fromName': from_name,
                    'replyTo': reply_to or None,
                    'status': 'draft'
                })
                campaign_id = campaign.get('id')

                if not campaign_id:
                    raise Exception('Failed to create campaign in EmailFlow')

                active_jobs[job_id]['progress'] = f'Importing {len(leads)} recipients into EmailFlow...'

                recipients = []
                for lead in leads:
                    rec = {
                        'email': lead.get('email', ''),
                        'name': lead.get('name', '') or '',
                        'company': lead.get('company', '') or '',
                        'sourceFile': 'linkedin-import',
                        'status': 'active'
                    }
                    if rec['email']:
                        recipients.append(rec)

                import_result = _emailflow_api('POST', '/api/recipients/bulk', {
                    'recipients': recipients
                })

                active_jobs[job_id]['progress'] = 'Triggering email send...'

                send_result = _emailflow_api('POST', f'/api/campaigns/{campaign_id}/send', {
                    'recipientFilter': {}
                })

                active_jobs[job_id]['status'] = 'completed'
                active_jobs[job_id]['progress'] = 'Complete!'
                active_jobs[job_id]['results'] = {
                    'campaign_id': campaign_id,
                    'campaign_name': campaign_name,
                    'total_leads': len(leads),
                    'recipients_imported': import_result.get('added', 0),
                    'emails_queued': send_result.get('queued', 0),
                    'emailflow_campaign_url': f'{EMAILFLOW_URL}/api/campaigns/{campaign_id}'
                }
                active_jobs[job_id]['completed_at'] = datetime.now().isoformat()

            except Exception as e:
                active_jobs[job_id]['status'] = 'failed'
                active_jobs[job_id]['error'] = str(e)

        thread = threading.Thread(target=run_email_job)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True,
            'job_id': job_id,
            'message': 'Email campaign sending started',
            'status_url': f'/api/job-status/{job_id}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/analytics/timeline', methods=['GET'])
def analytics_timeline():
    try:
        days = int(request.args.get('days', 30))
        conn = get_db_connection()
        ensure_app_tables(conn)
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                SELECT
                    DATE(created_at) AS day,
                    COALESCE(source, 'linkedin') AS source,
                    COUNT(*) AS count
                FROM leads
                WHERE created_at >= CURRENT_DATE - %s::interval
                GROUP BY day, source
                ORDER BY day ASC
            """, (f'{days} days',))
            rows = cur.fetchall()
        conn.close()

        import collections
        timeline = collections.defaultdict(lambda: {'linkedin': 0, 'instagram': 0, 'maps': 0})
        for row in rows:
            day = row['day'].isoformat()
            source = row['source']
            if source not in ('linkedin', 'instagram', 'maps'):
                source = 'linkedin'
            timeline[day][source] = row['count']

        result = [{'date': d, **counts} for d, counts in sorted(timeline.items())]
        return jsonify({'success': True, 'timeline': result})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/scrape-instagram', methods=['POST'])
def scrape_instagram():
    try:
        data = request.json
        topic = data.get('topic', 'fitness')
        location = data.get('location', 'bangalore')
        min_followers = data.get('min_followers', 0)
        max_followers = data.get('max_followers', 0)
        max_profiles = data.get('max_profiles', 50)

        job_id = f"insta_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_insta():
            try:
                import subprocess, os, csv, io
                active_jobs[job_id] = {'status': 'running', 'progress': 'Opening browser for Instagram login...', 'started_at': datetime.now().isoformat()}
                log_event('info', f'Instagram scrape started: {topic} / {location}', job_id, {'platform': 'instagram', 'max_profiles': max_profiles})

                script_path = os.path.join(os.path.dirname(__file__), 'instagram', 'instagram_scraper.py')

                proc = subprocess.run(
                    ['python3', script_path],
                    input=f"{topic}\n{location}\n{min_followers}\n{max_followers}\n{max_profiles}\n",
                    text=True, capture_output=True, timeout=600
                )

                # Find the output CSV in the output
                output_lines = proc.stdout.split('\n')
                csv_file = None
                for line in output_lines:
                    if 'instagram_influencers_' in line and '.csv' in line:
                        parts = line.strip().split()
                        for p in parts:
                            if 'instagram_influencers_' in p and '.csv' in p:
                                csv_file = p
                                break

                if csv_file and os.path.exists(csv_file):
                    active_jobs[job_id]['progress'] = f'Importing {csv_file} into database...'

                    generator = LinkedInLeadGenerator(DB_CONFIG)
                    generator.connect_db()

                    leads = []
                    with open(csv_file, 'r', encoding='utf-8') as f:
                        reader = csv.DictReader(f)
                        for row in reader:
                            leads.append({
                                'name': row.get('full_name', ''),
                                'position': row.get('category', ''),
                                'company': f"@{row.get('username', '')}",
                                'linkedin_url': row.get('profile_url', ''),
                                'email': row.get('email', ''),
                                'source': 'instagram'
                            })

                    if leads:
                        generator.save_to_database(leads, search_query=f"instagram_{topic}_{location}", source='instagram')

                    active_jobs[job_id]['status'] = 'completed'
                    active_jobs[job_id]['progress'] = f'✅ Imported {len(leads)} Instagram profiles'
                    active_jobs[job_id]['results'] = {'total_leads': len(leads)}
                    log_event('info', f'Instagram scrape completed: {len(leads)} profiles imported', job_id)
                else:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = 'No CSV output found. Check terminal for browser login instructions.'
                    log_event('error', 'Instagram scraper did not produce a CSV output', job_id)
                    print(f'Instagram scraper stdout:\n{proc.stdout}')
                    print(f'Instagram scraper stderr:\n{proc.stderr}')

                active_jobs[job_id]['completed_at'] = datetime.now().isoformat()

            except subprocess.TimeoutExpired:
                active_jobs[job_id]['status'] = 'failed'
                active_jobs[job_id]['error'] = 'Instagram scraper timed out (10 min limit)'
                log_event('error', 'Instagram scraper timed out', job_id)
            except Exception as e:
                active_jobs[job_id]['status'] = 'failed'
                active_jobs[job_id]['error'] = str(e)
                log_event('error', f'Instagram scrape failed: {e}', job_id)

        thread = threading.Thread(target=run_insta)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True, 'job_id': job_id,
            'message': 'Instagram scraper started — browser will open for login',
            'status_url': f'/api/job-status/{job_id}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/scrape-maps', methods=['POST'])
def scrape_maps():
    try:
        data = request.json
        pincode = data.get('pincode', '')
        query = data.get('query', 'apartments')
        radius = int(data.get('radius', 5000))
        max_radius = int(data.get('max_radius', 50000))
        min_distance = int(data.get('min_distance', 0))
        max_distance = int(data.get('max_distance', 50000))

        if not pincode:
            return jsonify({'success': False, 'error': 'Pincode is required'}), 400

        job_id = f"maps_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_maps():
            try:
                active_jobs[job_id] = {'status': 'running', 'progress': 'Geocoding pincode...', 'started_at': datetime.now().isoformat()}
                log_event('info', f'Maps scrape started: {query} near {pincode}', job_id)

                result = maps_expand_search(query, pincode, start_radius=radius, max_radius=max_radius, min_distance=min_distance, max_distance=max_distance)

                if result.get('success'):
                    active_jobs[job_id]['status'] = 'completed'
                    active_jobs[job_id]['progress'] = result['message']
                    active_jobs[job_id]['results'] = result
                    log_event('info', f'Maps scrape completed: {result["result_count"]} results', job_id, result)
                else:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = result.get('error', 'Search failed')
                    log_event('error', f'Maps scrape failed: {result.get("error")}', job_id)

                active_jobs[job_id]['completed_at'] = datetime.now().isoformat()
            except Exception as e:
                active_jobs[job_id]['status'] = 'failed'
                active_jobs[job_id]['error'] = str(e)
                log_event('error', f'Maps scrape failed: {e}', job_id)

        thread = threading.Thread(target=run_maps)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True,
            'job_id': job_id,
            'message': 'Maps search started',
            'status_url': f'/api/job-status/{job_id}'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/scrape-google', methods=['POST'])
def scrape_google():
    try:
        data = request.json
        query = data.get('query', '')
        max_results = data.get('max_results', 30)

        if not query:
            return jsonify({'success': False, 'error': 'Query is required'}), 400

        job_id = f"google_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_google():
            async def async_job():
                try:
                    active_jobs[job_id] = {'status': 'running', 'progress': 'Searching Google...', 'started_at': datetime.now().isoformat()}
                    log_event('info', f'Google scrape started: {query}', job_id)
                    generator = LinkedInLeadGenerator(DB_CONFIG)
                    generator.connect_db()

                    active_jobs[job_id]['progress'] = f'Searching Google for: {query}'
                    leads = await generator.search_google(query, max_results)

                    if not leads:
                        active_jobs[job_id]['status'] = 'failed'
                        active_jobs[job_id]['error'] = 'No results found'
                        log_event('error', 'Google scrape found no results', job_id)
                        return

                    active_jobs[job_id]['progress'] = f'Saving {len(leads)} results to database...'
                    generator.save_to_database(leads, search_query=query, source='google')

                    active_jobs[job_id]['status'] = 'completed'
                    active_jobs[job_id]['progress'] = f'✅ Saved {len(leads)} results'
                    active_jobs[job_id]['results'] = {'total_leads': len(leads)}
                    active_jobs[job_id]['completed_at'] = datetime.now().isoformat()
                    log_event('info', f'Google scrape completed: {len(leads)} leads', job_id)

                except Exception as e:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = str(e)
                    log_event('error', f'Google scrape failed: {e}', job_id)

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(async_job())
            loop.close()

        thread = threading.Thread(target=run_google)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True, 'job_id': job_id,
            'message': 'Google scrape started',
            'status_url': f'/api/job-status/{job_id}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/scrape-businesses', methods=['POST'])
def scrape_businesses():
    try:
        data = request.json
        query = data.get('query', '')
        location = data.get('location', '')
        radius_km = float(data.get('radius', 0))
        max_results = int(data.get('max_results', 50))
        gmaps_url = data.get('gmaps_url', '')

        if not query:
            return jsonify({'success': False, 'error': 'Query is required'}), 400

        # Auto-select sources based on query keywords
        auto_sources, auto_property = suggest_sources(query)
        sources = data.get('sources', auto_sources)
        property_sources = data.get('property_sources', auto_property)
        log_event('info', f'Auto-detected sources: {sources}, property: {property_sources}', '', {'query': query})

        # Parse lat/lng from URL if provided
        center_lat = center_lng = None
        if gmaps_url:
            coords = parse_gmaps_url(gmaps_url)
            if coords:
                center_lat, center_lng = coords
                log_event('info', f'Using GMaps URL center: {center_lat},{center_lng}', '', {})

        job_id = f"biz_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_business_scrape():
            async def async_job():
                try:
                    progress_msg = f'Searching for {query}'
                    if center_lat: progress_msg += f' near {center_lat},{center_lng}'
                    if location: progress_msg += f' in {location}'
                    active_jobs[job_id] = {
                        'status': 'running',
                        'progress': progress_msg,
                        'started_at': datetime.now().isoformat()
                    }
                    log_event('info', f'Business scrape started: {query}', job_id, {'sources': sources, 'center': f'{center_lat},{center_lng}' if center_lat else 'text'})

                    scraper = BusinessScraper()
                    result = await scraper.search(
                        query=query,
                        location=location,
                        radius_km=radius_km,
                        max_results=max_results,
                        sources=sources,
                        center_lat=center_lat,
                        center_lng=center_lng,
                        property_sources=property_sources,
                    )

                    businesses = result.get('businesses', [])
                    properties = result.get('properties', [])

                    if not businesses and not properties:
                        active_jobs[job_id]['status'] = 'failed'
                        active_jobs[job_id]['error'] = 'No results found'
                        log_event('error', 'Business scrape found no results', job_id)
                        return

                    # Save to database with dedup
                    conn = get_db_connection()
                    ensure_app_tables(conn)
                    new_saved = 0
                    existing_kept = 0
                    for biz in businesses:
                        name = biz.get('name', '')
                        if not name:
                            continue
                        try:
                            with conn.cursor() as cur:
                                # Check if this business already exists (same name + google_business source)
                                cur.execute(
                                    "SELECT id FROM leads WHERE name = %s AND source = %s LIMIT 1",
                                    (name, 'google_business')
                                )
                                if cur.fetchone():
                                    existing_kept += 1
                                    conn.commit()
                                    continue
                                cur.execute("""
                                    INSERT INTO leads (name, company, phone, address, business_type, company_website, gmaps_url, lat, lng, distance_km, search_query, source)
                                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                                """, (
                                    name,
                                    name,
                                    biz.get('phone', ''),
                                    biz.get('address', ''),
                                    biz.get('category', ''),
                                    biz.get('website', ''),
                                    biz.get('gmaps_url', ''),
                                    biz.get('lat'),
                                    biz.get('lng'),
                                    biz.get('distance_km'),
                                    f'{query} {location}',
                                    'google_business',
                                ))
                                conn.commit()
                                new_saved += 1
                        except Exception as e:
                            conn.rollback()
                            log_event('warning', f'Could not save {name}: {e}', job_id)

                    # Save property listings with dedup
                    props_new = 0
                    props_existing = 0
                    for prop in properties:
                        pname = prop.get('business_name', '')
                        psource = prop.get('source_website', '')
                        purl = prop.get('source_url', '')
                        try:
                            with conn.cursor() as cur:
                                cur.execute(
                                    "SELECT id FROM property_listings WHERE business_name = %s AND source_website = %s AND source_url = %s LIMIT 1",
                                    (pname, psource, purl)
                                )
                                if cur.fetchone():
                                    props_existing += 1
                                    conn.commit()
                                    continue
                                cur.execute("""
                                    INSERT INTO property_listings (business_name, business_address, flat_no, project_name, price, bhk, sqft, listed_by, source_website, source_url, search_query)
                                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                                """, (
                                    pname,
                                    prop.get('business_address', ''),
                                    prop.get('flat_no', ''),
                                    prop.get('project_name', ''),
                                    prop.get('price', ''),
                                    prop.get('bhk', ''),
                                    prop.get('sqft', ''),
                                    prop.get('listed_by', ''),
                                    psource,
                                    purl,
                                    f'{query} {location}',
                                ))
                                conn.commit()
                                props_new += 1
                        except Exception as e:
                            conn.rollback()
                    conn.close()

                    # Export CSV for businesses
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    csv_filename = f'output/businesses_{job_id}.csv'
                    scraper.export_csv(businesses, csv_filename)

                    total_saved = new_saved + existing_kept
                    total_props = props_new + props_existing
                    active_jobs[job_id]['status'] = 'completed'
                    progress_parts = []
                    if businesses:
                        progress_parts.append(f'{new_saved} new + {existing_kept} existing = {total_saved} biz')
                    if properties:
                        progress_parts.append(f'{props_new} new + {props_existing} existing = {total_props} props')
                    active_jobs[job_id]['progress'] = f'✅ {" · ".join(progress_parts)}'
                    active_jobs[job_id]['results'] = {
                        'total': len(businesses),
                        'saved': new_saved,
                        'existing_kept': existing_kept,
                        'with_phones': sum(1 for r in businesses if r.get('phone')),
                        'with_coords': sum(1 for r in businesses if r.get('lat')),
                        'with_distance': sum(1 for r in businesses if r.get('distance_km')),
                        'csv_file': csv_filename,
                        'businesses': businesses[:50],
                        'properties': properties[:50],
                        'total_properties': len(properties),
                    }
                    active_jobs[job_id]['completed_at'] = datetime.now().isoformat()
                    log_event('info', f'Business scrape completed: {new_saved} businesses, {props_new} properties', job_id, active_jobs[job_id]['results'])

                except Exception as e:
                    active_jobs[job_id]['status'] = 'failed'
                    active_jobs[job_id]['error'] = str(e)
                    log_event('error', f'Business scrape failed: {e}', job_id)
                    import traceback
                    traceback.print_exc()

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(async_job())
            loop.close()

        thread = threading.Thread(target=run_business_scrape)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True, 'job_id': job_id,
            'message': 'Business scrape started',
            'status_url': f'/api/job-status/{job_id}'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/export-csv', methods=['GET'])
def export_csv():
    try:
        verified_only = request.args.get('verified', 'false').lower() == 'true'
        ids_param = request.args.get('ids', '')

        generator = LinkedInLeadGenerator(DB_CONFIG)
        generator.connect_db()

        if ids_param:
            ids = [int(x) for x in ids_param.split(',') if x.strip().isdigit()]
            if not ids:
                return jsonify({'success': False, 'error': 'No valid IDs'}), 400
            placeholders = ','.join(['%s'] * len(ids))
            with generator.conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(f"SELECT * FROM leads WHERE id IN ({placeholders}) ORDER BY created_at DESC", ids)
                rows = cur.fetchall()
            filename = 'output/selected_leads.csv'
            import os
            os.makedirs('output', exist_ok=True)
            if rows:
                fieldnames = [desc[0] for desc in cur.description]
                with open(filename, 'w', newline='', encoding='utf-8') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
                    writer.writeheader()
                    writer.writerows(rows)
        else:
            filename = 'output/verified_leads.csv' if verified_only else 'output/all_leads.csv'
            generator.export_to_csv(filename)

        return send_file(
            filename,
            mimetype='text/csv',
            as_attachment=True,
            download_name=filename.split('/')[-1]
        )
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/download-business-csv/<job_id>', methods=['GET'])
def download_business_csv(job_id):
    try:
        safe = job_id.replace('/', '').replace('..', '')
        filename = f'output/businesses_{safe}.csv'
        if os.path.exists(filename):
            return send_file(filename, mimetype='text/csv', as_attachment=True, download_name=f'businesses_{safe}.csv')
        # For DB-reconstructed jobs (biz_db_), generate CSV from database
        if safe.startswith('biz_db_'):
            conn = get_db_connection()
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                q = safe.replace('biz_db_', '').replace('_', ' ')
                cur.execute("""
                    SELECT name, phone, address, business_type AS category, company_website AS website, source
                    FROM leads WHERE source = 'google_business' AND search_query = %s
                    ORDER BY created_at DESC
                """, (q,))
                rows = cur.fetchall()
            conn.close()
            if not rows:
                return jsonify({'success': False, 'error': 'No data found'}), 404
            import io
            import csv
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(['Name', 'Phone', 'Address', 'Category', 'Website', 'Source'])
            for r in rows:
                writer.writerow([r['name'], r['phone'], r['address'], r['category'], r['website'], 'google_maps'])
            mem = io.BytesIO(output.getvalue().encode('utf-8'))
            return send_file(mem, mimetype='text/csv', as_attachment=True, download_name=f'businesses_{safe}.csv')
        return jsonify({'success': False, 'error': 'CSV not found'}), 404
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/update-lead/<int:lead_id>', methods=['PUT'])
def update_lead(lead_id):
    try:
        data = request.json

        conn = get_db_connection()
        with conn.cursor() as cur:
            update_fields = []
            values = []

            for field in ['contacted', 'response', 'notes']:
                if field in data:
                    update_fields.append(f"{field} = %s")
                    values.append(data[field])

            if not update_fields:
                return jsonify({'success': False, 'error': 'No fields to update'}), 400

            values.append(lead_id)
            query = f"UPDATE leads SET {', '.join(update_fields)} WHERE id = %s"

            cur.execute(query, values)
            conn.commit()

        conn.close()

        return jsonify({'success': True, 'message': 'Lead updated successfully'})

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/verify-emails', methods=['POST'])
def verify_emails_endpoint():
    try:
        data = request.json
        emails = data.get('emails', [])
        if not emails or not isinstance(emails, list):
            return jsonify({'success': False, 'error': 'Provide a list of emails'}), 400

        generator = LinkedInLeadGenerator(DB_CONFIG)
        results = []
        for email in emails:
            email = email.strip()
            if not email or '@' not in email:
                results.append({'email': email, 'valid': False, 'mx': False, 'smtp': False, 'reason': 'invalid_format'})
                continue
            mx = generator.verify_email_mx(email)
            smtp = generator.verify_email_smtp(email) if mx['valid'] else {'valid': False, 'reason': 'skipped'}
            results.append({
                'email': email,
                'valid': mx['valid'] and smtp['valid'],
                'mx': mx['valid'],
                'mx_records': mx.get('mx_records', []),
                'mx_reason': mx.get('reason', ''),
                'smtp': smtp['valid'],
                'smtp_reason': smtp.get('reason', ''),
            })

        return jsonify({
            'success': True,
            'total': len(results),
            'valid_count': sum(1 for r in results if r['valid']),
            'invalid_count': sum(1 for r in results if not r['valid']),
            'results': results
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/verify-leads-db', methods=['POST'])
def verify_leads_db():
    try:
        data = request.get_json(silent=True) or {}
        lead_ids = data.get('lead_ids')

        job_id = f"verify_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_verify():
            try:
                generator = LinkedInLeadGenerator(DB_CONFIG)
                generator.connect_db()

                with generator.conn.cursor(cursor_factory=RealDictCursor) as cur:
                    if lead_ids and isinstance(lead_ids, list) and len(lead_ids) > 0:
                        placeholders = ','.join(['%s'] * len(lead_ids))
                        cur.execute(f"SELECT * FROM leads WHERE id IN ({placeholders}) AND email IS NOT NULL AND email != ''", lead_ids)
                    else:
                        cur.execute("SELECT * FROM leads WHERE email IS NOT NULL AND email != ''")
                    leads = cur.fetchall()

                if not leads:
                    active_jobs[job_id] = {'status': 'completed', 'progress': 'No leads with emails found', 'completed_at': datetime.now().isoformat(), 'results': {'total': 0, 'valid_count': 0, 'invalid_count': 0, 'verified_ids': []}}
                    return

                results = []
                total = len(leads)
                for i, lead in enumerate(leads):
                    email = lead['email'].strip()
                    active_jobs[job_id] = {'status': 'running', 'progress': f'Verifying {i+1}/{total}: {email}', 'started_at': active_jobs.get(job_id, {}).get('started_at', datetime.now().isoformat())}

                    if '@' not in email or '.' not in email.split('@')[1]:
                        status = 'invalid_format'
                        valid = False
                    else:
                        mx = generator.verify_email_mx(email)
                        if not mx['valid']:
                            valid = False
                            status = mx['reason']
                        else:
                            # MX is valid — also check SMTP for full verification
                            smtp = generator.verify_email_smtp(email)
                            valid = smtp['valid']
                            status = 'verified' if valid else smtp.get('reason', 'smtp_rejected')

                    with generator.conn.cursor() as cur:
                        cur.execute("UPDATE leads SET email_verified = %s, verification_status = %s WHERE id = %s", (valid, status, lead['id']))
                    generator.conn.commit()

                    results.append({
                        'id': lead['id'],
                        'name': lead.get('name', ''),
                        'email': email,
                        'valid': valid,
                        'status': status,
                        'company': lead.get('company', '')
                    })

                active_jobs[job_id] = {
                    'status': 'completed',
                    'progress': 'Complete!',
                    'completed_at': datetime.now().isoformat(),
                    'results': {
                        'total': len(results),
                        'valid_count': sum(1 for r in results if r['valid']),
                        'invalid_count': sum(1 for r in results if not r['valid']),
                        'verified_ids': [r['id'] for r in results],
                        'leads': results
                    }
                }
            except Exception as e:
                active_jobs[job_id] = {'status': 'failed', 'error': str(e), 'completed_at': datetime.now().isoformat()}

        thread = threading.Thread(target=run_verify)
        thread.daemon = True
        thread.start()

        return jsonify({
            'success': True,
            'job_id': job_id,
            'message': f'Verifying leads in database...',
            'status_url': f'/api/job-status/{job_id}'
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/discover-emails', methods=['POST'])
def discover_emails():
    try:
        data = request.get_json(silent=True) or {}
        lead_ids = data.get('lead_ids', [])
        job_id = f"discover_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        def run_discover():
            import urllib.parse
            import dns.resolver
            conn = None
            try:
                active_jobs[job_id] = {'status': 'running', 'progress': 'Finding leads to process...', 'started_at': datetime.now().isoformat()}
                log_event('info', 'Starting email discovery', job_id)
                conn = get_db_connection()
                ensure_app_tables(conn)

                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    if lead_ids:
                        cur.execute("SELECT * FROM leads WHERE id = ANY(%s)", (lead_ids,))
                    else:
                        cur.execute("""
                            SELECT * FROM leads
                            WHERE email LIKE '%@unknown.com'
                               OR email LIKE '%join.linkedin@%'
                               OR email IS NULL
                               OR email = ''
                            ORDER BY id
                            LIMIT 200
                        """)
                    leads = cur.fetchall()

                if not leads:
                    active_jobs[job_id]['status'] = 'completed'
                    active_jobs[job_id]['progress'] = 'No leads to process'
                    active_jobs[job_id]['results'] = {'processed': 0, 'fixed': 0}
                    return

                active_jobs[job_id]['progress'] = f'Processing {len(leads)} leads...'
                fixed = 0
                processed = 0

                log_event('info', f'Starting email discovery for {len(leads)} leads', job_id)

                # Common company name -> domain mappings (expanded)
                known_domains = {
                    'snitch': 'snitch.com', 'zara': 'zara.com', 'samsung': 'samsung.com',
                    'luxecho': 'luxecho.com', 'bonacasa': 'bonacasa.com', 'brandstik': 'brandstik.com',
                    'captureblend': 'captureblend.com', 'trident': 'trident.com', 'wine': 'wine.com',
                    'clothingmanufacturers': 'clothingmanufacturers.com', 'mckinsey': 'mckinsey.com',
                    'cosmix': 'cosmix.com', 'zinoin': 'zinoin.com', 'tepid': 'tepid.com',
                    'hennozzles': 'hennozzles.com', 'amazon': 'amazon.com', 'murf': 'murf.ai',
                    'freehand': 'freehand.ai', 'idemand': 'idemand.ai', 'habanero': 'habanerofoods.com',
                    'recreation': 'recreation.com', 'dayout': 'dayout.com', 'marketing': 'marketing.com',
                    'software': 'software.com', 'tech': 'tech.com', 'digital': 'digital.com',
                    'creative': 'creative.com', 'design': 'design.com', 'media': 'media.com',
                    'solutions': 'solutions.com', 'group': 'group.com', 'company': 'company.com',
                }

                def find_domain_from_company(company, lead):
                    if not company:
                        # Try to extract company from position field (e.g., "CEO at Company")
                        if lead.get('position'):
                            pos = lead.get('position', '')
                            if ' at ' in pos:
                                company_from_pos = pos.split(' at ')[-1].strip()
                                company = company_from_pos
                    
                    if not company:
                        return None
                    # Check known domains first
                    company_lower = company.lower().strip()
                    for key, domain in known_domains.items():
                        if re.search(rf'\b{re.escape(key)}\b', company_lower):
                            return domain
                    # Try DNS lookup with common TLDs (with timeout)
                    clean = re.sub(r'[^a-z0-9]', '', company_lower.replace(' ', ''))
                    if len(clean) < 3:
                        return None
                    import socket
                    for tld in ['com', 'in', 'io', 'co']:
                        test = f'{clean}.{tld}'
                        try:
                            old_timeout = socket.getdefaulttimeout()
                            socket.setdefaulttimeout(5)
                            records = dns.resolver.resolve(test, 'MX')
                            socket.setdefaulttimeout(old_timeout)
                            if records:
                                return test
                        except Exception as e:
                            try:
                                socket.setdefaulttimeout(old_timeout)
                            except NameError:
                                pass
                            log_event('debug', f'DNS lookup failed for {test}: {str(e)[:50]}', job_id)
                            continue
                    return None

                for idx, lead in enumerate(leads, 1):
                    processed += 1
                    name = lead.get('name', '')
                    company = lead.get('company', '')
                    lead_id = lead['id']

                    if not name or name.lower() in ('join linkedin', 'join', ''):
                        log_event('debug', f'Skipping lead {lead_id} with bad name: {name}', job_id)
                        continue

                    active_jobs[job_id]['progress'] = f'[{idx}/{len(leads)}] {name}...'

                    domain = None

                    # Step 1: Use existing company_website
                    if lead.get('company_website'):
                        parsed = urllib.parse.urlparse(lead['company_website'])
                        domain = parsed.netloc.replace('www.', '')

                    # Step 2: Find domain from company name
                    if not domain and company:
                        domain = find_domain_from_company(company, lead)
                        if domain:
                            log_event('info', f'Found domain {domain} for {name} ({company})', job_id, {'lead_id': lead_id, 'domain': domain})

                    # Step 3: If still no domain, try name-based domain guessing
                    # (skip this for now - too unreliable)

                    if not domain:
                        log_event('warning', f'No domain found for {name} ({company})', job_id, {'lead_id': lead_id})
                        continue

                    # Generate email patterns
                    parts = name.lower().split()
                    if len(parts) < 2:
                        continue
                    first, last = parts[0], parts[-1]
                    patterns = [
                        f'{first}.{last}@{domain}',
                        f'{first}@{domain}',
                        f'{first[0]}{last}@{domain}',
                        f'{first}_{last}@{domain}',
                        f'{first}{last}@{domain}',
                        f'{last}.{first}@{domain}',
                    ]

                    # Pick best pattern (first.last is most common)
                    best_email = patterns[0]

                    # Update DB
                    with conn.cursor() as cur:
                        cur.execute("""
                            UPDATE leads
                            SET email = %s,
                                email_patterns = %s,
                                company_website = COALESCE(company_website, %s),
                                verification_status = 'discovered',
                                verification_method = 'email_discovery'
                            WHERE id = %s
                        """, (
                            best_email,
                            ' | '.join(patterns),
                            f'https://www.{domain}' if domain else None,
                            lead_id
                        ))
                        conn.commit()

                    fixed += 1
                    log_event('info', f'Discovered email for {name}: {best_email}', job_id, {'lead_id': lead_id, 'email': best_email})
                    active_jobs[job_id]['progress'] = f'[{idx}/{len(leads)}] Found: {best_email}'

                active_jobs[job_id]['status'] = 'completed'
                active_jobs[job_id]['progress'] = f'Done! Fixed {fixed}/{processed} leads'
                active_jobs[job_id]['results'] = {'processed': processed, 'fixed': fixed}
                active_jobs[job_id]['completed_at'] = datetime.now().isoformat()
                log_event('info', f'Email discovery complete: {fixed}/{processed} fixed', job_id)
                log_event('info', f'Email discovery finished: {fixed} leads updated with new emails', job_id)

            except Exception as e:
                active_jobs[job_id] = {'status': 'failed', 'error': str(e), 'completed_at': datetime.now().isoformat()}
                log_event('error', f'Email discovery failed: {e}', job_id)
            finally:
                if conn:
                    conn.close()

        thread = threading.Thread(target=run_discover)
        thread.daemon = True
        thread.start()

        return jsonify({'success': True, 'job_id': job_id, 'status_url': f'/api/job-status/{job_id}'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


if __name__ == '__main__':
    start_followup_worker()
    print("🚀 Starting LinkedIn Lead Generation API Server...")
    print("📡 API running on http://localhost:8080")
    print(f"🌐 Dashboard at http://localhost:8080")
    print("\nAvailable endpoints:")
    print("  GET  /api/health           - Health check")
    print("  GET  /api/campaigns        - List all campaigns")
    print("  GET  /api/leads            - List all leads")
    print("  GET  /api/stats            - Get statistics")
    print("  POST /api/generate-leads   - Start lead generation")
    print("  GET  /api/job-status/:id   - Check job status")
    print("  POST /api/send-emails      - Send emails via EmailFlow")
    print("  POST /api/send-smtp-campaign - Send tracked email via SMTP")
    print("  GET  /api/email-campaigns  - List SMTP campaigns")
    print("  GET  /api/email-sends      - List tracked sends")
    print("  GET  /api/leads/grouped    - Leads grouped by platform/query")
    print("  GET  /api/logs             - App logs for frontend")
    print("  POST /api/run-followups    - Run due unopened follow-ups now")
    print("  GET  /api/integrations     - Check connected services")
    print("  POST /api/scrape-instagram - Scrape Instagram profiles")
    print("  POST /api/scrape-google    - Scrape Google results")
    print("  GET  /api/export-csv       - Export leads to CSV")
    print("  PUT  /api/update-lead/:id  - Update lead info")
    print("  POST /api/verify-emails    - Verify emails (MX + SMTP)")
    print("  POST /api/verify-leads-db  - Verify all/selected leads in DB")
    print("\n")

    app.run(debug=True, use_reloader=False, host='0.0.0.0', port=8080)
