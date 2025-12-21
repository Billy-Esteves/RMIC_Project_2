# Made by João Luís Palma Esteves, 202230550 - 11/2025

import datetime
import json
import paho.mqtt.publish as mqtt_publish
import paho.mqtt.client as mqtt_subscribe
from influxdb_client_3 import InfluxDBClient3, Point, flight_client_options
import certifi

'''
# MQTT broker details - DEI
MQTT_BROKER_IP = "10.6.1.9"
MQTT_BROKER_PORT = 1883
MQTT_TOPIC = "joaoesteves/data"
'''

# MQTT broker details - Web
MQTT_BROKER_IP = "broker.emqx.io"
MQTT_BROKER_PORT = 1883
MQTT_TOPIC = "rmic_project_2/data"

# Reading the CA certificate
fh = open(certifi.where(), "r")
cert = fh.read()    
fh.close()

# Defining the InfluxDB host
DB_TOKEN = "VoA7N4WYvG6koNRVrji9-CEkFd9717qABAuLMFo7dk61U_RdR35QVC7EFMXawf5uPbMiaQhB8VFfFw3lsmafkA=="   # the INFLUXDB CLOUD TOKEN
DB_ORG = "PL"		                                                                                    # the InfluxDB cloud organization
DB_HOST = "https://us-east-1-1.aws.cloud2.influxdata.com"                                               # the InfluxDB cloud host url
DB_DATABASE = "RMIC_PROJECT3"                                                                                    # the InfluxDB cloud bucket

write_client = InfluxDBClient3(host = DB_HOST, token = DB_TOKEN, database = DB_DATABASE, org =  DB_ORG, flight_client_options=flight_client_options(tls_root_certs=cert))

'''
This is the callback function that the Paho MQTT client calls automatically
whenever a connection to the broker is established (or re-established).
'''
def on_connect(client, userdata, flags, reason_code, properties):
    # For paho-mqtt 2.0.0+, you need to have the properties parameter
    if reason_code == 0:
        print("Connected successfully to MQTT broker")
    else:
        print("Failed to connect, return code %d\n", reason_code)

    '''
    client.subscribe() is outside the 'if' block not because it helps
    reconnection, but because it's safe, simpler, and guarantees that
    every time the client connects, it re-subscribes — regardless of
    the connection result.
    '''
    # subscribe topic
    client.subscribe(MQTT_TOPIC)

# The callback for when a PUBLISH message is received from the server.
def on_message(client, userdata, msg):

    payload = msg.payload.decode("utf-8")

    data = json.loads(payload)

    p = (
        Point("My_Data")  # rename measurement to something descriptive
        .tag("device", data['device_ID'])
        .tag("ssid", data['ssid'].replace(" ", "_"))  # replace spaces to avoid Grafana issues
        .field("rssi_quality", data['rssi_quality'])  # remove spaces from field names
        .field("channel", data['channel'])
        .field("ping_latency_ms", float(data['ping_latency_ms']))  # make units explicit
        .time(data['timestamp'])
    )

    print(f"Data writen:" + 
          f"\n Device ID: {data['device_ID']}" + 
          f"\n SSID: {data['ssid']}" + 
          f"\n RSSI Quality: {data['rssi_quality']}" + 
          f"\n Channel: {data['channel']}" + 
          f"\n Ping Latency: {data['ping_latency_ms']}" + 
          f"\n Timestamp: {data['timestamp']}\n")   
    
    write_client.write(p)

# ----------------------------------------------------------------------

# Create an MQTT client instance
# For paho-mqtt 2.0.0+, you need to set callback_api_version.
client = mqtt_subscribe.Client(callback_api_version=mqtt_subscribe.CallbackAPIVersion.VERSION2)

# set callback function on connecting
client.on_connect = on_connect

# set callback function on new message received
client.on_message = on_message

# Connect to MQTT broker
client.connect(MQTT_BROKER_IP, MQTT_BROKER_PORT)

try:
    # Use client.loop_forever() if you don't want to write any further
    # code. It blocks the code forever to check for data.
    # Use client.loop_start() if you want to write any more code here
    client.loop_forever()
except KeyboardInterrupt:
    print("MQTT subscribing stopped by user.")
