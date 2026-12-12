"""Turn ORM objects into the JSON shapes the frontend (src/types.ts) expects."""
from __future__ import annotations

from typing import Optional

from ..core.models import (
    AdminMessage,
    Claim,
    Conversation,
    Item,
    Match,
    Message,
    Notification,
    User,
)
from ..utils.timeutil import iso


def display_name(u: User) -> str:
    return u.display_name


def file_url(base: str, kind: str, owner_id: str, filename: str) -> str:
    return f"{base}/api/files/{kind}/{owner_id}/{filename}"


def avatar_url(base: str, u: User) -> str:
    return file_url(base, "avatars", u.id, u.avatar) if u.avatar else ""


def user_me(u: User, base: str) -> dict:
    return {
        "id": u.id,
        "email": u.email,
        "fullname": u.fullname or "",
        "role": u.role,
        "avatar": avatar_url(base, u),
        "createdAt": iso(u.created_at),
    }


def user_public(u: User, base: str) -> dict:
    return {"id": u.id, "fullname": display_name(u), "avatar": avatar_url(base, u)}


def item_out(item: Item, base: str, viewer: Optional[User]) -> dict:
    # Reporter email is only visible to the reporter and admins.
    can_see_email = viewer is not None and (viewer.role == "admin" or viewer.id == item.user_id)
    full = [file_url(base, "items", item.id, img.filename) for img in item.images]
    return {
        "id": item.id,
        "userId": item.user_id,
        "userName": display_name(item.user),
        "userEmail": item.user.email if can_see_email else "",
        "itemName": item.item_name,
        "category": item.category,
        "location": item.location,
        "description": item.description,
        "status": item.status,
        "date": iso(item.event_date),
        "verified": bool(item.verified),
        "recovered": bool(item.recovered),
        "recoveredAt": iso(item.recovered_at),
        "recoveredBy": item.recovered_by,
        "returnedAt": iso(item.returned_at),
        "verifiedAt": iso(item.verified_at),
        "createdAt": iso(item.created_at),
        "imageUrls": [f"{u}?thumb=400x400" for u in full],
        "fullImageUrls": full,
    }


def notification_out(n: Notification) -> dict:
    return {
        "id": n.id,
        "userId": n.user_id,
        "itemId": n.item_id or "",
        "message": n.message,
        "read": bool(n.is_read),
        "createdAt": iso(n.created_at),
    }


def claim_out(c: Claim) -> dict:
    return {
        "id": c.id,
        "itemId": c.item_id,
        "itemName": c.item.item_name,
        "userId": c.user_id,
        "userName": display_name(c.user),
        "userEmail": c.user.email,
        "contactNumber": c.contact_number,
        "proof": c.proof,
        "status": c.status,
        "adminNote": c.admin_note,
        "reviewedBy": c.reviewed_by,
        "reviewedAt": iso(c.reviewed_at),
        "createdAt": iso(c.created_at),
    }


def conversation_out(c: Conversation) -> dict:
    return {
        "id": c.id,
        "itemId": c.item_id,
        "itemName": c.item_name,
        "user1Id": c.user1_id,
        "user1Name": display_name(c.user1),
        "user2Id": c.user2_id,
        "user2Name": display_name(c.user2),
        "lastMessage": c.last_message or None,
        "lastMessageAt": iso(c.last_message_at),
        "createdAt": iso(c.created_at),
        "hiddenFor": [h.user_id for h in c.hidden],
    }


def message_out(m: Message) -> dict:
    return {
        "id": m.id,
        "conversationId": m.conversation_id,
        "senderId": m.sender_id,
        "senderName": display_name(m.sender),
        "receiverId": m.receiver_id,
        "text": m.body,
        "read": bool(m.is_read),
        "createdAt": iso(m.created_at),
    }


def admin_message_out(m: AdminMessage) -> dict:
    return {
        "id": m.id,
        "userId": m.user_id,
        "userName": display_name(m.user),
        "userEmail": m.user.email,
        "itemId": m.item_id,
        "itemName": m.item.item_name,
        "senderRole": m.sender_role,
        "text": m.body,
        "read": bool(m.is_read),
        "createdAt": iso(m.created_at),
    }


def match_out(m: Match) -> dict:
    return {
        "id": m.id,
        "lostItemId": m.lost_item_id,
        "foundItemId": m.found_item_id,
        "confidenceScore": m.confidence_score,
        "matchReason": m.match_reason or "",
        "status": m.status,
        "notifiedAt": iso(m.notified_at),
        "createdAt": iso(m.created_at),
    }
