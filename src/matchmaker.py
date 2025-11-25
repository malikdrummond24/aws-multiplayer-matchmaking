import os
import uuid
from datetime import datetime

import boto3

from decimal import Decimal

dynamodb = boto3.resource("dynamodb")

MATCH_QUEUE_TABLE_NAME = os.environ.get("MATCH_QUEUE_TABLE_NAME", "MatchQueue")
MATCHES_TABLE_NAME = os.environ.get("MATCHES_TABLE_NAME", "Matches")

match_queue_table = dynamodb.Table(MATCH_QUEUE_TABLE_NAME)
matches_table = dynamodb.Table(MATCHES_TABLE_NAME)


def run(event, context):
    """
    Background matchmaking job.
    - Reads all QUEUED players from MatchQueue
    - Groups by queueName (e.g. 'ranked-NA')
    - Matches players in pairs (2v2 matchmaking)
    - Writes Match records into Matches table
    - Marks queue entries as MATCHED
    """
    # Get all queue entries (MVP approach; fine for small demo data)
    resp = match_queue_table.scan()
    items = resp.get("Items", [])

    # Filter only players still queued
    queued = [item for item in items if item.get("status") == "QUEUED"]

    if not queued:
        print("No players in queue")
        return {"statusCode": 200, "body": "No players queued"}

    # Group by queueName (e.g. 'ranked-NA')
    queues = {}
    for item in queued:
        qname = item["queueName"]
        queues.setdefault(qname, []).append(item)

    for queue_name, players in queues.items():
        # Sort by enqueueTime so oldest players get matched first
        players.sort(key=lambda x: x["enqueueTime"])

        print(f"Processing queue {queue_name} with {len(players)} players")

        # Simple logic: match players in groups of 2
        while len(players) >= 2:
            group = players[:2]
            players = players[2:]

            player_ids = [p["playerId"] for p in group]
            now = datetime.utcnow().isoformat() + "Z"

            match_id = str(uuid.uuid4())
            match_item = {
                "matchId": match_id,
                "players": player_ids,
                "queueName": queue_name,
                "createdAt": now,
                "status": "PENDING",
            }

            # Save match
            matches_table.put_item(Item=match_item)

            # Mark each queue item as MATCHED
            for p in group:
                match_queue_table.update_item(
                    Key={
                        "queueName": p["queueName"],
                        "enqueueTime": p["enqueueTime"],
                    },
                    UpdateExpression="SET #s = :s",
                    ExpressionAttributeNames={"#s": "status"},
                    ExpressionAttributeValues={":s": "MATCHED"},
                )

            print(f"Created match {match_id} with players {player_ids}")

    return {"statusCode": 200, "body": "Matchmaking run complete"}
