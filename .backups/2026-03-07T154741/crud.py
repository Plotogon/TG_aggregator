from sqlalchemy.orm import Session
from tg_aggregator.models import Channel, Filter, Message
from typing import List, Optional

def create_channel(db: Session, name: str, type: str):
    db_channel = Channel(name=name, type=type)
    db.add(db_channel)
    db.commit()
    db.refresh(db_channel)
    return db_channel

def get_channel_by_name(db: Session, name: str):
    return db.query(Channel).filter(Channel.name == name).first()

def get_channel_by_id(db: Session, channel_id: int):
    return db.query(Channel).filter(Channel.id == channel_id).first()

def get_all_channels(db: Session):
    return db.query(Channel).all()

def delete_channel(db: Session, name: str):
    channel = get_channel_by_name(db, name)
    if channel:
        db.delete(channel)
        db.commit()
        return True
    return False

def create_filter(db: Session, channel_id: int, type: str, keyword: str):
    db_filter = Filter(channel_id=channel_id, type=type, keyword=keyword)
    db.add(db_filter)
    db.commit()
    db.refresh(db_filter)
    return db_filter

def get_filters_by_channel(db: Session, channel_id: int):
    return db.query(Filter).filter(Filter.channel_id == channel_id).all()

def delete_filter(db: Session, channel_id: int, keyword: str):
    db_filter = db.query(Filter).filter(Filter.channel_id == channel_id, Filter.keyword == keyword).first()
    if db_filter:
        db.delete(db_filter)
        db.commit()
        return True
    return False

def add_message(db: Session, channel_id: int, text: str, url: str, timestamp):
    # Check if message already exists (optional, could use a unique constraint or hash)
    # For now, just add it. In production, we might want to check for duplicates by URL or hash.
    db_message = Message(channel_id=channel_id, text=text, url=url, timestamp=timestamp)
    db.add(db_message)
    db.commit()
    db.refresh(db_message)
    return db_message

def get_unsent_messages(db: Session, category: Optional[str] = None):
    query = db.query(Message).join(Channel).filter(Message.sent_to_user == False)
    if category:
        query = query.filter(Channel.type == category)
    return query.all()

def mark_messages_as_sent(db: Session, message_ids: List[int]):
    db.query(Message).filter(Message.id.in_(message_ids)).update({Message.sent_to_user: True}, synchronize_session=False)
    db.commit()
