# Rep
# Copyright (c) 2025 Networked Capital Inc. All rights reserved.
# Created by Adam Novak: June 2025

from app import db
from datetime import datetime

class DirectMessage(db.Model):
    __tablename__ = 'direct_messages'
    # Created by migration e5f6a7b8c9d0. Declared here so autogenerate never proposes dropping it.
    __table_args__ = (
        db.Index('ix_direct_messages_sender_recipient', 'sender_id', 'recipient_id'),
    )

    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False, index=True)
    recipient_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete="CASCADE"), nullable=False, index=True)
    text = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    edited_at = db.Column(db.DateTime, nullable=True)  # NEW: Timestamp of last edit (NULL if never edited)
    is_deleted = db.Column(db.Boolean, default=False, nullable=False)  # NEW: Soft delete flag
    # Optionally: status, attachments, etc.

    # Relationships
    sender = db.relationship('User', foreign_keys=[sender_id], backref='sent_direct_messages')
    recipient = db.relationship('User', foreign_keys=[recipient_id], backref='received_direct_messages')

    def as_dict(self, read=None, current_user_id=None):
        ts = self.created_at.strftime("%Y-%m-%dT%H:%M:%SZ")

        # Build grouped reactions (same format as toggle_reaction endpoint)
        reactions_grouped = {}
        for reaction in self.reactions:
            emoji = reaction.emoji
            if emoji not in reactions_grouped:
                reactions_grouped[emoji] = {
                    "emoji": emoji,
                    "count": 0,
                    "userReacted": False,
                    "users": []
                }
            reactions_grouped[emoji]["count"] += 1
            if current_user_id and reaction.user_id == current_user_id:
                reactions_grouped[emoji]["userReacted"] = True
            reactions_grouped[emoji]["users"].append({
                "user_id": reaction.user_id,
                "user_name": f"{reaction.user.fname or ''} {reaction.user.lname or ''}".strip() if reaction.user else ""
            })

        # Embedded user objects must not leak username (== email) — strip it (frontends
        # display name/avatar, never username). Self still gets username via /me + profile.
        sender_dict = self.sender.as_dict() if self.sender else None
        if sender_dict:
            sender_dict.pop('username', None)
        recipient_dict = self.recipient.as_dict() if self.recipient else None
        if recipient_dict:
            recipient_dict.pop('username', None)

        return {
            "id": self.id,
            "sender_id": self.sender_id,
            "sender_name": (
                f"{self.sender.fname or ''} {self.sender.lname or ''}".strip()
                if self.sender else ""
            ),
            "recipient_id": self.recipient_id,
            "text": self.text,
            "timestamp": ts,
            "created_at": ts,        # <-- added alias for iOS decoder
            "sender": sender_dict,
            "recipient": recipient_dict,
            "read": read,
            # NEW: Edit and deletion fields
            "edited_at": self.edited_at.strftime("%Y-%m-%dT%H:%M:%SZ") if self.edited_at else None,
            "is_edited": self.edited_at is not None,  # Convenience flag
            "is_deleted": self.is_deleted,
            # NEW: Reactions (always included, iOS ignores unknown fields)
            "reactions": list(reactions_grouped.values())
        }