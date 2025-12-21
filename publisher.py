# Made by João Luís Palma Esteves, 202230550 - 11/2025

'''
The collected data will be:
- Quality of RSSI over time
- Devices per Wi-Fi channel
- Ping latency (to dns.google, IP=8.8.8.8);
- SSIDs in use
'''

import paho.mqtt.publish as mqtt_publish
import json
import re, uuid
import requests
import time
from datetime import datetime

'''
# MQTT broker details
MQTT_BROKER_IP = "10.6.1.9"
MQTT_BROKER_PORT = 1883
MQTT_TOPIC = "joaoesteves/data"
'''

# MQTT broker details - Web
MQTT_BROKER_IP = "broker.emqx.io"
MQTT_BROKER_PORT = 1883
MQTT_TOPIC = "rmic_project_2/data"

import platform
import subprocess
import json
import socket
import random
from datetime import datetime

import subprocess
import re
import random
from datetime import datetime
import platform
import time

def network_data():
    """
    Collects 4 key network metrics from the local device:
      - RSSI quality (signal strength)
      - Wi-Fi channel
      - Ping latency to dns.google (8.8.8.8)
      - SSID in use
    """

    system = platform.system().lower()
    data = {
        "ssid": None,
        "rssi_quality": None,   # in %
        "channel": None,
        "ping_latency_ms": None,
        "timestamp": datetime.now().isoformat()
    }

    # -------- 1. Wi-Fi info --------
    try:
        if "windows" in system:
            cmd = ["netsh", "wlan", "show", "interfaces"]
            output = subprocess.check_output(cmd, text=True, errors="ignore")

            for line in output.splitlines():
                line = line.strip()
                if line.lower().startswith("ssid"):
                    data["ssid"] = line.split(":", 1)[1].strip()
                elif "signal" in line.lower():
                    m = re.search(r"(\d+)%", line)
                    if m:
                        data["rssi_quality"] = int(m.group(1))
                elif "channel" in line.lower():
                    m = re.search(r"(\d+)", line)
                    if m:
                        data["channel"] = int(m.group(1))

        elif "linux" in system:
            # Use iwconfig or iw
            try:
                output = subprocess.check_output(["iwconfig"], text=True, errors="ignore")
            except FileNotFoundError:
                output = subprocess.check_output(["iw", "dev"], text=True, errors="ignore")

            # SSID
            m_ssid = re.search(r'ESSID:"([^"]+)"', output)
            if m_ssid:
                data["ssid"] = m_ssid.group(1)

            # Signal (RSSI)
            m_signal = re.search(r"Signal level=(-?\d+)\s*dBm", output)
            if m_signal:
                rssi_dbm = int(m_signal.group(1))
                # Convert dBm to a rough quality percentage
                data["rssi_quality"] = max(0, min(100, 2 * (rssi_dbm + 100)))

            # Channel
            m_chan = re.search(r"Channel\s+(\d+)", output)
            if m_chan:
                data["channel"] = int(m_chan.group(1))
            if not m_chan:
                m_freq = re.search(r"Frequency[:=]([\d\.]+)\s*GHz", output)
                if m_freq:
                    freq = float(m_freq.group(1))
                    data["channel"] = int(round((freq - 2.412) / 0.005 + 1))

        else:
            print("[!] Unsupported OS for Wi-Fi info")

    except Exception as e:
        print(f"[!] Wi-Fi info failed: {e}")

    # -------- 2. Ping latency --------
    try:
        target = "10.16.0.254"
        count_flag = "-n" if "windows" in system else "-c"
        cmd = ["ping", count_flag, "3", target]
        proc = subprocess.run(cmd, capture_output=True, text=True)

        if proc.returncode == 0:
            output = proc.stdout
            # Match both Linux/Unix and translated outputs
            m = re.search(r"= [\d\.\/]+\/([\d\.]+)\/", output) or \
                re.search(r"avg[= ]([\d\.]+)", output) or \
                re.search(r"Average\s*=\s*(\d+)\s*ms", output, re.IGNORECASE) or \
                re.search(r"M[eé]dia.*?=\s*([\d\.]+)", output, re.IGNORECASE)
            if m:
                data["ping_latency_ms"] = float(m.group(1))
            else:
                # fallback: compute time manually if parsing fails
                data["ping_latency_ms"] = None
                print("[!] Could not parse ping output for latency")
        else:
            try:
                start = time.time()
                r = requests.get("https://dns.google/", timeout=5)
                end = time.time()
                data["ping_latency_ms"] = round((end - start) * 1000, 2)
                print(f"[+] HTTP latency fallback: {data['ping_latency_ms']} ms")
            except Exception as e:
                print(f"[!] HTTP latency failed: {e}")
                data["ping_latency_ms"] = None
            
            #data["ping_latency_ms"] = None
            #print(f"[!] Ping command failed with return code {proc.returncode}")
    except Exception as e:
        print(f"[!] Ping failed: {e}")
        data["ping_latency_ms"] = None

    return data

# improve to  avoid errors on input
id_input = input("Enter device ID: ")

try: 
    while True:

        device_id = {"device_ID": id_input}

        data = network_data()
        data.update(device_id)
        message = json.dumps(data, indent=2)

        # Publish the message to the specified MQTT topic, broker, and port
        mqtt_publish.single(
            MQTT_TOPIC,
            payload=message,
            hostname=MQTT_BROKER_IP,
            port=MQTT_BROKER_PORT,
            retain=True
            )
        print(f"Published:\n{message}\n")
        time.sleep(3)

except KeyboardInterrupt:
    print("MQTT publishing stopped by user.")
