import random
from datetime import datetime, timedelta
from faker import Faker
from database.models import Customer, Interaction, SessionLocal, SupportTicket, create_tables

fake = Faker()
random.seed(42)
Faker.seed(42)

AGENTS = ["Sarah Connor", "John Smith", "Emily Chen", "David Kumar", "Maria Rodriguez"]
CHANNELS = ["email", "chat", "phone", "web"]
SENTIMENTS = ["positive", "neutral", "neutral", "negative"]

TICKET_TEMPLATES = {
    "billing": [
        ("Double charge on invoice", "I was charged twice for my monthly subscription this billing cycle."),
        ("Refund request for cancelled order", "I cancelled my order within the allowed window but haven't received a refund yet."),
        ("Payment method declined", "My credit card keeps getting declined even though it's valid."),
        ("Unexpected price increase", "My plan price increased without any prior notification."),
    ],
    "technical": [
        ("Cannot log into account", "I'm unable to log in. Password reset emails are not arriving either."),
        ("Mobile app crashing on launch", "The app crashes immediately every time I open it on my iPhone."),
        ("Dashboard loading very slowly", "The analytics dashboard takes over 30 seconds to load."),
        ("API integration stopped working", "Our Salesforce integration suddenly stopped syncing data."),
        ("CSV export producing empty file", "When I export data to CSV the file is always empty."),
    ],
    "returns": [
        ("Defective product received", "The item I received is clearly defective and I'd like to return it."),
        ("Received wrong item in order", "My order contained a completely different product than what I purchased."),
        ("Return status check", "I initiated a return 2 weeks ago but haven't received my refund."),
        ("Item damaged in transit", "The package arrived with visible damage and the product inside is broken."),
    ],
    "account": [
        ("Password reset not working", "The password reset link in my email says it's expired every time I click it."),
        ("Need to update billing email", "I need to update my account email address."),
        ("Account suspended without notice", "My account was suddenly suspended without any warning email."),
        ("Upgrade plan request", "I'd like to upgrade from Basic to Premium. What are the next steps?"),
    ],
    "general": [
        ("Question about bulk export feature", "Is there a way to export all historical data at once?"),
        ("How to set up automated reports", "I can't find documentation on scheduling automated weekly reports."),
        ("Feature request", "Many of our team members would love a dark mode option."),
        ("Onboarding help needed", "We're a new customer and need help getting started."),
    ],
}

RESOLUTION_NOTES = [
    "Issue resolved after resetting customer's session token.",
    "Refund processed successfully. Should appear in 3-5 business days.",
    "Customer was guided through account recovery steps. Access restored.",
    "Technical team identified a server-side bug. Patch deployed.",
    "Replacement shipped with expedited shipping. Tracking number provided.",
    "Billing error confirmed and corrected. Credit applied to next invoice.",
]

NAMED_CUSTOMERS = [
    {"name": "Ema Thompson",    "email": "ema.thompson@example.com",   "phone": "+1-415-555-0142", "plan": "premium",  "status": "active",   "country": "United States", "city": "San Francisco", "purchases": 4820.50},
    {"name": "Alex Rivera",     "email": "alex.rivera@techcorp.com",    "phone": "+1-647-555-0198", "plan": "standard", "status": "active",   "country": "Canada",        "city": "Toronto",       "purchases": 1350.00},
    {"name": "Raj Patel",       "email": "raj.patel@startup.io",        "phone": "+91-98765-43210", "plan": "premium",  "status": "active",   "country": "India",         "city": "Bangalore",     "purchases": 6200.75},
    {"name": "Sarah Kim",       "email": "sarah.kim@digital.co",        "phone": "+82-10-5555-7890","plan": "basic",    "status": "inactive", "country": "South Korea",   "city": "Seoul",         "purchases": 340.00},
    {"name": "Michael Johnson", "email": "m.johnson@enterprise.com",    "phone": "+44-20-7946-0128","plan": "premium",  "status": "active",   "country": "United Kingdom","city": "London",        "purchases": 9100.20},
    {"name": "Priya Sharma",    "email": "priya.sharma@cloudbiz.in",    "phone": "+91-9876-012345", "plan": "standard", "status": "active",   "country": "India",         "city": "Mumbai",        "purchases": 2100.00},
    {"name": "Carlos Mendez",   "email": "carlos.mendez@latech.mx",     "phone": "+52-55-5555-1234","plan": "basic",    "status": "suspended","country": "Mexico",        "city": "Mexico City",   "purchases": 580.00},
]


