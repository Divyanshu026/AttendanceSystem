# Mobile enrollment prototype

`mobile_enroll.py` provides a mobile-sized form for a name, camera photo and consent. It is a prototype, not ready for real student data or public deployment. The browser's camera option is a hint and may also allow choosing an existing image; it does not prove a live capture.

## Status
Syntax compilation passed. End-to-end enrollment and phone camera behavior remain untested.

## Local-only test
Install OpenCV and NumPy in the project environment, then run `python mobile_enroll.py` from the project directory. Open its printed URL on this computer. Ctrl+C stops it. Do not use real student photos for prototype testing.

## Phone access
Non-loopback access requires TLS: `python mobile_enroll.py --host 0.0.0.0 --cert cert.pem --key key.pem`. Use a certificate trusted by the phone and valid for the reachable hostname.
Replace 0.0.0.0 in the printed URL with that hostname and keep the token path private. Do not bypass certificate warnings.

## Storage and integration
A successful enrollment stores a normalized JPEG in `attendance.db` and in `known_faces/<name>.jpg`.
Run `main.py` from the project directory and restart it to load new faces. Deletion requires removing both copies and considering backups.

## Before real use
Add authentication and authorization, secure storage, retention and deletion procedures, rate limits and monitoring. The shared URL token is not identity verification.
Review consent and privacy requirements and test capture, recognition accuracy and error cases on the actual phones. The built-in HTTP server and Haar detector are prototype components.

## Environment
The original requirements.txt could not be installed in Python 3.13 because its NumPy <2 constraint has no matching wheel. TensorFlow 2.15.1 may also be incompatible.
For the mobile prototype, use opencv-python==4.12.0.88 with NumPy 2.2.6. This does not install or validate the full AttendanceSystem stack.
>