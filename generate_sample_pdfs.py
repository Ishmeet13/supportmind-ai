"""
Generates 4 sample policy PDF documents for the demo.
Run: python generate_sample_pdfs.py
"""
from pathlib import Path

POLICIES = {
    "refund_policy.txt": """ACME CORP — REFUND & CANCELLATION POLICY
Version 2.4 | Effective Date: January 1, 2024

1. OVERVIEW
At ACME Corp, customer satisfaction is our top priority. This policy outlines the conditions under which refunds are granted.

2. ELIGIBILITY FOR REFUNDS

2.1 Digital Products and Software Licenses
- Full refund within 14 days of purchase if the product is unused and undownloaded.
- Partial refund (50%) between 14-30 days if fewer than 20% of features have been used.
- No refund after 30 days for digital products.

2.2 Physical Products
- Full refund within 30 days of delivery for unopened products in original packaging.
- Full refund within 30 days for defective or incorrectly shipped items.
- Exchange only between 30-60 days for defective items with valid proof of purchase.
- No refund or exchange after 60 days unless covered under warranty.

2.3 Subscription Plans
- Annual subscriptions: Pro-rata refund for unused months if cancelled within the first 60 days.
- Monthly subscriptions: No refund for the current billing period; cancellation takes effect at next renewal.
- Free trial to paid conversion: Full refund if requested within 48 hours of first charge.

3. NON-REFUNDABLE ITEMS
- Downloaded or activated software license keys
- Consumed service credits or API call packs
- Custom development or professional services already delivered
- Third-party products purchased through our marketplace
- Accounts suspended for Terms of Service violations

4. REFUND PROCESS
Submit a refund request through:
- Email: refunds@acmecorp.com
- Support portal: support.acmecorp.com/refunds
- Phone: 1-800-ACME-001 (Monday-Friday, 9 AM-6 PM EST)

Processing time: 5-7 business days. Credit card refunds appear within 3-10 business days.

5. EXCEPTIONS
Exceptions may be made for natural disasters, documented medical emergencies, or billing system errors on our part.
""",
    "return_policy.txt": """ACME CORP — PRODUCT RETURN POLICY
Version 1.8 | Effective Date: March 15, 2024

1. RETURN WINDOW
- 30 days for standard products
- 60 days for Premium plan customers
- 90 days for products with documented defects at time of purchase

2. CONDITION REQUIREMENTS
- Original packaging with box, manual, and accessories
- Unused or minimally used (less than 10 hours for hardware)
- No physical damage caused by the customer
- Serial number intact and matching the original order

3. RETURN SHIPPING
ACME Corp provides prepaid return shipping labels for:
- Defective products (full coverage)
- Incorrectly shipped items (full coverage)
- Items covered under our Satisfaction Guarantee

Customer covers return shipping for:
- Change of mind returns
- Incompatibility issues not caused by product defect
- Returns after 30 days unless defective

4. RETURN PROCESS
Step 1: Initiate at returns.acmecorp.com or contact support
Step 2: Receive a Return Merchandise Authorization (RMA) number
Step 3: Pack securely with RMA number on the outside of the box
Step 4: Drop off at any UPS, FedEx, or USPS location
Step 5: Receive confirmation email when warehouse receives it
Step 6: Refund or replacement processed within 5-7 business days

5. REPLACEMENT vs REFUND
- Full refund to original payment method
- Store credit (110% of purchase price — 10% bonus)
- Direct replacement with the same product

6. DAMAGED IN TRANSIT
Document damage with photographs before opening. Contact support within 48 hours of delivery. We will arrange immediate replacement at no cost.
""",
    "privacy_policy.txt": """ACME CORP — PRIVACY POLICY
Version 3.1 | Last Updated: November 1, 2024

1. INTRODUCTION
ACME Corp respects your privacy and is committed to protecting your personal data. This policy explains how we collect, use, and safeguard your information.

2. INFORMATION WE COLLECT

2.1 Information You Provide
- Account registration data (name, email, password hash)
- Billing information (processed via Stripe; we never store raw card numbers)
- Support tickets and communications
- Product feedback and survey responses

2.2 Information We Collect Automatically
- Usage data (features accessed, session duration)
- Device information (browser type, OS, IP address)
- Log data (error reports, API call logs)
- Cookies and similar tracking technologies

3. HOW WE USE YOUR INFORMATION
- Provide and improve our services
- Process transactions and send billing communications
- Respond to support requests
- Send product updates and marketing (with your consent)
- Detect fraud and ensure platform security
- Comply with legal obligations

4. DATA SHARING
We do NOT sell your personal data. We share data only with:
- Service providers under strict data processing agreements
- Law enforcement when legally required
- Business partners with your explicit consent

5. DATA RETENTION
- Active account data: retained for the duration of the relationship
- Support ticket records: 3 years after ticket closure
- Billing records: 7 years (legal requirement)
- Deleted account data: purged within 30 days

6. YOUR RIGHTS
- Access your personal data (GDPR Article 15)
- Correct inaccurate data (GDPR Article 16)
- Request deletion (GDPR Article 17)
- Data portability (GDPR Article 20)
- Opt out of marketing communications

Contact privacy@acmecorp.com to exercise these rights.
""",
    "sla_policy.txt": """ACME CORP — SERVICE LEVEL AGREEMENT (SLA)
Version 2.0 | Effective Date: January 1, 2024

1. UPTIME COMMITMENTS
Plan         | Monthly Uptime | Credits if Breached
Basic        | 99.5%          | 5% of monthly fee
Standard     | 99.9%          | 10% of monthly fee
Premium      | 99.99%         | 25% of monthly fee

Uptime is measured on a rolling 30-day basis and excludes scheduled maintenance windows.

2. SCHEDULED MAINTENANCE
- Regular windows: Tuesdays 2:00-4:00 AM UTC and Saturdays 1:00-5:00 AM UTC
- Emergency maintenance: 2-hour advance notice via status.acmecorp.com and email
- Planned major updates: 7-day advance notice

3. SUPPORT RESPONSE TIMES
Priority Level | Basic    | Standard | Premium
Critical P1    | 4 hours  | 2 hours  | 30 minutes
High P2        | 8 hours  | 4 hours  | 1 hour
Medium P3      | 24 hours | 12 hours | 4 hours
Low P4         | 72 hours | 48 hours | 24 hours

Response times are measured from ticket creation to first agent response.
Basic and Standard: business hours only (9 AM-6 PM EST Mon-Fri).
Premium: 24/7/365 support.

4. PRIORITY DEFINITIONS
P1 Critical: Complete service outage, no workaround, financial impact
P2 High: Major functionality unavailable, workaround impractical
P3 Medium: Feature degraded, workaround available
P4 Low: Cosmetic issues, questions, feature requests

5. SLA CREDITS
- Applied automatically to next invoice
- Capped at 50% of monthly fee per month
- Non-transferable, no cash value

6. EXCLUSIONS
SLA does not cover downtime from:
- Customer misuse
- Third-party service failures
- Force majeure events
- Beta or preview features
""",
}


