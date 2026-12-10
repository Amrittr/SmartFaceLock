# SmartFaceLock

ESP32-CAM face recognition and servo latch prototype.

![System diagram showing ESP32-CAM, laptop face recognition, and the GPIO13 servo latch](docs/images/system-diagram.png)

This project uses the **AI Thinker ESP32-CAM pinout**, PSRAM, a **5 V SG90-style positional servo** and a laptop. The sketch tries native JPEG first and falls back to RGB565 with software JPEG conversion when the detected camera rejects JPEG. The laptop runs OpenCV face recognition over the same USB serial connection used to upload the sketch. Leave the USB cable connected and the Python program running during the demonstration.

The firmware sets the servo to its locked position at startup. It opens the latch for three seconds after the laptop sees the same enrolled face in three consecutive frames. An unknown face, multiple faces, or a missing face leaves the latch locked. After granting access, the camera must see an empty view before it can grant access again.

Use a model door or bench latch. This prototype uses a 2D camera without liveness detection, so a photo can potentially be accepted. Keep enrolled face templates private and enroll only people who agree to take part.

## 1. Parts and wiring

You need the ESP32-CAM, either an ESP32-CAM-MB USB programmer board or a USB-to-UART adapter with **3.3 V logic**, a 5 V positional servo, a regulated 5 V power supply sized for the servo, jumper wires and a data-capable USB cable. A regulated 5 V, 2 A supply is a practical starting point for one small SG90-style servo. Check your specific servo's ratings.

### Servo

| Typical wire | Connection |
| --- | --- |
| Orange, yellow or white (signal) | ESP32-CAM GPIO13, marked IO13 |
| Red (power) | External regulated 5 V positive |
| Brown or black (ground) | External supply negative and ESP32-CAM GND |

Connect the grounds before power. Power the servo separately from the programmer and ESP32-CAM, and leave the two positive 5 V rails separate. Keep the microSD slot empty because GPIO13 is shared with it. Test with the servo horn or latch linkage disconnected first.

### Programming and serial connection

**ESP32-CAM-MB:** Plug the board into the MB and connect USB. Most MB programmers enter upload mode automatically. If upload stalls at Connecting, follow the programmer's BOOT and RESET procedure. Remove any temporary IO0-to-GND jumper and reset the ESP32-CAM after uploading.

**Bare board with USB-to-UART:** Use a UART adapter with 3.3 V TX/RX logic. Power the ESP32-CAM via its marked **5V** pin with a regulated 5 V source that can supply the board. Leave the adapter VCC disconnected when using this separate board supply.

| Adapter or supply | ESP32-CAM |
| --- | --- |
| Adapter TX | U0R / GPIO3 |
| Adapter RX | U0T / GPIO1 |
| Adapter GND and board supply negative | GND, shared with servo supply negative |
| Board supply +5 V | 5V |
| IO0 jumper to GND | During upload only |

With a bare board, connect IO0 to GND and reset or power-cycle to enter upload mode. After upload, disconnect that jumper and reset again for normal operation. Leave TX, RX, GND and the USB connection in place.

## 2. Upload the ESP32-CAM sketch

1. In Arduino IDE, use Boards Manager to install **esp32 by Espressif Systems**, version **3.3.12**, or a compatible 3.x release. If the package is absent from search, add the stable board index URL in Arduino IDE Settings under Additional Boards Manager URLs.
   [Espressif stable board index](https://espressif.github.io/arduino-esp32/package_esp32_index.json)
2. Open `SmartFaceLock/SmartFaceLock.ino` from this project. Select **AI Thinker ESP32-CAM** and the programmer's serial port under **Tools**. Keep the board defaults and upload.
3. Reset the board for normal operation. Optionally open Serial Monitor at **115200 baud** and reset again. The sketch should report `FACELOCK STARTED`. Close Serial Monitor before running Python.
4. The servo should move to its starting position. Adjust `LOCKED_PULSE_US` and `UNLOCKED_PULSE_US` near the top of the sketch, then re-upload. Start with small adjustments while the linkage is disconnected so the servo can move freely at both ends.

## 3. Set up face recognition on the laptop

For Windows setup and everyday use, follow the [Windows user guide](docs/windows-guide.md).

Install Python 3.12 if needed. Open Terminal in the extracted folder that contains `face_lock.py`, then run these commands on a Mac or Linux machine.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python face_lock.py download-models
python -m serial.tools.list_ports
```

On Windows, use `py -3.12 -m venv .venv`, then run `.venv\Scripts\activate.bat` in Command Prompt. The remaining Python commands are the same. Internet is needed to install the packages and download the models. Recognition runs locally afterward.

Use the USB serial port that appears when you plug in the programmer. On a Mac it typically starts with `/dev/cu.`. On Windows it is usually `COM3` or another COM number.

## 4. Enroll an authorized face and start the lock

Replace `/dev/cu.usbserial-1234` with the port from the previous step. To check the camera view before enrolling, run `python face_lock.py preview --port /dev/cu.usbserial-1234`. Center your face and move until the window shows **Face ready for enrollment**. Press **q** in the window to close it before running the enrollment command.

```bash
python face_lock.py enroll --port /dev/cu.usbserial-1234 --name Amrit
python face_lock.py run --port /dev/cu.usbserial-1234
```

1. During enrollment, stand close to the camera with good lighting. Keep one face in view. Press Enter for each of five captures and vary your head angle slightly.
2. Run the same enrollment command with a different name for each extra person. Enrollment saves face templates locally in `enrolled/`. To remove someone, delete their matching `.npy` file while monitoring is stopped.
3. Show an enrolled face. The window should print **Access granted**, the servo should open and then return to locked after three seconds.
4. Step out of view until the preview shows **Waiting for face**. Show an unenrolled face and check that the preview reports **Access denied** without moving the servo. Test two people entering the view together and check that the latch stays locked.
5. Press **q** in the preview or **Ctrl+C** in the terminal to stop. The board controls the relock timer independently of the laptop while it has power.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Upload stays on Connecting | Check for a USB data cable, selected port, and IO0 held low during reset. Then remove the jumper after upload. |
| Serial port is busy | Close Arduino Serial Monitor and any other copy of the Python program. |
| Board reports ERR PSRAM or ERR CAMERA | Check the board model and power, then reseat the camera ribbon with power off. |
| Board logs that JPEG is unsupported, then FACELOCK STARTED | The camera initialized in RGB565 mode. Continue with the same Python steps. |
| Board reboots when the servo moves | Check the servo's separate 5 V supply and the shared ground. |
| Preview shows Move closer | Move nearer and point the camera at a well-lit face. |
| Model download fails | Check internet access, then retry. The official model pages are linked below. |

### References

- [Espressif AI Thinker camera pin map](https://github.com/espressif/arduino-esp32/blob/master/libraries/ESP32/examples/Camera/CameraWebServer/camera_pins.h)
- [Espressif ESP32 boot mode and GPIO0](https://docs.espressif.com/projects/esptool/en/latest/esp32/advanced-topics/boot-mode-selection.html)
- [OpenCV recognition tutorial](https://docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html)
- [OpenCV Zoo YuNet detector](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)
- [OpenCV Zoo SFace recognizer](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface)

## Verification status

The firmware compiled for AI Thinker ESP32-CAM. A bench unit was flashed and replied to the serial readiness check. Python preview behavior was checked with simulated frames. Live preview, face enrollment, and physical latch motion still need end-to-end confirmation on the bench unit.
