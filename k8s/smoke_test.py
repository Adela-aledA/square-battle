"""Projde hru dvemi websocket klienty: místnost, kolo, body, předkolu.

Použití:
    python3 smoke_test.py [url] [transport]      # transport: websocket|polling

Vytáhne vzor kola, pošle ho správně a čeká na body a na ukončení kola.
"""
import sys
import time

import socketio

BASE = sys.argv[1] if len(sys.argv) > 1 else "https://square-battle.kube.sspu-opava.cz"
TRANSPORT = [sys.argv[2]] if len(sys.argv) > 2 else ["websocket"]


def client(name):
    sio = socketio.Client()
    events = []

    @sio.on("*")
    def catch(event, data=None):
        events.append((event, data))

    sio.connect(BASE, transports=TRANSPORT, wait_timeout=15)
    return sio, events


def wait_for(events, name, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        for event, data in events:
            if event == name:
                return data
        time.sleep(0.2)
    raise AssertionError("neobjevil se event '%s', doposud přišlo: %s" % (name, [e for e, _ in events]))


host, host_events = client("Alice")
host.emit("create_room", {"name": "Alice"})
room = wait_for(host_events, "room_created")["code"]

guest, guest_events = client("Bob")
guest.emit("join_room", {"code": room, "name": "Bob"})
wait_for(guest_events, "room_joined")

host.emit("start_game", {"code": room})
round_data = wait_for(host_events, "new_round")

host.emit("submit_pattern", {"code": room, "selected": round_data["pattern"]})
points = wait_for(host_events, "player_finished")["points"]

guest.emit("submit_pattern", {"code": room, "selected": round_data["pattern"]})
wait_for(guest_events, "round_finished")

host.disconnect()
guest.disconnect()

print("OK %s / %s: místnost %s, kolo %d/%d, %d ctvercu vzoru, %d bodu" % (
    BASE, TRANSPORT[0], room, round_data["round"], round_data["total_rounds"],
    len(round_data["pattern"]), points))