def generate():
    out_dir = Path("data/sample_pdfs")
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        from reportlab.lib.pagesizes import letter
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.lib.units import inch
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        styles = getSampleStyleSheet()
        created = []

        for txt_name, content in POLICIES.items():
            pdf_name = txt_name.replace(".txt", ".pdf")
            out_path = out_dir / pdf_name

            doc   = SimpleDocTemplate(str(out_path), pagesize=letter,
                                      rightMargin=inch, leftMargin=inch,
                                      topMargin=inch, bottomMargin=inch)
            story = []
            for line in content.strip().split("\n"):
                stripped = line.strip()
                if not stripped:
                    story.append(Spacer(1, 6))
                    continue
                if stripped.isupper() and len(stripped) > 10:
                    story.append(Paragraph(stripped, styles["Heading1"]))
                elif len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in ".":
                    story.append(Paragraph(stripped, styles["Heading2"]))
                else:
                    story.append(Paragraph(stripped, styles["Normal"]))
                story.append(Spacer(1, 3))
            doc.build(story)
            created.append(str(out_path))
            print(f"  ✅ {pdf_name}")

        return created

    except ImportError:
        # fall back to plain text if reportlab not installed
        created = []
        for txt_name, content in POLICIES.items():
            out_path = out_dir / txt_name
            out_path.write_text(content.strip())
            created.append(str(out_path))
            print(f"  ✅ {txt_name} (text)")
        return created


if __name__ == "__main__":
    print("Generating sample policy documents…")
    files = generate()
    print(f"\nDone — {len(files)} files in data/sample_pdfs/")
