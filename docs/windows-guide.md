# Windows setup and operation

Use **Command Prompt** in the repository folder containing `face_lock.py` and `requirements.txt`. Keep the board connected with a data-capable USB cable. Remove the IO0-to-GND jumper after flashing and reset the board. Close Arduino Serial Monitor before starting Python.

## Install Python packages and models

Install Python 3.12, then run these commands once. On later sessions, activate the existing environment with the second command.

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python face_lock.py download-models
dir models\*.onnx
python -m serial.tools.list_ports
```

The models folder should contain `face_detection_yunet_2023mar.onnx` and `face_recognition_sface_2021dec.onnx`. Use the COM port shown for the FTDI adapter in Arduino IDE or the last command. The examples use COM9. Substitute your own port if it differs.

If you are updating an earlier project copy, replace the older `face_lock.py` in that folder and keep its existing `.venv`, `models`, and `enrolled` directories. A Python-only update requires no firmware upload.

## Open the live preview

```bat
python face_lock.py --help
python face_lock.py preview --port COM9
```

The help output should list `preview`. The **Smart Face Lock** window displays the ESP32-CAM feed and labels detected faces. Use good front lighting and move close enough that the shorter side of the face box reaches 70 pixels. When the window says **Face ready for enrollment**, press **Q** in the window to release the COM port. **Ctrl+C** also stops the program.

## Enroll a face

```bat
python face_lock.py enroll --port COM9 --name Demo_User
```

Look at the camera and press **Enter in Command Prompt** to capture each sample. Wait for **Sample accepted**, then vary the angle slightly. Capture five accepted samples. Use a different name for each consenting person. Names may contain letters, digits, underscores, or hyphens, with at least one letter or digit. This command creates a local `.npy` template from the live camera.

## List remove or replace an enrolled face

Stop recognition first. List templates with the first command. To revoke access, move the person's file out of `enrolled`. The second command moves one example profile into the project folder as a backup. Pick another backup name if that file already exists. Run the last command only if you want to enroll a replacement.

```bat
dir enrolled\*.npy
move /-Y "enrolled\Demo_User.npy" "Demo_User-backup.npy"
python face_lock.py enroll --port COM9 --name Demo_User
```

Keep templates and backups private. Restart recognition after changing profiles.

## Run recognition and verify the latch

```bat
python face_lock.py run --port COM9
```

1. With the servo disconnected, show an enrolled face. Check for **Access granted** after three consecutive matching frames.
2. Step out of view until the system rearms, then show an unenrolled face. Check for **Access denied**.
3. Connect the separately powered servo with its linkage detached. Check that recognition moves it to the unlocked position and that it returns to locked after three seconds.
4. Press **Q** in the window or **Ctrl+C** in Command Prompt to stop.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `invalid choice: 'preview'` | Update `face_lock.py` and confirm `preview` appears in `--help`. |
| COM port busy | Close Arduino Serial Monitor and any other copy of the Python program. |
| No face or multiple faces | Center one person with light on their face. Keep other people and photos out of view. |
| Face is too small | Move closer until the preview says the face is ready. |
| Poor image quality | Check lighting and the lens. Power off before reseating the camera ribbon. |
| Board readiness is unclear | In Arduino Serial Monitor at 115200 baud with New Line enabled, send `PING test`. Expect `FACELOCK READY test`. Close the monitor afterward. |
| Sketch ends with `expected '}'` | Open the full `SmartFaceLock/SmartFaceLock.ino` directly in Arduino IDE. |

See the [project README](../README.md) for wiring, uploading from Arduino IDE, and camera initialization errors.
