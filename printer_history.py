# /// script
# requires-python = ">=3.12"
# dependencies = ["websockets==17.4", "paho-mqtt==2.2.0"]
# ///
"""Saves the print history the Elegoo printers keep themselves to a JSON file.

    uv run printer_history.py --cc1 <address> --cc2 <address>

Only reads. The Carbon 2 asks for the access code from its screen (Settings > Network).
"""

import argparse
import getpass
import json
import os
import queue
import secrets
import time
import uuid

import paho.mqtt.client as mqtt
from websockets.sync.client import connect

TIMEOUT = 20
FINISHED = 1  # the other states are stopped, failed, printing and paused


def read_cc1(host: str, port: int = 3030) -> list[dict]:
    """The Centauri Carbon's history, over its web page's own protocol (SDCP)."""
    with connect(f"ws://{host}:{port}/websocket", open_timeout=TIMEOUT, max_size=None) as ws:
        board = ""

        def ask(cmd: int, data: dict, key: str):
            request = uuid.uuid4().hex
            body = {"Cmd": cmd, "Data": data, "RequestID": request, "MainboardID": board}
            body |= {"TimeStamp": int(time.time()), "From": "Web"}
            ws.send(json.dumps({"Id": request, "Data": body, "Topic": f"sdcp/request/{board}"}))
            end = time.monotonic() + TIMEOUT
            while (left := end - time.monotonic()) > 0:
                try:
                    message = json.loads(ws.recv(timeout=left))
                except (TimeoutError, ValueError):
                    continue
                if key in message:
                    return message[key]
                answer = message.get("Data", {})
                if answer.get("Cmd") == cmd and key in (answer.get("Data") or {}):
                    return answer["Data"][key]
            raise TimeoutError(f"the printer didn't answer command {cmd}")

        board = ask(1, {}, "Attributes").get("MainboardID", "")
        ids = ask(320, {}, "HistoryData") or []
        tasks = []
        for i in range(0, len(ids), 10):
            tasks += ask(321, {"Id": ids[i : i + 10]}, "HistoryDetailList")
    return [
        entry(t.get("TaskId"), t.get("TaskName"), t.get("BeginTime"), t.get("EndTime"), t.get("TaskStatus"), t)
        for t in tasks
    ]


def read_cc2(host: str, code: str, port: int = 1883) -> list[dict]:
    """The Centauri Carbon 2's history, over its MQTT broker."""
    me = f"0cli{secrets.token_hex(3)}"
    inbox: queue.Queue = queue.Queue()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set("elegoo", code or "123456")  # the printer's default without an access code
    client.on_connect = lambda _c, _u, _f, reason, _p: inbox.put(("connected", reason))
    client.on_message = lambda _c, _u, m: inbox.put((m.topic, m.payload))

    def wait(what: str, accept):
        end = time.monotonic() + TIMEOUT
        while (left := end - time.monotonic()) > 0:
            try:
                topic, payload = inbox.get(timeout=left)
            except queue.Empty:
                break
            if (found := accept(topic, payload)) is not None:
                return found
        raise TimeoutError(f"no {what} from the printer")

    def body(payload) -> dict:
        try:
            data = json.loads(payload)
        except (TypeError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    client.connect(host, port)
    client.loop_start()
    try:
        reason = wait("connection", lambda topic, payload: payload if topic == "connected" else None)
        if reason.is_failure:
            raise ConnectionError(f"the printer refused the connection: {reason}")
        client.subscribe([("elegoo/+/api_status", 0), ("elegoo/+/+/register_response", 0)])
        serial = wait("status", lambda topic, _p: topic.split("/")[1] if topic.startswith("elegoo/") else None)
        client.subscribe(f"elegoo/{serial}/{me}/api_response")
        client.publish(f"elegoo/{serial}/api_register", json.dumps({"client_id": me, "request_id": uuid.uuid4().hex[:16]}))

        def registered(topic, payload):
            data = body(payload)
            mine = topic.endswith("/register_response") and data.get("client_id") in (None, me)
            return data.get("error") if mine else None

        if (answer := wait("registration", registered)) not in ("ok", "already registered"):
            raise ConnectionError(f"the printer refused the registration: {answer}")
        request = secrets.randbelow(60000) + 1
        client.publish(f"elegoo/{serial}/{me}/api_request", json.dumps({"id": request, "method": 1036, "params": {}}))

        def history(topic, payload):
            data = body(payload)
            return data.get("result") if topic.endswith("/api_response") and data.get("id") == request else None

        tasks = wait("history", history).get("history_task_list") or []
    finally:
        client.disconnect()
        client.loop_stop()
    return [
        entry(t.get("task_id"), t.get("task_name"), t.get("begin_time"), t.get("end_time"), t.get("task_status"), t)
        for t in tasks
    ]


def entry(task_id, file, started, ended, status, raw) -> dict:
    return {
        "id": task_id,
        "file": file,
        "started": started or 0,
        "ended": ended or 0,
        "complete": status == FINISHED,
        "raw": raw,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cc1", metavar="ADDRESS", help="Centauri Carbon")
    parser.add_argument("--cc2", metavar="ADDRESS", help="Centauri Carbon 2")
    parser.add_argument("--out", default=f"printer-history-{time.strftime('%Y-%m-%d')}.json")
    args = parser.parse_args()
    if not args.cc1 and not args.cc2:
        parser.error("give at least one printer's address")
    if os.path.exists(args.out):
        parser.error(f"{args.out} exists already, choose another name with --out")

    jobs = []
    if args.cc1:
        jobs.append(("Elegoo Centauri Carbon", "elegoo-centauricarbon", lambda: read_cc1(args.cc1)))
    if args.cc2:
        code = getpass.getpass("Access code of the Centauri Carbon 2 (empty if none): ")
        jobs.append(("Elegoo Centauri Carbon 2", "elegoo-centauricarbon2", lambda: read_cc2(args.cc2, code)))

    printers, failed = [], False
    for name, printer_id, read in jobs:
        try:
            prints = read()
        except Exception as error:  # one printer being off must not lose the other's history
            print(f"{name}: failed, {error or type(error).__name__}")
            failed = True
            continue
        print(f"{name}: {len(prints)} prints, {sum(p['complete'] for p in prints)} finished")
        printers.append({"name": name, "printer_id": printer_id, "prints": prints})
    if printers:
        with open(args.out, "x", encoding="utf-8") as file:
            json.dump({"format": "printer-history", "version": 1, "printers": printers}, file, ensure_ascii=False, indent=1)
        print(f"Saved to {args.out}")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
