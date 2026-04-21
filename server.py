import json
import socket
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


HOST = "127.0.0.1"
PORT = 5555


def send_json(conn_file, data: dict) -> None:
    conn_file.write(json.dumps(data) + "\n")
    conn_file.flush()


def recv_json(conn_file) -> Optional[dict]:
    line = conn_file.readline()
    if not line:
        return None
    return json.loads(line)


class ClientConnection:
    def __init__(self, conn: socket.socket, address: Tuple[str, int]):
        self.conn = conn
        self.address = address
        self.file = conn.makefile("rw", encoding="utf-8", newline="\n")
        self.username = ""
        self.symbol = ""
        self.score = {"wins": 0, "losses": 0, "draws": 0}
        self.lock = threading.Lock()
        self.active = True

    def send(self, data: dict) -> None:
        with self.lock:
            send_json(self.file, data)

    def receive(self) -> Optional[dict]:
        return recv_json(self.file)

    def close(self) -> None:
        self.active = False
        try:
            self.file.close()
        except Exception:
            pass
        try:
            self.conn.close()
        except Exception:
            pass


@dataclass
class TicTacToeGame:
    player_x: ClientConnection
    player_o: ClientConnection
    board: List[str] = field(default_factory=lambda: [" "] * 9)
    current_turn: str = "X"
    rematch_votes: Dict[str, bool] = field(default_factory=dict)

    WIN_LINES = (
        (0, 1, 2),
        (3, 4, 5),
        (6, 7, 8),
        (0, 3, 6),
        (1, 4, 7),
        (2, 5, 8),
        (0, 4, 8),
        (2, 4, 6),
    )

    def reset(self) -> None:
        self.board = [" "] * 9
        self.current_turn = "X"
        self.rematch_votes = {}

    def get_player_by_symbol(self, symbol: str) -> ClientConnection:
        return self.player_x if symbol == "X" else self.player_o

    def get_opponent(self, player: ClientConnection) -> ClientConnection:
        return self.player_o if player is self.player_x else self.player_x

    def board_payload(self) -> dict:
        return {
            "cells": self.board,
            "display": self.render_board(),
            "current_turn": self.current_turn,
        }

    def render_board(self) -> str:
        cells = [self.board[i] if self.board[i] != " " else str(i + 1) for i in range(9)]
        return (
            f" {cells[0]} | {cells[1]} | {cells[2]} \n"
            "---+---+---\n"
            f" {cells[3]} | {cells[4]} | {cells[5]} \n"
            "---+---+---\n"
            f" {cells[6]} | {cells[7]} | {cells[8]} "
        )

    def validate_move(self, player: ClientConnection, position: int) -> Tuple[bool, str]:
        if player.symbol != self.current_turn:
            return False, "It is not your turn."
        if position < 1 or position > 9:
            return False, "Move must be between 1 and 9."
        index = position - 1
        if self.board[index] != " ":
            return False, "That position is already taken."
        return True, ""

    def apply_move(self, player: ClientConnection, position: int) -> None:
        self.board[position - 1] = player.symbol
        self.current_turn = "O" if self.current_turn == "X" else "X"

    def find_winner(self) -> Optional[str]:
        for a, b, c in self.WIN_LINES:
            if self.board[a] != " " and self.board[a] == self.board[b] == self.board[c]:
                return self.board[a]
        return None

    def is_draw(self) -> bool:
        return all(cell != " " for cell in self.board) and self.find_winner() is None


