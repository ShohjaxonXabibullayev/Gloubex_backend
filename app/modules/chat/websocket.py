import logging
import uuid
from typing import Dict, List, Any
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import async_session
from app.core.security import decode_token
from app.modules.auth.models import User
from app.modules.chat.models import Conversation, Message
from app.modules.chat.service import ChatService

logger = logging.getLogger(__name__)
router = APIRouter()

class ConnectionManager:
    """Manages in-memory active WebSocket connections per user ID."""

    def __init__(self):
        self.active_connections: Dict[str, List[WebSocket]] = {}

    async def connect(self, user_id: str, websocket: WebSocket):
        if user_id not in self.active_connections:
            self.active_connections[user_id] = []
        self.active_connections[user_id].append(websocket)
        logger.info(f"User {user_id} connected via WebSocket. Active sessions: {len(self.active_connections[user_id])}")

    def disconnect(self, user_id: str, websocket: WebSocket):
        if user_id in self.active_connections:
            if websocket in self.active_connections[user_id]:
                self.active_connections[user_id].remove(websocket)
            if not self.active_connections[user_id]:
                del self.active_connections[user_id]
        logger.info(f"User {user_id} disconnected from WebSocket.")

    async def send_personal_message(self, message: dict, user_id: str):
        connections = self.active_connections.get(user_id, [])
        for connection in connections:
            try:
                await connection.send_json(message)
            except Exception as e:
                logger.warning(f"Failed to send WS message to user {user_id}: {e}")

manager = ConnectionManager()

@router.websocket("/ws/chat")
async def chat_websocket_endpoint(
    websocket: WebSocket,
    token: str = Query(...)
):
    await websocket.accept()
    
    # 1. Authenticate token
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        await websocket.close(code=4001, reason="Invalid or expired token")
        return

    user_id_str = payload.get("sub")
    if not user_id_str:
        await websocket.close(code=4002, reason="Invalid token payload")
        return

    try:
        user_uuid = uuid.UUID(user_id_str)
    except ValueError:
        await websocket.close(code=4003, reason="Invalid user ID in token")
        return

    # Connect user
    await manager.connect(user_id_str, websocket)

    try:
        while True:
            # Receive text/json frame from client
            data = await websocket.receive_json()
            event_type = data.get("type")
            conversation_id_str = data.get("conversation_id")

            if not event_type or not conversation_id_str:
                continue

            try:
                conversation_id = uuid.UUID(conversation_id_str)
            except ValueError:
                continue

            # Query conversation thread to identify buyer & seller
            async with async_session() as db:
                stmt = select(Conversation).where(Conversation.id == conversation_id)
                res = await db.execute(stmt)
                conv = res.scalar_one_or_none()
                if not conv:
                    continue

                if conv.buyer_id != user_uuid and conv.seller_id != user_uuid:
                    # User is not a participant
                    continue

                if conv.is_blocked:
                    # Conversation is blocked
                    continue

                other_user_id = str(conv.seller_id if conv.buyer_id == user_uuid else conv.buyer_id)

                if event_type == "message":
                    content = data.get("content", "").strip()
                    message_type = data.get("message_type", "text")
                    if not content:
                        continue

                    # Save message to database
                    chat_service = ChatService(db)
                    msg = await chat_service.create_message(
                        conversation_id=conversation_id,
                        sender_id=user_uuid,
                        content=content,
                        message_type=message_type
                    )
                    await db.commit()

                    # Broadcast message payload
                    message_payload = {
                        "type": "message",
                        "id": str(msg.id),
                        "conversation_id": str(conversation_id),
                        "sender_id": user_id_str,
                        "content": content,
                        "message_type": message_type,
                        "status": "sent",
                        "created_at": msg.created_at.isoformat()
                    }
                    await manager.send_personal_message(message_payload, user_id_str)
                    await manager.send_personal_message(message_payload, other_user_id)

                    # Send push notification if other user is offline
                    if other_user_id not in manager.active_connections:
                        stmt_sender = select(User).where(User.id == user_uuid)
                        sender_res = await db.execute(stmt_sender)
                        sender_user = sender_res.scalar_one_or_none()
                        sender_name = (f"{sender_user.first_name} {sender_user.last_name or ''}").strip() if sender_user else "Foydalanuvchi"
                        
                        from app.modules.notifications.service import NotificationService
                        notif_service = NotificationService(db)
                        await notif_service.create(
                            user_id=uuid.UUID(other_user_id),
                            notification_type="chat_message",
                            title=sender_name,
                            body=content if message_type == "text" else "[Rasm]",
                            data={
                                "click_action": "chat",
                                "conversation_id": str(conversation_id),
                                "sender_id": user_id_str,
                            },
                            send_push=True
                        )

                elif event_type == "typing":
                    is_typing = bool(data.get("is_typing", False))
                    typing_payload = {
                        "type": "typing",
                        "conversation_id": str(conversation_id),
                        "user_id": user_id_str,
                        "is_typing": is_typing
                    }
                    # Send to the other user
                    await manager.send_personal_message(typing_payload, other_user_id)

                elif event_type == "read":
                    message_id_str = data.get("message_id")
                    if not message_id_str:
                        continue
                    try:
                        message_id = uuid.UUID(message_id_str)
                    except ValueError:
                        continue

                    # Update message status to read
                    msg_stmt = select(Message).where(Message.id == message_id)
                    msg_res = await db.execute(msg_stmt)
                    msg = msg_res.scalar_one_or_none()
                    if msg and msg.sender_id != user_uuid:
                        msg.status = "read"
                        await db.commit()

                        read_payload = {
                            "type": "read",
                            "conversation_id": str(conversation_id),
                            "message_id": message_id_str,
                            "status": "read"
                        }
                        await manager.send_personal_message(read_payload, other_user_id)

                elif event_type == "edit":
                    message_id_str = data.get("message_id")
                    content = data.get("content", "").strip()
                    if not message_id_str or not content:
                        continue
                    try:
                        message_id = uuid.UUID(message_id_str)
                    except ValueError:
                        continue

                    msg_stmt = select(Message).where(Message.id == message_id)
                    msg_res = await db.execute(msg_stmt)
                    msg = msg_res.scalar_one_or_none()
                    if msg and msg.sender_id == user_uuid:
                        msg.content = content
                        await db.commit()

                        edit_payload = {
                            "type": "message_updated",
                            "id": message_id_str,
                            "conversation_id": str(conversation_id),
                            "content": content,
                            "edited": True,
                        }
                        await manager.send_personal_message(edit_payload, user_id_str)
                        await manager.send_personal_message(edit_payload, other_user_id)

                elif event_type == "delete":
                    message_id_str = data.get("message_id")
                    if not message_id_str:
                        continue
                    try:
                        message_id = uuid.UUID(message_id_str)
                    except ValueError:
                        continue

                    msg_stmt = select(Message).where(Message.id == message_id)
                    msg_res = await db.execute(msg_stmt)
                    msg = msg_res.scalar_one_or_none()
                    if msg and msg.sender_id == user_uuid:
                        await db.delete(msg)
                        await db.commit()

                        delete_payload = {
                            "type": "message_deleted",
                            "conversation_id": str(conversation_id),
                            "message_id": message_id_str,
                        }
                        await manager.send_personal_message(delete_payload, user_id_str)
                        await manager.send_personal_message(delete_payload, other_user_id)

    except WebSocketDisconnect:
        manager.disconnect(user_id_str, websocket)
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id_str}: {e}", exc_info=True)
        manager.disconnect(user_id_str, websocket)
