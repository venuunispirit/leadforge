# LinkedIn Lead Generation Automation System
## Complete Setup & Usage Guide

This system implements the **10-step lead generation flowchart** you provided:
1. User input
2. Google search query for LinkedIn
3. Playwright scraper (free)
4. Position filter system
5. Company website finder
6. Email pattern generator
7. Free email verification
8. PostgreSQL database
9. CSV export
10. Free email sending

---

## 🚀 Quick Start

### Prerequisites
- Python 3.9+
- PostgreSQL database
- Gmail account (for sending emails)

### Installation

```bash
# 1. Install Python dependencies
pip install -r requirements.txt

# 2. Install Playwright browsers
playwright install chromium

# 3. Set up PostgreSQL database
createdb linkedin_leads

# Or using PostgreSQL CLI:
psql -U postgres
CREATE DATABASE linkedin_leads;
\q
```

---

## ⚙️ Configuration

### 1. Database Setup

Edit the `db_config` in `linkedin_lead_gen.py`:

```python
db_config = {
    'host': 'localhost',        # Your PostgreSQL host
    'database': 'linkedin_leads',
    'user': 'postgres',         # Your PostgreSQL username
    'password': 'your_password' # Your PostgreSQL password
}
```

### 2. Gmail SMTP Setup (for sending emails)

To send emails via Gmail, you need an **App Password**:

1. Go to Google Account: https://myaccount.google.com/
2. Security → 2-Step Verification (enable it)
3. Security → App passwords
4. Generate a new app password for "Mail"
5. Use this password (not your regular Gmail password)

---

## 📖 Usage

### Run the Complete Automation

```bash
python linkedin_lead_gen.py
```

### What it does:

1. **Asks for your search query**
   ```
   Example: "Find CFOs in SaaS companies in India"
   Example: "CTOs at tech startups in San Francisco"
   Example: "Marketing Directors in healthcare companies"
   ```

2. **Searches Google for LinkedIn profiles**
   - Converts your query to: `site:linkedin.com/in [your query]`
   - Extracts LinkedIn profile URLs from results

3. **Scrapes public LinkedIn pages**
   - Extracts: Name, Position, Company
   - No LinkedIn login required (uses public pages)
   - Respects rate limits

4. **Filters for decision makers**
   - Keeps only: CEO, CFO, CMO, CTO, Founder, VP, Director, Head of
   - Filters out non-executive roles

5. **Finds company websites**
   - Google search: "[Company] official website"
   - Extracts domain from search results

6. **Generates email patterns**
   - john@company.com
   - john.smith@company.com
   - jsmith@company.com
   - john_smith@company.com

7. **Verifies emails (FREE)**
   - MX record validation
   - SMTP check (without sending)
   - Mail server existence check
   - Marks emails as "verified" or "unverified"

8. **Saves to PostgreSQL**
   - Stores all lead data
   - Tracks verification status
   - Records campaign metrics

9. **Exports to CSV**
   - Creates `verified_leads.csv`
   - Ready for import to CRM

10. **Sends personalized emails**
    - Custom email templates
    - Personalization: {name}, {company}, {position}
    - Rate limiting to avoid spam flags

---

## 📊 Database Schema

### `leads` table:
```sql
- id (SERIAL PRIMARY KEY)
- name (VARCHAR)
- position (VARCHAR)
- company (VARCHAR)
- linkedin_url (TEXT)
- company_website (TEXT)
- email (VARCHAR)
- email_verified (BOOLEAN)
- verification_status (VARCHAR)
- created_at (TIMESTAMP)
- contacted (BOOLEAN)
- contact_date (TIMESTAMP)
- response (BOOLEAN)
- notes (TEXT)
```

### `campaigns` table:
```sql
- id (SERIAL PRIMARY KEY)
- name (VARCHAR)
- search_query (TEXT)
- total_leads (INTEGER)
- verified_leads (INTEGER)
- contacted (INTEGER)
- responses (INTEGER)
- created_at (TIMESTAMP)
- status (VARCHAR)
```

---

## 📧 Email Template Customization

Edit the email template in `linkedin_lead_gen.py`:

```python
email_template = """Hi {name},

I noticed your role as {position} at {company} and thought I'd reach out.

I'd love to discuss how we can help {company} achieve [specific benefit].

Would you be open to a quick 15-minute call this week?

Best regards,
Your Name
Your Title
Your Company
your@email.com"""
```

**Available placeholders:**
- `{name}` - First name
- `{company}` - Company name
- `{position}` - Their job title

---

## 🎯 Advanced Usage

### Query the Database

```python
import psycopg2
from psycopg2.extras import RealDictCursor

conn = psycopg2.connect(
    host='localhost',
    database='linkedin_leads',
    user='postgres',
    password='your_password'
)

with conn.cursor(cursor_factory=RealDictCursor) as cur:
    # Get all verified leads
    cur.execute("""
        SELECT * FROM leads 
        WHERE email_verified = TRUE
        ORDER BY created_at DESC
    """)
    verified_leads = cur.fetchall()
    
    # Get campaign statistics
    cur.execute("""
        SELECT 
            COUNT(*) as total_leads,
            SUM(CASE WHEN email_verified THEN 1 ELSE 0 END) as verified,
            SUM(CASE WHEN contacted THEN 1 ELSE 0 END) as contacted
        FROM leads
    """)
    stats = cur.fetchone()
    print(stats)
```

