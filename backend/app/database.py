from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import datetime

SQLALCHEMY_DATABASE_URL = "sqlite:///./translator.db"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class TranslationJob(Base):
    __tablename__ = "translation_jobs"

    id = Column(String, primary_key=True, index=True)
    filename = Column(String)
    target_language = Column(String)
    tone = Column(String)
    status = Column(String, default="pending")  # pending, processing, completed, error
    progress = Column(Float, default=0.0)
    total_pages = Column(Integer, default=0)
    current_page = Column(Integer, default=0)
    output_pdf_path = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    error_message = Column(String, nullable=True)

Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
