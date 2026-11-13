def handle_server_message(data: dict, client):
    """Interprets messages coming from the relay server"""
    code = data.get("code")

    if code == "ROOM_CREATED":
        client.room_code = data.get("room_code")
        print(f"Room created! Room code: {client.room_code}")
    elif code == "SYNC_POMODORO":
        focus_minutes = data.get("focus_minutes")
        penalty_seconds = data.get("penalty_seconds")
        client.sync_settings(focus_minutes, penalty_seconds)
        print(f"Pomodoro timer updated! Focus minutes = {focus_minutes} | Penalty seconds = {penalty_seconds}")
    elif code == "ROOM_UPDATE":
        members = data.get("members")
        client.sync_members(members)
        print(f"Room members synced | {client.members}")
    elif code == "SHAME_DETECTED":
        responsible = data.get("responsible")
        print(f"ALERT: {responsible} got caught using their phone!!!")
        client.timer.pause_for_distraction()
