# Serverless Multiplayer Lobby & Matchmaking Backend (AWS)

This project is a **serverless backend** for a multiplayer game lobby and matchmaking system, built with AWS.

It exposes HTTP APIs for:
- Creating and listing lobbies
- Joining lobbies
- Joining a matchmaking queue
- Checking match status

Any game client (web, mobile, or engine like Unity/Unreal) could call these APIs.

---

## Architecture

**Services used:**

- **Amazon API Gateway** – HTTP entrypoint for all requests  
- **AWS Lambda (Python)** – handles lobby + matchmaking logic  
- **Amazon DynamoDB** – stores lobbies, queued players, and matches  
- **Amazon EventBridge** – runs a scheduled matchmaker job  
- **AWS SAM** – infrastructure as code and deployment

**DynamoDB tables:**

- `Lobbies`
  - `lobbyId` (PK), `hostPlayerId`, `players[]`, `gameMode`, `region`, `maxPlayers`, `status`, `createdAt`
- `MatchQueue`
  - `queueName` (PK), `enqueueTime` (SK), `playerId`, `skillRating`, `region`, `status`
- `Matches`
  - `matchId` (PK), `players[]`, `queueName`, `createdAt`, `status`

---

## API Endpoints

Base URL (example):

```text
https://aynm29tty7.execute-api.us-east-1.amazonaws.com/Stage
