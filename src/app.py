import json
import os
import uuid
from datetime import datetime
from decimal import Decimal

import boto3

# --- DynamoDB setup ---

dynamodb = boto3.resource("dynamodb")

LOBBIES_TABLE_NAME = os.environ.get("LOBBIES_TABLE_NAME", "Lobbies")
MATCH_QUEUE_TABLE_NAME = os.environ.get("MATCH_QUEUE_TABLE_NAME", "MatchQueue")
MATCHES_TABLE_NAME = os.environ.get("MATCHES_TABLE_NAME", "Matches")

lobbies_table = dynamodb.Table(LOBBIES_TABLE_NAME)
match_queue_table = dynamodb.Table(MATCH_QUEUE_TABLE_NAME)
matches_table = dynamodb.Table(MATCHES_TABLE_NAME)


# --- Helpers ---

def _default_serializer(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f"Type not serializable: {type(obj)}")


def _response(status_code, body_dict):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
        },
        "body": json.dumps(body_dict, default=_default_serializer),
    }


# --- Main Lambda handler (router) ---

def handler(event, context):
    """
    Simple router based on HTTP path + method.
    """
    path = event.get("path", "")
    method = event.get("httpMethod", "GET")

    # Health check
    if path in ("/", "/test"):
        return _response(200, {"message": "Multiplayer backend alive"})

    # Lobby routes
    if path == "/lobbies" and method == "POST":
        return create_lobby(event)
    if path == "/lobbies" and method == "GET":
        return list_lobbies(event)
    if path.startswith("/lobbies/") and path.endswith("/join") and method == "POST":
        return join_lobby(event)

    # Matchmaking routes
    if path == "/matchmaking/join" and method == "POST":
        return join_matchmaking(event)
    if path.startswith("/matchmaking/status/") and method == "GET":
        return get_match_status(event)

    return _response(404, {"message": "Not found", "path": path, "method": method})


# --- Lobby endpoints ---

def create_lobby(event):
    body = json.loads(event.get("body") or "{}")

    host_player_id = body["hostPlayerId"]
    game_mode = body.get("gameMode", "casual")
    region = body.get("region", "NA")
    max_players = int(body.get("maxPlayers", 4))

    lobby_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat() + "Z"

    item = {
        "lobbyId": lobby_id,
        "hostPlayerId": host_player_id,
        "gameMode": game_mode,
        "region": region,
        "maxPlayers": max_players,
        "players": [host_player_id],
        "status": "OPEN",
        "createdAt": now,
    }

    lobbies_table.put_item(Item=item)

    return _response(201, item)


def list_lobbies(event):
    # MVP: scan table; later we could add filters or a GSI
    resp = lobbies_table.scan()
    items = resp.get("Items", [])

    open_lobbies = [l for l in items if l.get("status") == "OPEN"]

    return _response(200, {"lobbies": open_lobbies})


def join_lobby(event):
    path = event.get("path", "")
    # /lobbies/{lobbyId}/join
    parts = path.split("/")
    lobby_id = parts[2] if len(parts) >= 3 else None

    if not lobby_id:
        return _response(400, {"message": "Missing lobbyId in path"})

    body = json.loads(event.get("body") or "{}")
    player_id = body["playerId"]

    resp = lobbies_table.get_item(Key={"lobbyId": lobby_id})
    lobby = resp.get("Item")

    if not lobby:
        return _response(404, {"message": "Lobby not found"})

    players = lobby.get("players", [])
    max_players = int(lobby.get("maxPlayers", 4))

    if player_id in players:
        return _response(200, {"message": "Already in lobby", "lobby": lobby})

    if len(players) >= max_players:
        return _response(400, {"message": "Lobby is full"})

    players.append(player_id)
    new_status = "FULL" if len(players) >= max_players else "OPEN"

    lobbies_table.update_item(
        Key={"lobbyId": lobby_id},
        UpdateExpression="SET players = :p, #s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":p": players,
            ":s": new_status,
        },
    )

    lobby["players"] = players
    lobby["status"] = new_status

    return _response(200, {"message": "Joined lobby", "lobby": lobby})


# --- Matchmaking endpoints (hooked to MatchQueue + Matches tables) ---

def join_matchmaking(event):
    body = json.loads(event.get("body") or "{}")

    player_id = body["playerId"]
    game_mode = body.get("gameMode", "casual")
    region = body.get("region", "NA")
    skill_rating = body.get("skillRating", 1000)

    queue_name = f"{game_mode}-{region}"
    enqueue_time = datetime.utcnow().isoformat() + "Z"

    item = {
        "queueName": queue_name,
        "enqueueTime": enqueue_time,
        "playerId": player_id,
        "skillRating": Decimal(str(skill_rating)),
        "region": region,
        "status": "QUEUED",
    }

    match_queue_table.put_item(Item=item)

    return _response(
        202,
        {
            "message": "Joined matchmaking queue",
            "queueName": queue_name,
            "enqueueTime": enqueue_time,
        },
    )


def get_match_status(event):
    path = event.get("path", "")
    # /matchmaking/status/{playerId}
    parts = path.split("/")
    player_id = parts[-1]

    # MVP: scan Matches table for any match containing this player
    resp = matches_table.scan()
    matches = resp.get("Items", [])

    for match in matches:
        players = match.get("players", [])
        if player_id in players:
            return _response(
                200,
                {
                    "status": "MATCH_FOUND",
                    "match": match,
                },
            )

    return _response(200, {"status": "SEARCHING"})
