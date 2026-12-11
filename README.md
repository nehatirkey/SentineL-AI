# SENTINEL AI
### Intelligent Public Safety Monitoring System

**See Early. Verify Smartly. Protect Responsibly.**

SENTINEL AI is an AI-powered public safety monitoring prototype designed to support building-level surveillance through multi-camera video analysis, sensor integration, incident verification, and a centralized monitoring dashboard.

The system aims to identify potentially concerning visual events and restricted-zone activity while reducing false alerts through verification logic and human review.

---

## 1. Problem Statement

Traditional surveillance systems often depend heavily on continuous human monitoring. Important events may be overlooked, and reviewing large amounts of video footage can be time-consuming.

SENTINEL AI explores how computer vision, sensor data, and centralized monitoring can support faster identification and review of potentially concerning events.

## 2. Project Objectives

- Develop a centralized multi-camera monitoring architecture.
- Explore AI-based visual object detection.
- Support restricted-zone monitoring.
- Integrate external sensors for additional context.
- Verify potential incidents before generating alerts.
- Provide a dashboard for monitoring and reviewing events.

## 3. System Architecture

The proposed architecture follows this workflow:

**Camera Nodes → Central Processing → AI Detection → Alert Verification → Database → Web Dashboard**

### Main Components

| Component | Responsibility |
|---|---|
| Camera Manager | Manages connected camera streams |
| YOLO Detector | Performs visual object detection |
| Alert Verifier | Applies verification logic to potential alerts |
| Sensor Manager | Handles connected sensor inputs |
| Database Manager | Stores incident and detection records |
| Flask Server | Provides dashboard and server functionality |
| Dashboard | Displays monitoring information |

## 4. Key Features

- Multi-camera architecture.
- Computer vision-based object detection.
- Restricted-zone monitoring.
- Sensor integration architecture.
- Multi-frame alert verification.
- Incident logging and analytics.
- Centralized web dashboard.
- JSON fallback storage when MongoDB is unavailable.

## 5. Technology Stack

- **Programming Language:** Python
- **Computer Vision:** OpenCV
- **AI / Object Detection:** YOLO, Ultralytics
- **Backend:** Flask
- **Database:** MongoDB, JSON fallback
- **Hardware Integration:** ESP32-CAM and external sensors
- **Frontend:** HTML, CSS, JavaScript

## 6. Project Structure

```text
SENTINEL-AI/
│
├── app.py
├── requirements.txt
│
├── camera/
├── config/
├── dashboard/
├── database/
├── detection/
├── sensors/
├── server/
│
├── tests/
├── .gitignore
└── README.md
```

## 7. Installation and Setup

### Prerequisites

- Python installed
- Git installed
- Visual Studio Code (recommended)
- Webcam for local camera testing

### Clone the Repository

```bash
git clone https://github.com/nehatirkey/SentineL-AI.git
cd SentineL-AI
```

### Create a Virtual Environment

```bash
python -m venv .venv
```

### Activate the Environment (Windows PowerShell)

```powershell
.\.venv\Scripts\Activate.ps1
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

### Run the Application

```bash
python app.py
```

Follow the terminal output for the application startup status and dashboard address.

## 8. Testing

Run the project tests using:

```bash
python -m unittest tests.test_sentinel_core -v
```

The current test suite covers database fallback, detection logging, alert verification, sensor-related false-alert prevention, and restricted-zone containment.

## 9. Hardware Integration

The planned hardware architecture includes:

- ESP32-CAM camera nodes.
- PIR motion sensors.
- Reed switch sensors.
- A central laptop/server for AI processing.

The system is designed to support multiple camera nodes, with processing handled centrally.

## 10. Limitations and Responsible Use

SENTINEL AI is an academic prototype and is not a production-ready public safety system.

- Detection results may contain false positives and false negatives.
- Performance depends on camera quality, lighting, network connectivity, and model capabilities.
- Hardware integrations may require additional configuration and testing.
- Alerts should be reviewed by a human before any action is taken.
- The system does not use facial recognition or identity-based suspicion scoring.
- It must not be used as the sole basis for accusing or identifying individuals.

## 11. Future Scope

- Complete integration of multiple ESP32-CAM nodes.
- Improved sensor-to-camera event correlation.
- Better detection accuracy and evaluation.
- Enhanced dashboard visualizations.
- Notification and alert management.
- Performance testing in real-world environments.
- Secure deployment and access control.

## 12. Project Status

**Status:** Academic Prototype — Under Development

Developed as part of the Idea Innovation Lab project.

---

## Author

**Neha Tirkey**

Computer Science and Engineering (Artificial Intelligence)

---

*Building technology for safer and smarter environments.*