### Export Specific Leads

```python
# Export only verified leads from tech companies
cur.execute("""
    SELECT * FROM leads
    WHERE email_verified = TRUE
    AND company LIKE '%Tech%'
""")
```

---

## 🔒 Compliance & Best Practices

### ✅ What's LEGAL:
- Scraping public LinkedIn pages (no login required)
- Google searches for public data
- Free email verification (MX/SMTP checks)
- Sending cold emails (with unsubscribe option)

### ❌ What's NOT LEGAL:
- Logging into LinkedIn to scrape data
- Using LinkedIn's internal API without permission
- Sending spam (always personalize, add unsubscribe)
- Scraping non-public profiles

### Best Practices:
1. **Rate limiting**: Add delays between requests
2. **Personalization**: Customize every email
3. **Unsubscribe**: Always include opt-out link
4. **GDPR/CAN-SPAM**: Follow email marketing laws
5. **Respect robots.txt**: Don't scrape forbidden pages

---

## 🐛 Troubleshooting

### "Could not scrape profiles"
- LinkedIn's HTML structure changed
- Add longer wait times: `await page.wait_for_timeout(5000)`
- Check if LinkedIn blocked your IP (use proxy)

### "Email verification fails"
- Some mail servers block SMTP checks
- Mark email as "unverified" and proceed

### "Database connection error"
- Check PostgreSQL is running: `pg_ctl status`
- Verify credentials in `db_config`

### "Gmail blocks emails"
- Use App Password (not regular password)
- Enable "Less secure app access" (not recommended)
- Stay under 500 emails/day limit

---

## 📈 Integration with Web Dashboard

To connect this automation with the web dashboard:

```javascript
// In your dashboard, call the Python script via backend API
fetch('/api/run-lead-generation', {
    method: 'POST',
    body: JSON.stringify({
        query: "Find CEOs in SaaS companies",
        max_results: 50
    })
});

// Backend endpoint (Node.js example)
app.post('/api/run-lead-generation', async (req, res) => {
    const { query, max_results } = req.body;
    
    // Execute Python script
    const { spawn } = require('child_process');
    const python = spawn('python', ['linkedin_lead_gen.py', query]);
    
    python.stdout.on('data', (data) => {
        console.log(data.toString());
    });
    
    python.on('close', (code) => {
        res.json({ success: true });
    });
});
```

---

## 🎓 Example Workflow

```bash
$ python linkedin_lead_gen.py

🚀 LinkedIn Lead Generation Automation System

📝 Step 01: User input
Enter your search query: Find CTOs in AI companies in Bangalore

🔍 Step 02: Searching Google for LinkedIn profiles...
   ✅ Found 18 LinkedIn profiles

📋 Step 03: Scraping LinkedIn profiles...
   [1/18] ✅ Rajesh Kumar - CTO at TechVision AI
   [2/18] ✅ Priya Sharma - Chief Technology Officer at DataSmart
   ...
   ✅ Successfully scraped 15 profiles

🎯 Step 04: Filtering for decision makers...
   ✅ Rajesh Kumar - CTO at TechVision AI
   ✅ Priya Sharma - Chief Technology Officer at DataSmart
   ✅ 12 decision makers found

🌐 Step 05: Finding company websites...
   [1/12] ✅ TechVision AI → techvisionai.com
   [2/12] ✅ DataSmart → datasmart.io
   ...

📧 Step 06: Generating email patterns...
   ✅ Rajesh Kumar: 5 patterns generated
   ...

✉️ Step 07: Verifying emails (free SMTP/MX check)...
   [1/12] ✅ Rajesh Kumar: rajesh@techvisionai.com VERIFIED
   [2/12] ⚠️  Priya Sharma: Using unverified email
   ...

💾 Step 08: Saving to PostgreSQL database...
   ✅ Saved 12 leads to database

📊 Step 09: Exporting to CSV...
   ✅ Exported 12 leads to verified_leads.csv

📤 Do you want to send personalized emails? (yes/no): yes
   Gmail address: your@gmail.com
   Gmail app password: ****************

📤 Step 10: Sending personalized emails...
   [1/5] ✅ Email sent to Rajesh Kumar
   [2/5] ✅ Email sent to Priya Sharma
   ...

✅ Lead generation complete!
```

---

## 📞 Support

For issues or questions:
1. Check the troubleshooting section above
2. Review PostgreSQL and Playwright logs
3. Test each step individually
4. Verify network connectivity

---

## 🚀 Next Steps

1. **Scale up**: Increase `max_results` to 100+
2. **Automate daily**: Set up cron job to run daily
3. **CRM integration**: Connect to Salesforce/HubSpot
4. **A/B testing**: Test different email templates
5. **Response tracking**: Add webhook for reply detection

---

**Ready to generate leads! 🎯**