def rand_date(start, end):
    delta = end - start
    return start + timedelta(seconds=random.randint(0, int(delta.total_seconds())))


def seed_database(verbose=True):
    create_tables()
    db = SessionLocal()

    try:
        db.query(Interaction).delete()
        db.query(SupportTicket).delete()
        db.query(Customer).delete()
        db.commit()

        customers = []

        for nc in NAMED_CUSTOMERS:
            joined = rand_date(datetime(2022, 1, 1), datetime(2023, 6, 1))
            last   = rand_date(datetime(2024, 10, 1), datetime(2025, 1, 10))
            c = Customer(
                name=nc["name"], email=nc["email"], phone=nc["phone"],
                plan=nc["plan"], status=nc["status"],
                joined_date=joined, last_activity=last,
                total_purchases=nc["purchases"],
                country=nc["country"], city=nc["city"],
            )
            db.add(c)
            customers.append(c)

        for _ in range(13):
            joined = rand_date(datetime(2021, 1, 1), datetime(2024, 6, 1))
            last   = rand_date(datetime(2024, 8, 1), datetime(2025, 1, 10))
            c = Customer(
                name=fake.name(), email=fake.unique.email(),
                phone=fake.phone_number()[:20],
                plan=random.choice(["basic", "standard", "premium"]),
                status=random.choice(["active", "active", "active", "inactive", "suspended"]),
                joined_date=joined, last_activity=last,
                total_purchases=round(random.uniform(0, 12000), 2),
                country=fake.country(), city=fake.city(),
            )
            db.add(c)
            customers.append(c)

        db.commit()

        ticket_pairs = []
        named_names  = {nc["name"] for nc in NAMED_CUSTOMERS}

        for customer in customers:
            num = random.randint(3, 8) if customer.name in named_names else random.randint(1, 5)
            for _ in range(num):
                category = random.choice(list(TICKET_TEMPLATES.keys()))
                title, desc = random.choice(TICKET_TEMPLATES[category])
                status   = random.choice(["open", "in_progress", "resolved", "resolved", "closed"])
                priority = random.choice(["low", "medium", "medium", "high", "critical"])
                created  = rand_date(customer.joined_date, datetime(2025, 1, 10))
                resolved = None
                if status in ("resolved", "closed"):
                    resolved = created + timedelta(hours=random.randint(1, 96))

                t = SupportTicket(
                    customer_id=customer.id,
                    title=title, description=desc,
                    status=status, priority=priority, category=category,
                    created_at=created, resolved_at=resolved,
                    agent_name=random.choice(AGENTS),
                    resolution_notes=random.choice(RESOLUTION_NOTES) if resolved else None,
                    satisfaction_score=random.randint(1, 5) if resolved else None,
                    sentiment=random.choice(SENTIMENTS),
                )
                db.add(t)
                ticket_pairs.append((t, customer))

        db.commit()

        for customer in customers:
            scores = [
                t.satisfaction_score
                for t, c in ticket_pairs
                if c.id == customer.id and t.satisfaction_score is not None
            ]
            customer.satisfaction_avg = round(sum(scores) / len(scores), 2) if scores else None
        db.commit()

        for ticket, customer in ticket_pairs:
            for i in range(random.randint(1, 4)):
                direction = "inbound" if i % 2 == 0 else "outbound"
                db.add(Interaction(
                    customer_id=customer.id,
                    ticket_id=ticket.id,
                    channel=random.choice(CHANNELS),
                    message=fake.paragraph(nb_sentences=random.randint(1, 3)),
                    direction=direction,
                    timestamp=ticket.created_at + timedelta(hours=i * random.randint(1, 12)),
                    agent_name=ticket.agent_name if direction == "outbound" else None,
                ))

        db.commit()

        if verbose:
            print(f"✅ Seeded: {len(customers)} customers | {len(ticket_pairs)} tickets")

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
