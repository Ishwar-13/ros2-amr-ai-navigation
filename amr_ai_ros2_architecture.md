# AI-Driven ROS 2 AMR System Architecture

This document details the system design, communication interfaces, data formats, and installation commands for the AI-Driven ROS 2 Autonomous Mobile Robot (AMR).

---

## 1. Network & Software Prerequisites (Pi 5 Side)

### A. OS & ROS 2 Installation
Ensure you are running **Ubuntu 24.04 LTS** (Noble Numbat) on your Raspberry Pi 5. Install **ROS 2 Jazzy** (or **Humble** if on Ubuntu 22.04) and the necessary navigation packages:

```bash
# Update package list
sudo apt update && sudo apt upgrade -y

# Install ROS 2 Navigation 2 & SLAM Toolbox
# (Replace 'jazzy' with your installed ROS2 distribution name if different)
sudo apt install ros-jazzy-navigation2 \
                 ros-jazzy-nav2-bringup \
                 ros-jazzy-slam-toolbox \
                 ros-jazzy-rmw-cyclonedds-cpp \
                 python3-pip -y
```

### B. Python Bridge Dependencies
Install the required Python modules on the Pi for the WebSocket and HTTP server:
```bash
pip3 install websockets requests
```

---

## 2. Dynamic Connection Data Flows

```
[Web Dashboard] <==== (WebSockets: Port 8080) ====> [ai_nav_bridge.py] <==== (HTTP: Port 11434) ====> [Ollama (LLM)]
       │                                                   │
       │ (JSON Telemetry & Logs)                           │ rclpy (ROS2 Node Client)
       ▼                                                   ▼
  [Canvas Map Render]                                [NavigateToPose Action] ──► [Nav2 Stack]
                                                     [Subscribe to /map] ◄────── [SLAM Toolbox]
```

### A. Client Request (JSON sent from Web UI to Bridge)
```json
{
  "prompt": "Move to the shipping area, wait there, and then go back to the charging dock."
}
```

### B. LLM Output Contract (JSON returned by Ollama to Bridge)
The LLM is prompted to return a strictly formatted JSON array representing the sequential task list:
```json
{
  "plan": [
    {"action": "navigate", "location": "shipping area", "x": -2.5, "y": 4.0},
    {"action": "wait", "duration": 10},
    {"action": "navigate", "location": "charging dock", "x": 0.0, "y": 0.0}
  ]
}
```

### C. Live Telemetry Frame (JSON sent from Bridge to Web UI over WebSocket)
Sent continuously (at 10-20Hz) to update the dashboard HUD and live 2D map:
```json
{
  "type": "telemetry",
  "data": {
    "pose": {"x": 1.25, "y": -0.42, "theta": 0.89},
    "battery": 87.5,
    "status": "Navigating to: shipping area",
    "distance_remaining": 1.84,
    "speed": 0.22
  }
}
```

### D. Live SLAM Map Frame (JSON sent from Bridge to Web UI on map update)
Sends metadata and a flattened array of occupancy values (-1 = unknown, 0 = free, 100 = occupied):
```json
{
  "type": "map",
  "data": {
    "width": 128,
    "height": 128,
    "resolution": 0.05,
    "origin": {"x": -3.2, "y": -3.2},
    "grid": [-1, -1, 0, 0, 100, 100, ...]
  }
}
```

---

## 3. Running the System

### Step 1: Start SLAM and Navigation on the AMR
Launch your hardware nodes (LiDAR, motor controller) along with SLAM and Nav2:
```bash
# Terminal 1: Bring up SLAM
ros2 launch slam_toolbox online_async_launch.py

# Terminal 2: Bring up Nav2
ros2 launch nav2_bringup navigation_launch.py
```

### Step 2: Start the AI Bridge Node
On the Pi, run the bridge script:
```bash
python3 ai_nav_bridge.py
```
*(If testing on your Windows PC first without ROS2 installed, run `python ai_nav_bridge.py --mock`)*.

### Step 3: Launch Web Control Panel
Open the `index.html` file in any browser on your PC, configure the bridge IP in Settings (e.g., `http://<PI_IP_ADDRESS>:8080`), and click **Connect**.
