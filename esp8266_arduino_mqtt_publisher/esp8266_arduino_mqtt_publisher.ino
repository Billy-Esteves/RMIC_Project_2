/*
 * ESP8266 Network Monitor - Memory Optimized Version
 * Made by João Luís Palma Esteves, 202230550 - 11/2025
 * 
 * Simplified version to avoid memory issues
 */

#include <ESP8266WiFi.h>
#include <PubSubClient.h>  // Simpler MQTT library
#include <ArduinoJson.h>
#include <time.h>

// Wi-Fi credentials
// Tarouca: MEO-7FC700
#define WIFI_SSID "MEO-7FC700"
#define WIFI_PASSWORD "29HOME2020"

// MQTT Broker - Web (broker.emqx.io)
// Web broker: broker.emqx.io
#define MQTT_BROKER "broker.emqx.io"
#define MQTT_PORT 1883

// MQTT Topics
#define MQTT_PUB_TOPIC "rmic_project_2/data"
#define MQTT_SUB_TOPIC "rmic_project_2/server_commands"
#define MQTT_STATUS_TOPIC "rmic_project_2/server_responses"


// Device configuration
#define DEVICE_ID "ESP8266_001"
#define LED_PIN LED_BUILTIN

// Timing
const unsigned long CYCLE_INTERVAL = 10000;  // 10 seconds
unsigned long previousMillis = 0;

// NTP Configuration
const char* NTP_SERVER = "pool.ntp.org";
const long GMT_OFFSET_SEC = 0;
const int DAYLIGHT_OFFSET_SEC = 0;

// State
bool isCollecting = true;
bool timeConfigured = false;

// MQTT Client
WiFiClient wifiClient;
PubSubClient mqttClient(wifiClient);

// Function prototypes
void setupWiFi();
void setupNTP();
void reconnectMQTT();
void mqttCallback(char* topic, byte* payload, unsigned int length);
void collectAndPublish();
String getTimestamp();
int pingGateway();
int cycle_time = 12;
int collecting_cycles = 4;

void setup() {
  Serial.begin(115200);
  delay(100);
  Serial.println("\n\n=== ESP8266 Network Monitor (Lite) ===");
  Serial.println("Device ID: " + String(DEVICE_ID));

  // Configure LED
  pinMode(LED_PIN, OUTPUT);
  digitalWrite(LED_PIN, HIGH);  // OFF (inverted logic)

  // Connect to Wi-Fi
  setupWiFi();

  // Setup NTP
  setupNTP();

  // Configure MQTT
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
  mqttClient.setCallback(mqttCallback);
  mqttClient.setBufferSize(512);  // Increase buffer for JSON
}

void loop() {
  // Maintain MQTT connection
  if (!mqttClient.connected()) reconnectMQTT();
  mqttClient.loop(); // Process incoming messages

  // Update LED based on collection state
  if (isCollecting) {
    digitalWrite(LED_PIN, HIGH);  // OFF (collecting)
  } else {
    digitalWrite(LED_PIN, LOW);   // ON (paused)
  }

  // Handle data collection cycle
  for(int i = 0; i < collecting_cycles; ++i){
    unsigned long currentMillis = millis();
    if (currentMillis - previousMillis >= CYCLE_INTERVAL) {
      previousMillis = currentMillis;

      if (isCollecting) {
        collectAndPublish();
      } else {
        Serial.println("Paused. Waiting for resume command...");
      }
    }

    delay(cycle_time / collecting_cycles);
  }

}


void setupWiFi() {
  Serial.print("Connecting to WiFi");
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 30) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\n✓ WiFi Connected!");
    Serial.print("IP: ");
    Serial.println(WiFi.localIP());
    Serial.print("Gateway: ");
    Serial.println(WiFi.gatewayIP());
    Serial.print("RSSI: ");
    Serial.print(WiFi.RSSI());
    Serial.println(" dBm");
  } else {
    Serial.println("\n✗ WiFi connection failed!");
  }
}

void setupNTP() {
  Serial.print("Syncing time with NTP");
  configTime(GMT_OFFSET_SEC, DAYLIGHT_OFFSET_SEC, NTP_SERVER);

  int retries = 0;
  while (time(nullptr) < 100000 && retries < 20) {
    delay(500);
    Serial.print(".");
    retries++;
  }

  if (time(nullptr) > 100000) {
    Serial.println("\n✓ NTP synchronized!");
    timeConfigured = true;
    time_t now = time(nullptr);
    Serial.print("Current time: ");
    Serial.println(ctime(&now));
  } else {
    Serial.println("\n⚠ NTP sync failed");
    timeConfigured = false;
  }
}

void reconnectMQTT() {
  static unsigned long lastAttempt = 0;

  // Avoid hammering the broker
  if (millis() - lastAttempt < 5000) {
    return;
  }
  lastAttempt = millis();

  Serial.print("Connecting to MQTT...");

  // Generate client ID
  String clientId = "ESP8266_" + String(ESP.getChipId(), HEX);

  if (mqttClient.connect(clientId.c_str())) {
    Serial.println(" Connected!");
    mqttClient.subscribe(MQTT_SUB_TOPIC);
    Serial.print("Subscribed to: ");
    Serial.println(MQTT_SUB_TOPIC);
  } else {
    Serial.print(" Failed! rc=");
    Serial.println(mqttClient.state());
  }
}

