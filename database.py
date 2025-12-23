"""
Database models and setup for TrackVault
"""
from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, ForeignKey, Boolean, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
from config import DB_PATH

Base = declarative_base()
engine = create_engine(f"sqlite:///{DB_PATH}", echo=False)
Session = sessionmaker(bind=engine)


class Athlete(Base):
    """Athlete profile"""
    __tablename__ = "athletes"

    id = Column(Integer, primary_key=True)
    external_id = Column(String(100), unique=True)  # ID from source
    name = Column(String(200), nullable=False)
    first_name = Column(String(100))
    last_name = Column(String(100))
    gender = Column(String(10))  # M, F
    birth_year = Column(Integer)
    country = Column(String(100))
    country_code = Column(String(10))
    team = Column(String(200))  # School/Club
    state = Column(String(50))
    level = Column(String(50))  # HS, College, Pro

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    results = relationship("Result", back_populates="athlete")


class Meet(Base):
    """Competition/Meet"""
    __tablename__ = "meets"

    id = Column(Integer, primary_key=True)
    external_id = Column(String(100))
    name = Column(String(300), nullable=False)
    date = Column(DateTime)
    end_date = Column(DateTime)
    venue = Column(String(200))
    city = Column(String(100))
    state = Column(String(50))
    country = Column(String(100))
    country_code = Column(String(10))
    level = Column(String(50))  # HS, College, Pro, International
    indoor = Column(Boolean, default=False)

    created_at = Column(DateTime, default=datetime.utcnow)

    results = relationship("Result", back_populates="meet")


class Result(Base):
    """Individual performance/result"""
    __tablename__ = "results"

    id = Column(Integer, primary_key=True)
    athlete_id = Column(Integer, ForeignKey("athletes.id"))
    meet_id = Column(Integer, ForeignKey("meets.id"))

    event = Column(String(50), nullable=False)  # 100m, 5000m, Mile, etc.
    event_type = Column(String(20))  # track, field, xc, road
    distance_meters = Column(Float)  # Normalized distance

    # Performance
    mark = Column(String(50))  # Original time/distance string
    time_seconds = Column(Float)  # Time in seconds (for running events)
    distance_result = Column(Float)  # For field events (meters)
    points = Column(Integer)  # For multi-events

    place = Column(Integer)
    round = Column(String(50))  # Heat, Semi, Final
    wind = Column(Float)

    # Flags
    is_pr = Column(Boolean, default=False)
    is_sr = Column(Boolean, default=False)  # Season record

    # Athlete info at time of performance
    grade = Column(String(10))  # FR, SO, JR, SR for college/HS
    age = Column(Integer)

    created_at = Column(DateTime, default=datetime.utcnow)

    athlete = relationship("Athlete", back_populates="results")
    meet = relationship("Meet", back_populates="results")


class Ranking(Base):
    """Pre-computed rankings"""
    __tablename__ = "rankings"

    id = Column(Integer, primary_key=True)
    athlete_id = Column(Integer, ForeignKey("athletes.id"))
    result_id = Column(Integer, ForeignKey("results.id"))

    event = Column(String(50), nullable=False)
    gender = Column(String(10))
    level = Column(String(50))  # HS, College, Pro
    scope = Column(String(50))  # National, State, Conference
    scope_value = Column(String(100))  # e.g., "California", "Big Ten"
    year = Column(Integer)

    rank = Column(Integer)
    mark = Column(String(50))
    time_seconds = Column(Float)

    updated_at = Column(DateTime, default=datetime.utcnow)


class Team(Base):
    """Team/School"""
    __tablename__ = "teams"

    id = Column(Integer, primary_key=True)
    external_id = Column(String(100))
    name = Column(String(200), nullable=False)
    short_name = Column(String(100))
    mascot = Column(String(100))
    city = Column(String(100))
    state = Column(String(50))
    country = Column(String(100))
    level = Column(String(50))  # HS, College, Club
    division = Column(String(50))  # D1, D2, D3, etc.
    conference = Column(String(100))

    created_at = Column(DateTime, default=datetime.utcnow)


def init_db():
    """Create all tables"""
    Base.metadata.create_all(engine)
    print(f"Database initialized at {DB_PATH}")


def get_session():
    """Get a new database session"""
    return Session()


if __name__ == "__main__":
    init_db()
