# AI-Driven ROS 2 AMR Navigation Bridge & Command Center

A Python + WebSocket bridge and web dashboard for controlling an Autonomous Mobile Robot (AMR) using natural language commands via **Ollama** and **ROS 2 Nav2**, with a built-in **Mock Simulator** mode for offline testing without ROS 2 hardware.

## Project Structure

- `ai_nav_bridge.py` — HTTP API/static server (`--port 8080`), WebSocket telemetry hub (`--ws-port 8081`), Ollama LLM mission planner (`--ollama`), and ROS 2 Nav2 / Mock AMR simulator bridge.
- `index.html`, `app.js`, `style.css` — Interactive AMR AI Command Center web dashboard (live map canvas with pan/zoom, telemetry, and mission log).
- `amr_ai_ros2_architecture.md` — System architecture and Raspberry Pi 5 / ROS 2 Jazzy setup guide.
- `amr_components_guide.md` — Hardware and software components reference.
- `ollama_setup_plan.md` — Guide for configuring Ollama on Raspberry Pi 5 for remote access.

## Quick Start (Mock Simulator Mode)

1. Install Python dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Start the bridge and web dashboard:
   ```bash
   python3 ai_nav_bridge.py --mock
   ```
   Optional flags:
   - `--port 8080` — HTTP server port (default: `8080`)
   - `--ws-port 8081` — WebSocket telemetry port (default: `8081`)
   - `--ollama http://localhost:11434` — Ollama API base URL
3. Open **http://localhost:8080** in your browser.
