import json
import socket
import threading


HOST = "127.0.0.1"
PORT = 5555


def send_json(conn_file, data: dict) -> None:
    conn_file.write(json.dumps(data) + "\n")
    conn_file.flush()


def recv_json(conn_file):
    line = conn_file.readline()
    if not line:
        return None
    return json.loads(line)


class TicTacToeClient:
    def __init__(self, host: str = HOST, port: int = PORT):
        self.host = host
        self.port = port
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.conn_file = None
        self.running = True
        self.my_turn = False
        self.waiting_for_rematch = False

    def connect(self) -> None:
        self.socket.connect((self.host, self.port))
        self.conn_file = self.socket.makefile("rw", encoding="utf-8", newline="\n")
        listener = threading.Thread(target=self.listen_to_server, daemon=True)
        listener.start()

        while self.running:
            if self.my_turn:
                move = input("Enter your move (1-9): ").strip()
                send_json(self.conn_file, {"type": "move", "position": move})
                self.my_turn = False
            elif self.waiting_for_rematch:
                answer = input("Rematch? (yes/no): ").strip().lower()
                send_json(self.conn_file, {"type": "rematch_response", "answer": answer})
                self.waiting_for_rematch = False

    def listen_to_server(self) -> None:
        try:
            while self.running:
                message = recv_json(self.conn_file)
                if message is None:
                    print("\nDisconnected from server.")
                    self.running = False
                    break

                self.handle_message(message)
        except (ConnectionError, OSError, json.JSONDecodeError):
            print("\nConnection lost.")
            self.running = False
        finally:
            self.close()

    def handle_message(self, message: dict) -> None:
        msg_type = message.get("type")

        if msg_type == "system":
            print(f"\n[System] {message.get('message', '')}")
            if "Welcome!" in message.get("message", ""):
                username = input("Username: ").strip()
                send_json(self.conn_file, {"type": "join", "username": username})
        elif msg_type == "match_found":
            print(f"\n[Match] {message.get('message', '')}")
            print(f"You are {message.get('your_symbol')}.")
            score = message.get("score", {})
            print(f"Score -> Wins: {score.get('wins', 0)}, Losses: {score.get('losses', 0)}, Draws: {score.get('draws', 0)}")
        elif msg_type == "board":
            board = message.get("board", {})
            print(f"\n{message.get('message', '')}")
            print(board.get("display", ""))
            print(f"Current turn: {board.get('current_turn')}")
        elif msg_type == "your_turn":
            print(f"\n{message.get('message', '')}")
            self.my_turn = True
        elif msg_type == "wait":
            print(f"\n{message.get('message', '')}")
        elif msg_type == "error":
            print(f"\n[Error] {message.get('message', '')}")
            self.my_turn = True
        elif msg_type == "game_over":
            print(f"\n[Game Over] {message.get('message', '')}")
            print(message.get("board", {}).get("display", ""))
            score = message.get("score", {})
            print(f"Score -> Wins: {score.get('wins', 0)}, Losses: {score.get('losses', 0)}, Draws: {score.get('draws', 0)}")
        elif msg_type == "rematch_prompt":
            self.waiting_for_rematch = True
        else:
            print(f"\n[Info] {message}")

    def close(self) -> None:
        self.running = False
        try:
            if self.conn_file:
                self.conn_file.close()
        except Exception:
            pass
        try:
            self.socket.close()
        except Exception:
            pass


if __name__ == "__main__":
    client = TicTacToeClient()
    try:
        client.connect()
    except ConnectionRefusedError:
        print("Could not connect to the server. Start server.py first.")
    except KeyboardInterrupt:
        print("\nClient closed.")
    finally:
        client.close()
