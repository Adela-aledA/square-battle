
from flask import Flask, render_template, request
from flask_socketio import SocketIO, emit, join_room
import random
import string
import time
import threading

app = Flask(__name__)
app.config["SECRET_KEY"] = "square-battle-secret"

socketio = SocketIO(app, cors_allowed_origins="*")

rooms = {}

GRID_SIZE = 5
ROUNDS = 10
ROUND_TIME = 20
NEXT_ROUND_DELAY = 3

lock = threading.RLock()


def generate_code():
    return ''.join(
        random.choices(string.ascii_uppercase + string.digits, k=5)
    )


def generate_pattern():
    return random.sample(
        range(GRID_SIZE * GRID_SIZE),
        random.randint(5, 10)
    )


def get_players(code):
    room = rooms.get(code)

    if not room:
        return []

    return [
        {
            "name": p["name"],
            "score": p["score"],
            "finished": p["finished"]
        }
        for p in room["players"].values()
    ]


def broadcast_players(code):
    socketio.emit(
        "players_update",
        get_players(code),
        to=code
    )


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/health")
def health():
    return {"status": "ok", "rooms": len(rooms)}


@socketio.on("create_room")
def create_room(data):
    name = data.get("name", "").strip()

    if not name:
        emit("error_message", "Zadej své jméno!")
        return

    code = generate_code()

    with lock:
        rooms[code] = {
            "players": {},
            "round": 0,
            "pattern": [],
            "started": False,
            "transitioning": False,
            "started_at": 0,
            "deadline": 0
        }

        rooms[code]["players"][request.sid] = {
            "name": name,
            "score": 0,
            "finished": False
        }

    join_room(code)

    emit("room_created", {
        "code": code,
        "players": get_players(code)
    })


@socketio.on("join_room")
def handle_join(data):
    code = data.get("code", "").strip().upper()
    name = data.get("name", "").strip()

    if not name:
        emit("error_message", "Zadej své jméno!")
        return

    with lock:
        if code not in rooms:
            emit("error_message", "Místnost neexistuje!")
            return

        room = rooms[code]

        if room["started"]:
            emit("error_message", "Hra už začala!")
            return

        if len(room["players"]) >= 4:
            emit("error_message", "Místnost je plná!")
            return

        room["players"][request.sid] = {
            "name": name,
            "score": 0,
            "finished": False
        }

    join_room(code)

    emit("room_joined", {
        "code": code,
        "players": get_players(code)
    })

    broadcast_players(code)


@socketio.on("start_game")
def start_game(data):
    code = data.get("code", "")

    with lock:
        room = rooms.get(code)

        if not room:
            emit("error_message", "Místnost neexistuje!")
            return

        if room["started"]:
            return

        if len(room["players"]) < 2:
            emit("error_message", "Potřebujete alespoň 2 hráče!")
            return

        room["started"] = True
        room["round"] = 0

        for player in room["players"].values():
            player["score"] = 0
            player["finished"] = False

    start_round(code)


def start_round(code):
    with lock:
        room = rooms.get(code)

        if not room or not room["started"]:
            return

        room["round"] += 1
        room["pattern"] = generate_pattern()
        room["started_at"] = time.time()
        room["deadline"] = time.time() + ROUND_TIME
        room["transitioning"] = False

        for player in room["players"].values():
            player["finished"] = False

        round_data = {
            "round": room["round"],
            "total_rounds": ROUNDS,
            "pattern": room["pattern"],
            "grid_size": GRID_SIZE,
            "time_limit": ROUND_TIME
        }

    socketio.emit("new_round", round_data, to=code)

    socketio.start_background_task(
        round_timeout, code, room["round"]
    )


def round_timeout(code, round_number):
    socketio.sleep(ROUND_TIME)

    with lock:
        room = rooms.get(code)

        if not room:
            return

        if not room["started"]:
            return

        if room["round"] != round_number:
            return

        if room["transitioning"]:
            return

        # Hráči, kteří nestihli odpovědět, nedostanou body.
        for player in room["players"].values():
            if not player["finished"]:
                player["finished"] = True

        finish_round_if_ready(code)


@socketio.on("submit_pattern")
def submit_pattern(data):
    code = data.get("code", "")
    selected = data.get("selected", [])

    if not isinstance(selected, list):
        emit("error_message", "Neplatná odpověď!")
        return

    try:
        selected = set(selected)

        if any(
            type(value) is not int
            or value < 0
            or value >= GRID_SIZE * GRID_SIZE
            for value in selected
        ):
            emit("error_message", "Neplatná odpověď!")
            return

    except (TypeError, ValueError):
        emit("error_message", "Neplatná odpověď!")
        return

    with lock:
        room = rooms.get(code)

        if not room or not room["started"]:
            return

        if room["transitioning"]:
            return

        sid = request.sid

        if sid not in room["players"]:
            return

        player = room["players"][sid]

        if player["finished"]:
            return

        if time.time() > room["deadline"]:
            return

        correct = set(room["pattern"])

        if selected != correct:
            emit("wrong_answer")
            return

        elapsed = time.time() - room["started_at"]

        # Rychlejší správná odpověď = více bodů.
        points = max(10, int(100 - elapsed * 4))

        player["score"] += points
        player["finished"] = True

        result = {
            "name": player["name"],
            "points": points,
            "players": get_players(code)
        }

        socketio.emit(
            "player_finished",
            result,
            to=code
        )

        finish_round_if_ready(code)


def finish_round_if_ready(code):
    room = rooms.get(code)

    if not room or room["transitioning"]:
        return

    if not all(
        player["finished"]
        for player in room["players"].values()
    ):
        return

    room["transitioning"] = True

    if room["round"] >= ROUNDS:
        room["started"] = False

        results = sorted(
            [
                {
                    "name": p["name"],
                    "score": p["score"]
                }
                for p in room["players"].values()
            ],
            key=lambda p: p["score"],
            reverse=True
        )

        socketio.emit(
            "game_finished",
            {"players": results},
            to=code
        )

        return

    socketio.emit(
        "round_finished",
        {"next_round_in": NEXT_ROUND_DELAY},
        to=code
    )

    socketio.start_background_task(
        next_round, code, room["round"]
    )


def next_round(code, previous_round):
    socketio.sleep(NEXT_ROUND_DELAY)

    with lock:
        room = rooms.get(code)

        if not room:
            return

        if not room["started"]:
            return

        if room["round"] != previous_round:
            return

    start_round(code)


@socketio.on("disconnect")
def disconnect():
    sid = request.sid

    with lock:
        for code, room in list(rooms.items()):
            if sid not in room["players"]:
                continue

            del room["players"][sid]

            if not room["players"]:
                del rooms[code]
                return

            if room["started"]:
                finish_round_if_ready(code)

            broadcast_players(code)
            return


if __name__ == "__main__":
    socketio.run(
        app,
        host="0.0.0.0",
        port=5001,
        debug=False,
        # Bez tohoto příznaku Flask-SocketIO od verze 5.7 odmítne startovat
        # a container by spadl do CrashLoopBackOff. Werkzeug navíc se
        # simple-websocket umí WebSocket, což waitress nebo gunicorn neumí.
        allow_unsafe_werkzeug=True
    )

