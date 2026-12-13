# Run Guide — AI-Driven ROS 2 AMR Navigation Bridge

## 1. Required System Tools & Runtime
- **Python** (`>= 3.10`) with `pip`
- **Ollama** *(Optional — if offline or not installed, the bridge automatically falls back to built-in keyword routing)*
- **ROS 2 (Jazzy / Humble) + Nav2** *(Optional — if not installed, pass `--mock` or run directly to use the built-in Mock AMR Simulator)*

## 2. Libraries & Packages Needed

### Python (`requirements.txt`)
- `requests` — Communicates with the Ollama `/api/generate` endpoint
- `websockets` — Real-time telemetry and SLAM map streaming over port `8081`

### Optional ROS 2 Packages *(only for real robot/Nav2 mode)*
- `rclpy`
- `nav2_msgs`
- `geometry_msgs`
- `nav_msgs`
- `sensor_msgs`

### Optional Ollama Model *(only for natural-language LLM planning)*
- `qwen2.5:7b` (configured in `ai_nav_bridge.py`, see `ollama_setup_plan.md`)

---

## 3. Commands to Install & Run

### Option A — Mock Simulator Mode (Run Immediately on Any PC)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 ai_nav_bridge.py --mock
```
Then open **http://localhost:8080** in your browser.

### Option B — Full Mode with Ollama + ROS 2
```bash
# Terminal 1: Start Ollama (if using local LLM)
ollama pull qwen2.5:7b
ollama serve

# Terminal 2: Source ROS 2 & start the bridge
source /opt/ros/jazzy/setup.bash
pip install -r requirements.txt
python3 ai_nav_bridge.py --port 8080 --ws-port 8081 --ollama http://localhost:11434
```
Open **http://localhost:8080** in your browser.
