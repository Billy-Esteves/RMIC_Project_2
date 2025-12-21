# Made by João Luís Palma Esteves, 202230550 - 11/2025

import json
import threading
import time
from collections import deque
from queue import Queue

import certifi
import paho.mqtt.client as mqtt
from influxdb_client_3 import InfluxDBClient3, Point, flight_client_options
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table
from rich.live import Live

# ---------------- MQTT CONFIG ----------------
BROKER = "broker.emqx.io"
PORT = 1883

DATA_TOPIC = "rmic_project_2/data"
COMMAND_TOPIC = "rmic_project_2/server_commands"
RESPONSE_TOPIC = "rmic_project_2/server_responses"

# ---------------- INFLUXDB CONFIG ----------------
DB_TOKEN = "VoA7N4WYvG6koNRVrji9-CEkFd9717qABAuLMFo7dk61U_RdR35QVC7EFMXawf5uPbMiaQhB8VFfFw3lsmafkA=="
DB_ORG = "PL"
DB_HOST = "https://us-east-1-1.aws.cloud2.influxdata.com"
DB_DATABASE = "RMIC_PROJECT3"

fh = open(certifi.where(), "r")
cert = fh.read()
fh.close()

write_client = InfluxDBClient3(
    host=DB_HOST,
    token=DB_TOKEN,
    database=DB_DATABASE,
    org=DB_ORG,
    flight_client_options=flight_client_options(tls_root_certs=cert)
)

# ---------------- STATE ----------------
console = Console()
known_devices = set()
logs = deque(maxlen=20)
selected_action = None
selected_device = None
input_queue = Queue()

# ---------------- MQTT CALLBACKS ----------------
def on_connect(client, userdata, flags, rc, properties):
    client.subscribe(DATA_TOPIC)
    client.subscribe(RESPONSE_TOPIC)
    logs.append("✓ Connected to MQTT broker")

def on_message(client, userdata, msg):
    try:
        payload = json.loads(msg.payload.decode())

        if msg.topic == DATA_TOPIC:
            device = payload.get("device_ID", "unknown")
            known_devices.add(device)
            logs.append(
                f"[DATA] {device}: RSSI={payload.get('rssi_quality')} "
                f"Ping={payload.get('ping_latency_ms')}"
            )

            # Write to InfluxDB
            p = (
                Point("My_Data")
                .tag("device", device)
                .tag("ssid", payload.get("ssid", "unknown").replace(" ", "_"))
                .field("rssi_quality", payload.get("rssi_quality"))
                .field("channel", payload.get("channel"))
                .field("ping_latency_ms", float(payload.get("ping_latency_ms", 0)))
                .time(payload.get("timestamp"))
            )
            write_client.write(p)

        elif msg.topic == RESPONSE_TOPIC:
            device = payload.get("device", "unknown")
            status = payload.get("status", "UNKNOWN")
            logs.append(f"[STATUS] {device}: {status}")


    except Exception as e:
        logs.append(f"[ERROR] Invalid payload: {e}")

# ---------------- MQTT CLIENT ----------------
mqtt_client = mqtt.Client(callback_api_version=mqtt.CallbackAPIVersion.VERSION2)
mqtt_client.on_connect = on_connect
mqtt_client.on_message = on_message
mqtt_client.connect(BROKER, PORT)
mqtt_client.loop_start()

# ---------------- UI HELPERS ----------------
def make_control_panel():
    table = Table.grid(padding=1)
    table.add_column(style="bold cyan")
    table.add_column()

    table.add_row("1️⃣ Action", selected_action or "[dim]Waiting…[/]")
    table.add_row("2️⃣ Device", selected_device or "[dim]Not selected[/]")
    table.add_row(
        "3️⃣ Status",
        "[green]Ready[/]" if selected_action and selected_device else "[yellow]Incomplete[/]"
    )
    table.add_row(
        "Devices",
        ", ".join(known_devices) if known_devices else "[dim]No devices discovered[/]"
    )

    return Panel(table, title="Control Panel", border_style="cyan")

def make_log_panel():
    return Panel(
        "\n".join(logs) or "[dim]Waiting for messages...[/]",
        title="MQTT Messages",
        border_style="green"
    )

# ---------------- INPUT THREAD ----------------
def input_loop():
    global selected_action, selected_device

    while True:
        if not selected_action:
            choice = Prompt.ask(
                "Choose action",
                choices=["status", "pause", "resume", "back"],
                default="status"
            )
            if choice != "back":
                selected_action = choice

        elif not selected_device:
            if not known_devices:
                logs.append("⚠ No devices discovered yet")
                time.sleep(1)
                selected_action = None
                continue

            choice = Prompt.ask(
                "Choose device",
                choices=list(known_devices) + ["back"]
            )

            if choice == "back":
                selected_action = None
            else:
                selected_device = choice

        else:
            command = {
                "device": selected_device,
                "command": selected_action
            }
            mqtt_client.publish(COMMAND_TOPIC, json.dumps(command))
            logs.append(f"[CMD] Sent '{selected_action}' to {selected_device}")

            selected_action = None
            selected_device = None

# ---------------- UI LOOP ----------------
def tui_loop():
    layout = Layout()
    layout.split(
        Layout(name="upper", size=8),
        Layout(name="lower")
    )

    with Live(layout, refresh_per_second=10, screen=False):
        while True:
            layout["upper"].update(make_control_panel())
            layout["lower"].update(make_log_panel())
            time.sleep(0.1)

# ---------------- RUN ----------------
try:
    threading.Thread(target=input_loop, daemon=True).start()
    tui_loop()
except KeyboardInterrupt:
    console.print("\nExiting...")
finally:
    mqtt_client.loop_stop()
    mqtt_client.disconnect()
