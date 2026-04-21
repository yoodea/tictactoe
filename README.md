# Real-Time Multiplayer Tic-Tac-Toe over TCP

This project is a TCP-based multiplayer Tic-Tac-Toe game built in Python 3.  
Two players connect to a server, get matched automatically, and play in real time using the terminal.

## Features

- TCP server using Python sockets
- Multi-client support with threads
- Lobby queue for automatic player matching
- Game logic handled on the server
- Move validation
- Win and draw detection
- Board updates sent to both players
- Disconnect handling
- Session scoreboard
- Rematch option

## Project Structure

```text
tictactoe_tcp_project/
├── client.py
├── server.py
├── README.md
├── requirements.txt
└── report.docx
```

## Requirements

- Python 3.10+ recommended
- No external libraries required

## How to Run

Open 3 terminal windows.

### 1. Start the server

```bash
python server.py
```

### 2. Start player 1

```bash
python client.py
```

### 3. Start player 2

```bash
python client.py
```

## How to Play

- Enter a username when prompted
- Wait until the server matches you with another player
- Enter a move from `1` to `9`
- The board positions are:

```text
 1 | 2 | 3
---+---+---
 4 | 5 | 6
---+---+---
 7 | 8 | 9
```

- After a game ends, both players can choose whether to play a rematch