class TicTacToeServer:
    def __init__(self, host: str = HOST, port: int = PORT):
        self.host = host
        self.port = port
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.waiting_players: List[ClientConnection] = []
        self.waiting_lock = threading.Lock()
        self.games: List[TicTacToeGame] = []
        self.games_lock = threading.Lock()

    def start(self) -> None:
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen()
        print(f"Server listening on {self.host}:{self.port}")

        try:
            while True:
                conn, addr = self.server_socket.accept()
                client = ClientConnection(conn, addr)
                threading.Thread(target=self.handle_new_client, args=(client,), daemon=True).start()
        except KeyboardInterrupt:
            print("\nShutting down server.")
        finally:
            self.server_socket.close()

    def handle_new_client(self, client: ClientConnection) -> None:
        try:
            client.send({"type": "system", "message": "Welcome! Enter your username."})
            hello = client.receive()
            if not hello or hello.get("type") != "join":
                client.close()
                return

            username = str(hello.get("username", "")).strip()
            if not username:
                client.send({"type": "error", "message": "Invalid username."})
                client.close()
                return

            client.username = username
            client.send({"type": "system", "message": f"Hello, {client.username}. Waiting for an opponent..."})
            self.enqueue_player(client)
        except (ConnectionError, OSError, json.JSONDecodeError):
            client.close()

    def enqueue_player(self, client: ClientConnection) -> None:
        with self.waiting_lock:
            self.waiting_players.append(client)
            if len(self.waiting_players) >= 2:
                p1 = self.waiting_players.pop(0)
                p2 = self.waiting_players.pop(0)
                self.start_game(p1, p2)

    def remove_waiting_player(self, client: ClientConnection) -> None:
        with self.waiting_lock:
            if client in self.waiting_players:
                self.waiting_players.remove(client)

    def start_game(self, p1: ClientConnection, p2: ClientConnection) -> None:
        p1.symbol = "X"
        p2.symbol = "O"
        game = TicTacToeGame(player_x=p1, player_o=p2)

        with self.games_lock:
            self.games.append(game)

        threading.Thread(target=self.run_game, args=(game,), daemon=True).start()

    def run_game(self, game: TicTacToeGame) -> None:
        players = [game.player_x, game.player_o]
        try:
            for player in players:
                opponent = game.get_opponent(player)
                player.send(
                    {
                        "type": "match_found",
                        "message": f"You are matched with {opponent.username}.",
                        "your_symbol": player.symbol,
                        "opponent": opponent.username,
                        "score": player.score,
                    }
                )
            self.broadcast_board(game, "Game started.")

            while True:
                current_player = game.get_player_by_symbol(game.current_turn)
                other_player = game.get_opponent(current_player)

                current_player.send({"type": "your_turn", "message": "Your turn. Enter a position (1-9)."})
                other_player.send({"type": "wait", "message": f"Waiting for {current_player.username} to move..."})

                move_message = current_player.receive()
                if move_message is None:
                    self.handle_disconnect(game, current_player)
                    return

                if move_message.get("type") != "move":
                    current_player.send({"type": "error", "message": "Expected a move."})
                    continue

                try:
                    position = int(move_message.get("position"))
                except (TypeError, ValueError):
                    current_player.send({"type": "error", "message": "Position must be a number from 1 to 9."})
                    continue

                valid, error_message = game.validate_move(current_player, position)
                if not valid:
                    current_player.send({"type": "error", "message": error_message})
                    continue

                game.apply_move(current_player, position)
                self.broadcast_board(game, f"{current_player.username} placed {current_player.symbol} on {position}.")

                winner_symbol = game.find_winner()
                if winner_symbol:
                    winner = game.get_player_by_symbol(winner_symbol)
                    loser = game.get_opponent(winner)
                    winner.score["wins"] += 1
                    loser.score["losses"] += 1
                    self.finish_game_round(
                        game,
                        status="win",
                        message=f"{winner.username} wins!",
                        winner=winner,
                    )
                    if not self.handle_rematch(game):
                        return
                    continue

                if game.is_draw():
                    game.player_x.score["draws"] += 1
                    game.player_o.score["draws"] += 1
                    self.finish_game_round(game, status="draw", message="The game is a draw.")
                    if not self.handle_rematch(game):
                        return
                    continue
        except (ConnectionError, OSError, json.JSONDecodeError):
            disconnected = None
            for player in players:
                if not player.active:
                    disconnected = player
            if disconnected:
                self.handle_disconnect(game, disconnected)
        finally:
            with self.games_lock:
                if game in self.games:
                    self.games.remove(game)

    def broadcast_board(self, game: TicTacToeGame, message: str) -> None:
        payload = {
            "type": "board",
            "message": message,
            "board": game.board_payload(),
            "players": {
                "X": game.player_x.username,
                "O": game.player_o.username,
            },
        }
        game.player_x.send(payload)
        game.player_o.send(payload)

    def finish_game_round(self, game: TicTacToeGame, status: str, message: str, winner: Optional[ClientConnection] = None) -> None:
        for player in [game.player_x, game.player_o]:
            result = "draw"
            if status == "win":
                result = "win" if player is winner else "loss"
            player.send(
                {
                    "type": "game_over",
                    "status": status,
                    "result": result,
                    "message": message,
                    "board": game.board_payload(),
                    "score": player.score,
                }
            )

    def handle_rematch(self, game: TicTacToeGame) -> bool:
        for player in [game.player_x, game.player_o]:
            player.send({"type": "rematch_prompt", "message": "Do you want a rematch? (yes/no)"})

        decisions = {}
        for player in [game.player_x, game.player_o]:
            response = player.receive()
            if response is None:
                self.handle_disconnect(game, player)
                return False
            answer = str(response.get("answer", "")).strip().lower()
            decisions[player.username] = answer in {"y", "yes"}

        if all(decisions.values()):
            game.reset()
            game.player_x.send({"type": "system", "message": "Rematch accepted. New game starting..."})
            game.player_o.send({"type": "system", "message": "Rematch accepted. New game starting..."})
            self.broadcast_board(game, "Rematch started.")
            return True

        for player in [game.player_x, game.player_o]:
            player.send(
                {
                    "type": "system",
                    "message": "Rematch declined. Returning you to the lobby queue.",
                    "score": player.score,
                }
            )
        self.enqueue_player(game.player_x)
        self.enqueue_player(game.player_o)
        return False

    def handle_disconnect(self, game: TicTacToeGame, disconnected: ClientConnection) -> None:
        disconnected.active = False
        try:
            opponent = game.get_opponent(disconnected)
            opponent.score["wins"] += 1
            opponent.send(
                {
                    "type": "system",
                    "message": f"{disconnected.username or 'Opponent'} disconnected. You win by default.",
                    "score": opponent.score,
                }
            )
            self.enqueue_player(opponent)
        except Exception:
            pass
        finally:
            try:
                disconnected.close()
            except Exception:
                pass

    def shutdown_waiting_players(self) -> None:
        with self.waiting_lock:
            for player in self.waiting_players:
                try:
                    player.send({"type": "system", "message": "Server shutting down."})
                    player.close()
                except Exception:
                    pass
            self.waiting_players.clear()


if __name__ == "__main__":
    server = TicTacToeServer()
    try:
        server.start()
    finally:
        server.shutdown_waiting_players()
