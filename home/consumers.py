import json

from channels.generic.websocket import AsyncWebsocketConsumer


class RoomConsumer(AsyncWebsocketConsumer):
    """Pushes a lightweight notification to everyone in a room whenever
    server-side state changes (join, deal, bet, reveal, reset). Clients
    react by reloading rather than the server pushing full state, since
    the templates are still server-rendered."""

    async def connect(self):
        self.room_code = self.scope["url_route"]["kwargs"]["room_code"]
        self.group_name = f"room_{self.room_code}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def room_update(self, event):
        await self.send(text_data=json.dumps({
            "event": event.get("event", "update"),
            **(event.get("data") or {}),
        }))
