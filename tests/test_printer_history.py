"""Reads both histories from stand-ins that speak the printers' protocols.

uv run --with websockets==17.4 --with paho-mqtt==2.2.0 python tests/test_printer_history.py Cc1
uv run --with websockets==15.0.1 --with paho-mqtt==2.2.0 --with amqtt==0.11.3 python tests/test_printer_history.py Cc2

(amqtt, the test broker, needs the older websockets.)
"""

import asyncio
import json
import sys
import threading
import unittest
from pathlib import Path

import paho.mqtt.client as mqtt
from websockets.sync.server import serve

sys.path.insert(0, str(Path(__file__).parent.parent))
import printer_history as ph

PORT = 18830


class Cc1(unittest.TestCase):
    def test_reads_all_tasks_between_status_pushes(self):
        ids = [f"t{i}" for i in range(23)]

        def printer(ws):
            for text in ws:
                data = json.loads(text)["Data"]
                ws.send(json.dumps({"Status": {"CurrentStatus": [0]}}))
                answer = {"Ack": 0}
                if data["Cmd"] == 1:
                    ws.send(json.dumps({"Attributes": {"MainboardID": "B1"}}))
                    continue
                assert data["MainboardID"] == "B1"
                if data["Cmd"] == 320:
                    answer["HistoryData"] = ids
                if data["Cmd"] == 321:
                    answer["HistoryDetailList"] = [
                        {"TaskId": i, "TaskName": f"{i}.gcode", "BeginTime": 1, "EndTime": 2, "TaskStatus": 1 + (i == "t3")}
                        for i in data["Data"]["Id"]
                    ]
                ws.send(json.dumps({"Data": {"Cmd": data["Cmd"], "Data": answer}}))

        with serve(printer, "127.0.0.1", 0) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            tasks = ph.read_cc1("127.0.0.1", server.socket.getsockname()[1])
            server.shutdown()
        self.assertEqual([t["id"] for t in tasks], ids)
        self.assertEqual([t["id"] for t in tasks if not t["complete"]], ["t3"])


class Cc2(unittest.TestCase):
    def test_registers_and_reads(self):
        from amqtt.broker import Broker

        ready = threading.Event()

        async def run_broker():
            broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{PORT}"}}})
            await broker.start()
            ready.set()
            await asyncio.Event().wait()

        threading.Thread(target=lambda: asyncio.run(run_broker()), daemon=True).start()
        self.assertTrue(ready.wait(10))

        printer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)

        def on_message(_c, _u, message):
            data = json.loads(message.payload)
            if message.topic.endswith("/api_register"):
                me = data["client_id"]
                printer.publish(f"elegoo/SN1/{me}/register_response", json.dumps({"client_id": me, "error": "ok"}))
            elif data.get("method") == 1036:
                me = message.topic.split("/")[2]
                tasks = [{"task_id": "a", "task_name": "foo.gcode", "begin_time": 5, "end_time": 9, "task_status": 1}]
                printer.publish(f"elegoo/SN1/{me}/api_response", json.dumps({"id": data["id"], "result": {"history_task_list": tasks}}))

        printer.on_message = on_message
        printer.connect("127.0.0.1", PORT)
        printer.subscribe([("elegoo/SN1/api_register", 0), ("elegoo/SN1/+/api_request", 0)])
        printer.loop_start()
        stop = threading.Event()

        def beat():
            while not stop.wait(0.2):
                printer.publish("elegoo/SN1/api_status", "{}")

        threading.Thread(target=beat, daemon=True).start()
        tasks = ph.read_cc2("127.0.0.1", "code", PORT)
        stop.set()
        self.assertEqual([(t["id"], t["file"], t["complete"]) for t in tasks], [("a", "foo.gcode", True)])


if __name__ == "__main__":
    unittest.main()