void publishStatus() {
  StaticJsonDocument<128> doc;
  doc["device_ID"] = DEVICE_ID;
  doc["status"] = isCollecting ? "COLLECTING" : "PAUSED";

  char buffer[128];
  size_t len = serializeJson(doc, buffer);

  mqttClient.publish(MQTT_STATUS_TOPIC, buffer, len);

  Serial.print("→ Status sent: ");
  Serial.println(doc["status"].as<const char*>());
}

void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String message = "";
  for (unsigned int i = 0; i < length; i++) {
    message += (char)payload[i];
  }

  message.trim();
  Serial.println("Received MQTT: " + message);

  // Parse JSON
  StaticJsonDocument<128> doc;
  DeserializationError error = deserializeJson(doc, message);
  if (error) {
    Serial.println("⚠ JSON parse failed");
    return;
  }

  const char* device = doc["device"];
  const char* command = doc["command"];

  if (strcmp(device, DEVICE_ID) != 0) {
    return; // Not for this device
  }

  if (strcmp(command, "pause") == 0 || strcmp(command, "stop") == 0) {
    isCollecting = false;
    Serial.println("→ Paused by server command");
  } else if (strcmp(command, "resume") == 0 || strcmp(command, "start") == 0) {
    isCollecting = true;
    Serial.println("→ Resumed by server command");
  } else if (strcmp(command, "status") == 0) {
    // Publish current status to server_responses
    StaticJsonDocument<128> resp;
    resp["device"] = DEVICE_ID;
    resp["status"] = isCollecting ? "collecting" : "paused";
    char buffer[128];
    size_t n = serializeJson(resp, buffer);
    mqttClient.publish("rmic_project_2/server_responses", buffer, n);
    Serial.println("→ Status sent");
  }
}

void collectAndPublish() {
  // Check WiFi
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi disconnected!");
    setupWiFi();
    return;
  }

  // Collect data
  String ssid = WiFi.SSID();
  int rssi_dbm = WiFi.RSSI();
  int rssi_quality = constrain(2 * (rssi_dbm + 100), 0, 100);
  int channel = WiFi.channel();
  int ping_ms = pingGateway();
  String timestamp = getTimestamp();

  // Print data
  Serial.println("Collected Data:");
  Serial.print("  SSID: ");
  Serial.println(ssid);
  Serial.print("  RSSI: ");
  Serial.print(rssi_dbm);
  Serial.print(" dBm (");
  Serial.print(rssi_quality);
  Serial.println("%)");
  Serial.print("  Channel: ");
  Serial.println(channel);
  Serial.print("  Ping: ");
  Serial.print(ping_ms);
  Serial.println(" ms");
  Serial.print("  Time: ");
  Serial.println(timestamp);

  // Create JSON (using static buffer to save memory)
  StaticJsonDocument<256> doc;
  doc["device_ID"] = DEVICE_ID;
  doc["ssid"] = ssid;
  doc["rssi_quality"] = rssi_quality;
  doc["channel"] = channel;
  doc["ping_latency_ms"] = ping_ms;
  doc["timestamp"] = timestamp;

  // Serialize to string
  char jsonBuffer[256];
  size_t len = serializeJson(doc, jsonBuffer);

  // Publish
  Serial.print("Publishing... ");
  if (mqttClient.publish(MQTT_PUB_TOPIC, jsonBuffer, len)) {
    Serial.println("✓ Success");
  } else {
    Serial.println("✗ Failed");
  }
}

String getTimestamp() {
  if (!timeConfigured) {
    return "BOOT+" + String(millis() / 1000) + "s";
  }

  time_t now = time(nullptr);
  if (now < 946684800) {  // Check if valid (after year 2000)
    return "BOOT+" + String(millis() / 1000) + "s";
  }

  // Format as ISO 8601
  struct tm* timeinfo = gmtime(&now);
  char buffer[25];
  strftime(buffer, sizeof(buffer), "%Y-%m-%dT%H:%M:%SZ", timeinfo);
  return String(buffer);
}

int pingGateway() {
  IPAddress gateway = WiFi.gatewayIP();

  // If no gateway, use Google DNS
  if (gateway == IPAddress(0, 0, 0, 0)) {
    gateway = IPAddress(8, 8, 8, 8);
  }

  Serial.print("  Pinging ");
  Serial.print(gateway);
  Serial.print("... ");

  // Simple ping implementation
  WiFiClient client;
  unsigned long start = millis();

  if (client.connect(gateway, 80)) {
    unsigned long elapsed = millis() - start;
    client.stop();
    Serial.print(elapsed);
    Serial.println(" ms");
    return (float)elapsed;
  } else {
    Serial.println("Failed");
    return -1;
  }
}