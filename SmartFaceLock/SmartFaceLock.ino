#include <Arduino.h>
#include <esp_camera.h>
#include <img_converters.h>

constexpr uint8_t SERVO_PIN = 13;
constexpr uint8_t SERVO_CHANNEL = 6;  // Independent of camera XCLK's timer 0.
constexpr uint32_t BAUD_RATE = 115200;
constexpr uint32_t UNLOCK_TIME_MS = 3000;
// Adjust these with the latch linkage disconnected first.
constexpr uint16_t LOCKED_PULSE_US = 1100;
constexpr uint16_t UNLOCKED_PULSE_US = 1700;
constexpr uint32_t SERVO_PERIOD_US = 20000;
constexpr uint8_t SERVO_BITS = 14;

bool servoReady = false;
bool cameraReady = false;
bool unlocked = false;
uint32_t unlockedAt = 0;
char command[16];
size_t commandLength = 0;
bool discardLine = false;

void setServo(uint16_t pulseUs) {
  const uint32_t duty = (uint32_t(pulseUs) * (1UL << SERVO_BITS)) / SERVO_PERIOD_US;
  ledcWrite(SERVO_PIN, duty);
}

bool startCamera() {
  // AI Thinker ESP32-CAM pin mapping.
  camera_config_t config = {};
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = 5;
  config.pin_d1 = 18;
  config.pin_d2 = 19;
  config.pin_d3 = 21;
  config.pin_d4 = 36;
  config.pin_d5 = 39;
  config.pin_d6 = 34;
  config.pin_d7 = 35;
  config.pin_xclk = 0;
  config.pin_pclk = 22;
  config.pin_vsync = 25;
  config.pin_href = 23;
  config.pin_sccb_sda = 26;
  config.pin_sccb_scl = 27;
  config.pin_pwdn = 32;
  config.pin_reset = -1;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size = FRAMESIZE_QVGA;
  config.jpeg_quality = 12;
  config.fb_count = 1;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;

  esp_err_t result = esp_camera_init(&config);
  if (result == ESP_ERR_NOT_SUPPORTED) {
    Serial.println("Trying RGB565 camera mode");
    config.pixel_format = PIXFORMAT_RGB565;
    result = esp_camera_init(&config);
  }
  if (result != ESP_OK) {
    Serial.printf("ERR CAMERA INIT 0x%x\n", unsigned(result));
    return false;
  }
  const sensor_t *sensor = esp_camera_sensor_get();
  Serial.printf("Camera PID 0x%04x, mode %s\n", unsigned(sensor->id.PID),
                config.pixel_format == PIXFORMAT_JPEG ? "JPEG" : "RGB565");
  return true;
}

void sendJpeg(const uint8_t *data, size_t length) {
  Serial.printf("JPEG %u\n", unsigned(length));
  Serial.write(data, length);
}

void sendFrame() {
  if (unlocked) {
    Serial.println("BUSY");
    return;
  }
  if (!cameraReady) {
    Serial.println("ERR CAMERA");
    return;
  }

  // Return the queued buffer first so recognition uses a fresh capture.
  camera_fb_t *frame = esp_camera_fb_get();
  if (frame) {
    esp_camera_fb_return(frame);
    frame = esp_camera_fb_get();
  }
  if (!frame) {
    Serial.println("ERR CAPTURE");
    return;
  }

  if (frame->format == PIXFORMAT_JPEG) {
    sendJpeg(frame->buf, frame->len);
    esp_camera_fb_return(frame);
    return;
  }

  uint8_t *jpeg = nullptr;
  size_t jpegLength = 0;
  const bool converted = frame2jpg(frame, 75, &jpeg, &jpegLength);
  esp_camera_fb_return(frame);
  if (converted && jpegLength > 0) {
    sendJpeg(jpeg, jpegLength);
  } else {
    Serial.println("ERR JPEG CONVERSION");
  }
  free(jpeg);
}

void handleCommand(const char *line) {
  if (strncmp(line, "PING ", 5) == 0) {
    if (cameraReady && servoReady) {
      Serial.printf("FACELOCK READY %s\n", line + 5);
    } else {
      Serial.println("ERR INIT");
    }
  } else if (strcmp(line, "FRAME") == 0) {
    sendFrame();
  } else if (strcmp(line, "OPEN") == 0) {
    if (!cameraReady || !servoReady) {
      Serial.println("ERR INIT");
      return;
    }
    if (unlocked) {
      Serial.println("BUSY");
      return;
    }
    setServo(UNLOCKED_PULSE_US);
    unlockedAt = millis();
    unlocked = true;
    Serial.println("OPENED");
  } else {
    Serial.println("ERR COMMAND");
  }
}

void setup() {
  Serial.begin(BAUD_RATE);
  servoReady = ledcAttachChannel(SERVO_PIN, 50, SERVO_BITS, SERVO_CHANNEL);
  if (servoReady) {
    setServo(LOCKED_PULSE_US);
  } else {
    Serial.println("ERR SERVO PWM");
  }
  cameraReady = psramFound() && startCamera();
  if (!psramFound()) {
    Serial.println("ERR PSRAM");
  }
  Serial.println(cameraReady && servoReady ? "FACELOCK STARTED" : "ERR INIT");
}

void loop() {
  if (unlocked && millis() - unlockedAt >= UNLOCK_TIME_MS) {
    setServo(LOCKED_PULSE_US);
    unlocked = false;
  }

  if (!Serial.available()) {
    delay(1);
    return;
  }

  const char ch = char(Serial.read());
  if (ch == '\r') {
    return;
  }
  if (ch == '\n') {
    if (!discardLine && commandLength > 0) {
      command[commandLength] = '\0';
      handleCommand(command);
    }
    commandLength = 0;
    discardLine = false;
  } else if (commandLength < sizeof(command) - 1 && !discardLine) {
    command[commandLength++] = ch;
  } else {
    discardLine = true;
  }
}
