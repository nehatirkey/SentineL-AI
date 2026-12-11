/*
 * Sentinel AI - ESP32 Sensor Node (Reference Firmware)
 * Reads PIR, Door Magnetic Reed Switch, IR Passage, and Metal Detector
 * and emits JSON events over USB Serial at 115200 baud.
 */

const char* CAM_ID = "CAM-01";

const int PIN_PIR = 13;
const int PIN_DOOR_MAG = 14;
const int PIN_IR_PASSAGE = 27;
const int PIN_METAL_DETECT = 26;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_DOOR_MAG, INPUT_PULLUP); // LOW = closed, HIGH = opened
  pinMode(PIN_IR_PASSAGE, INPUT);
  pinMode(PIN_METAL_DETECT, INPUT);
}

void emitSensor(const char* name, bool active) {
  Serial.print("{\"cam_id\":\"");
  Serial.print(CAM_ID);
  Serial.print("\",\"sensor\":\"");
  Serial.print(name);
  Serial.print("\",\"active\":");
  Serial.print(active ? "true" : "false");
  Serial.println("}");
}

void loop() {
  emitSensor("pir", digitalRead(PIN_PIR) == HIGH);
  emitSensor("door_magnetic", digitalRead(PIN_DOOR_MAG) == HIGH);
  emitSensor("ir_passage", digitalRead(PIN_IR_PASSAGE) == LOW);
  emitSensor("metal_detector", digitalRead(PIN_METAL_DETECT) == HIGH);
  delay(1000);
}

