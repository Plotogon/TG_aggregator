from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from tg_aggregator.config import DB_NAME

Base = declarative_base()

engine = create_engine(f"sqlite:///{DB_NAME}")
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
