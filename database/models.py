from datetime import datetime
from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, relationship, sessionmaker
import config


engine = create_engine(config.DATABASE_URL, echo=False, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"

    id              = Column(Integer, primary_key=True)
    name            = Column(String(100), nullable=False)
    email           = Column(String(255), unique=True, nullable=False, index=True)
    phone           = Column(String(30))
    plan            = Column(String(50), default="basic")
    status          = Column(String(20), default="active")
    joined_date     = Column(DateTime, default=datetime.utcnow)
    last_activity   = Column(DateTime, default=datetime.utcnow)
    total_purchases = Column(Float, default=0.0)
    country         = Column(String(100))
    city            = Column(String(100))
    satisfaction_avg = Column(Float, nullable=True)

    tickets      = relationship("SupportTicket", back_populates="customer", cascade="all, delete-orphan")
    interactions = relationship("Interaction", back_populates="customer", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id":               self.id,
            "name":             self.name,
            "email":            self.email,
            "phone":            self.phone,
            "plan":             self.plan,
            "status":           self.status,
            "joined_date":      self.joined_date.isoformat() if self.joined_date else None,
            "last_activity":    self.last_activity.isoformat() if self.last_activity else None,
            "total_purchases":  self.total_purchases,
            "country":          self.country,
            "city":             self.city,
            "satisfaction_avg": self.satisfaction_avg,
        }


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id                = Column(Integer, primary_key=True)
    customer_id       = Column(Integer, ForeignKey("customers.id"), nullable=False)
    title             = Column(String(255), nullable=False)
    description       = Column(Text)
    status            = Column(String(20), default="open")
    priority          = Column(String(20), default="medium")
    category          = Column(String(50))
    created_at        = Column(DateTime, default=datetime.utcnow)
    updated_at        = Column(DateTime, default=datetime.utcnow)
    resolved_at       = Column(DateTime, nullable=True)
    agent_name        = Column(String(100))
    resolution_notes  = Column(Text, nullable=True)
    satisfaction_score = Column(Integer, nullable=True)
    sentiment         = Column(String(20), nullable=True)

    customer     = relationship("Customer", back_populates="tickets")
    interactions = relationship("Interaction", back_populates="ticket", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id":                 self.id,
            "customer_id":        self.customer_id,
            "title":              self.title,
            "description":        self.description,
            "status":             self.status,
            "priority":           self.priority,
            "category":           self.category,
            "created_at":         self.created_at.isoformat() if self.created_at else None,
            "resolved_at":        self.resolved_at.isoformat() if self.resolved_at else None,
            "agent_name":         self.agent_name,
            "resolution_notes":   self.resolution_notes,
            "satisfaction_score": self.satisfaction_score,
            "sentiment":          self.sentiment,
        }


class Interaction(Base):
    __tablename__ = "interactions"

    id          = Column(Integer, primary_key=True)
    customer_id = Column(Integer, ForeignKey("customers.id"), nullable=False)
    ticket_id   = Column(Integer, ForeignKey("support_tickets.id"), nullable=True)
    channel     = Column(String(50))
    message     = Column(Text)
    direction   = Column(String(10))
    timestamp   = Column(DateTime, default=datetime.utcnow)
    agent_name  = Column(String(100), nullable=True)

    customer = relationship("Customer", back_populates="interactions")
    ticket   = relationship("SupportTicket", back_populates="interactions")

    def to_dict(self):
        return {
            "id":          self.id,
            "customer_id": self.customer_id,
            "ticket_id":   self.ticket_id,
            "channel":     self.channel,
            "message":     self.message,
            "direction":   self.direction,
            "timestamp":   self.timestamp.isoformat() if self.timestamp else None,
            "agent_name":  self.agent_name,
        }


def create_tables():
    Base.metadata.create_all(engine)
