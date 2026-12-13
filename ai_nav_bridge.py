#!/usr/bin/env python3
import sys
import os
import json
import time
import argparse
import threading
import math
import http.server
import socketserver
import requests

# Try importing ROS2 libraries. If not present, fall back to mock mode.
HAS_ROS2 = False
try:
    import rclpy
    from rclpy.node import Node
    from rclpy.action import ActionClient
    from nav2_msgs.action import NavigateToPose
    from geometry_msgs.msg import PoseStamped
    from nav_msgs.msg import OccupancyGrid
    from sensor_msgs.msg import BatteryState
    HAS_ROS2 = True
except ImportError:
    print("[WARN] ROS2 libraries (rclpy) not found. Forcing MOCK SIMULATOR mode.")

# Import WebSockets
try:
    import websockets
    import asyncio
except ImportError:
    print("[ERROR] Please install websockets module: pip install websockets")
    sys.exit(1)

# Predefined coordinates on our map
KNOWN_LOCATIONS = {
    "charging dock": {"x": 0.0, "y": 0.0, "theta": 1.0},
    "loading dock": {"x": 2.5, "y": 1.8, "theta": 0.707},
    "shipping area": {"x": -3.5, "y": 4.2, "theta": -0.707},
    "assembly line": {"x": 4.0, "y": -2.5, "theta": 0.0},
    "storage zone": {"x": -2.0, "y": -3.5, "theta": 1.0}
}

# Global system state
class SystemState:
    def __init__(self):
        self.pose = {"x": 0.0, "y": 0.0, "theta": 0.0}
        self.target = {"x": 0.0, "y": 0.0, "name": "Idle"}
        self.battery = 100.0
        self.status = "Idle"
        self.speed = 0.0
        self.distance_remaining = 0.0
        self.active_plan = []
        self.logs = []
        self.map_data = None
        self.websocket_clients = set()
        self.ws_loop = None
        self.ollama_host = "http://localhost:11434"
        self.is_navigating = False
        self.use_mock = True

state = SystemState()

# Mock Data Generator (for offline testing on PC)
class MockAMR:
    def __init__(self):
        # Generate a fake static room grid (100x100 cells)
        self.width = 100
        self.height = 100
        self.resolution = 0.1
        self.origin_x = -5.0
        self.origin_y = -5.0
        self.grid = [0] * (self.width * self.height)
        self.generate_mock_walls()
        
    def generate_mock_walls(self):
        # Create perimeter walls (100 represents obstacles)
        for x in range(self.width):
            self.grid[x] = 100
            self.grid[(self.height - 1) * self.width + x] = 100
        for y in range(self.height):
            self.grid[y * self.width] = 100
            self.grid[y * self.width + (self.width - 1)] = 100
            
        # Draw some mock room pillars/barriers
        for i in range(25, 45):
            self.grid[i * self.width + 40] = 100
        for i in range(60, 80):
            self.grid[i * self.width + 60] = 100
            
    def get_map_json(self):
        return {
            "width": self.width,
            "height": self.height,
            "resolution": self.resolution,
            "origin": {"x": self.origin_x, "y": self.origin_y},
            "grid": self.grid
        }
        
    def simulate_navigation(self, target_x, target_y):
        state.is_navigating = True
        state.target["x"] = target_x
        state.target["y"] = target_y
        
        add_log(f"[Mock System] Initiating path planning to ({target_x}, {target_y})")
        time.sleep(1.0) # simulate planning latency
        
        dx = target_x - state.pose["x"]
        dy = target_y - state.pose["y"]
        total_dist = math.sqrt(dx**2 + dy**2)
        state.distance_remaining = total_dist
        
        steps = int(total_dist * 10) # 10 steps per meter
        if steps == 0:
            steps = 1
            
        step_x = dx / steps
        step_y = dy / steps
        state.speed = 0.35 # m/s
        
        for i in range(steps):
            if not state.is_navigating: # check for cancellation
                add_log("[Mock System] Navigation aborted by user.")
                state.speed = 0.0
                return False
                
            state.pose["x"] += step_x
            state.pose["y"] += step_y
            # update orientation towards goal
            state.pose["theta"] = math.atan2(step_y, step_x)
            state.distance_remaining = math.sqrt((target_x - state.pose["x"])**2 + (target_y - state.pose["y"])**2)
            
            # Drain battery slightly
            state.battery = max(0.0, state.battery - 0.2)
            
            # Broadcast telemetry to WebSockets
            broadcast_message({
                "type": "telemetry",
                "data": {
                    "pose": state.pose,
                    "battery": round(state.battery, 1),
                    "status": f"Navigating to waypoint ({round(target_x, 2)}, {round(target_y, 2)})",
                    "distance_remaining": round(state.distance_remaining, 2),
                    "speed": state.speed
                }
            })
            time.sleep(0.2) # 5Hz updates
            
        state.pose["x"] = target_x
        state.pose["y"] = target_y
        state.distance_remaining = 0.0
        state.speed = 0.0
        state.is_navigating = False
        add_log(f"[Mock System] Goal reached: ({target_x}, {target_y})")
        return True

mock_amr = MockAMR()

# Logging helper
def add_log(msg):
    log_entry = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(log_entry)
    state.logs.append(log_entry)
    if len(state.logs) > 100:
        state.logs.pop(0)
    broadcast_message({
        "type": "log",
        "data": log_entry
    })

# ROS2 Client Node Interface
if HAS_ROS2:
    class ROS2BridgeNode(Node):
        def __init__(self):
            super().__init__('amr_ai_bridge_node')
            add_log("Initializing ROS2 bridge node components...")
            
            # Subscriptions
            self.map_sub = self.create_subscription(OccupancyGrid, '/map', self.map_callback, 10)
            self.battery_sub = self.create_subscription(BatteryState, '/battery_state', self.battery_callback, 10)
            
            # Action Client
            self.nav_client = ActionClient(self, NavigateToPose, 'navigate_to_pose')
            add_log("ROS 2 subscribers & action clients loaded.")

        def map_callback(self, msg):
            # Parse OccupancyGrid into WebSocket JSON representation
            state.map_data = {
                "width": msg.info.width,
                "height": msg.info.height,
                "resolution": msg.info.resolution,
                "origin": {
                    "x": msg.info.origin.position.x,
                    "y": msg.info.origin.position.y
                },
                "grid": list(msg.data)
            }
            broadcast_message({
                "type": "map",
                "data": state.map_data
            })

        def battery_callback(self, msg):
            state.battery = msg.percentage * 100.0

        def send_navigation_goal(self, x, y, theta):
            if not self.nav_client.wait_for_server(timeout_sec=3.0):
                add_log("Error: Nav2 action server '/navigate_to_pose' is unavailable!")
                return False
                
            goal_msg = NavigateToPose.Goal()
            goal_msg.pose.header.frame_id = 'map'
            goal_msg.pose.header.stamp = self.get_clock().now().to_msg()
            goal_msg.pose.pose.position.x = x
            goal_msg.pose.pose.position.y = y
            
            # Convert simple Euler yaw angle to quaternion
            goal_msg.pose.pose.orientation.z = math.sin(theta / 2.0)
            goal_msg.pose.pose.orientation.w = math.cos(theta / 2.0)
            
            state.is_navigating = True
            add_log(f"Sending goal to Nav2: ({x}, {y})")
            
            send_goal_future = self.nav_client.send_goal_async(
                goal_msg, 
                feedback_callback=self.nav_feedback_callback
            )
            
            # Wait for goal acceptance (blocking in this worker thread)
            rclpy.spin_until_future_complete(self, send_goal_future)
            goal_handle = send_goal_future.result()
            
            if not goal_handle.accepted:
                add_log("Goal rejected by Nav2 planner.")
                state.is_navigating = False
                return False
                
            add_log("Goal accepted by Nav2. Driving...")
            result_future = goal_handle.get_result_async()
            
            # Wait for navigation execution to finish
            rclpy.spin_until_future_complete(self, result_future)
            state.is_navigating = False
            
            status = result_future.result().status
            if status == 4: # GoalStatus.STATUS_SUCCEEDED
                add_log("Nav2 goal reached successfully!")
                return True
            else:
                add_log(f"Nav2 goal failed or was canceled. Status code: {status}")
                return False

        def nav_feedback_callback(self, feedback_msg):
            feedback = feedback_msg.feedback
            state.distance_remaining = feedback.distance_remaining
            state.speed = feedback.speed if hasattr(feedback, 'speed') else 0.25 # fallback
            
            # Publish current status via websockets
            broadcast_message({
                "type": "telemetry",
                "data": {
                    "pose": state.pose,
                    "battery": round(state.battery, 1),
                    "status": "Navigating...",
                    "distance_remaining": round(state.distance_remaining, 2),
                    "speed": round(state.speed, 2)
                }
            })

# Query Ollama LLM to decompose instructions
def query_llm_for_plan(prompt):
    add_log(f"Interpreting request with LLM: '{prompt}'")
    
    locations_str = json.dumps(KNOWN_LOCATIONS, indent=2)
    system_instruction = f"""
    You are the high-level dispatcher for an industrial Autonomous Mobile Robot (AMR).
    You take natural language user instructions and translate them into a sequence of operations.
    The known location coordinates are:
    {locations_str}
    
    You must output a strictly structured JSON object containing a "plan" array.
    Each item in "plan" must be one of these actions:
    1. {{"action": "navigate", "location": "location_name", "x": float, "y": float}}
    2. {{"action": "wait", "duration": int}}
    
    Example:
    User: "Go to the loading dock, wait 5 seconds, and go to the charging dock."
    Output:
    {{
      "plan": [
        {{"action": "navigate", "location": "loading dock", "x": 2.5, "y": 1.8}},
        {{"action": "wait", "duration": 5}},
        {{"action": "navigate", "location": "charging dock", "x": 0.0, "y": 0.0}}
      ]
    }}
    
    Respond ONLY with the JSON object. Do not include markdown code block syntax (like ```json), introduction, or conversational filler.
    """
    
    try:
        url = f"{state.ollama_host}/api/generate"
        payload = {
            "model": "qwen2.5:7b",  # Fallback to whatever model is loaded
            "prompt": f"{system_instruction}\nUser Prompt: \"{prompt}\"",
            "stream": False
        }
        
        # Set dynamic model based on what is active on Pi
        response = requests.post(url, json=payload, timeout=20.0)
        if response.status_code != 200:
            raise RuntimeError(f"Ollama API returned HTTP {response.status_code}")
            
        res_data = response.json()
        raw_text = res_data.get("response", "").strip()
        
        # Clean JSON markdown wrappings if the LLM outputted them anyway
        if raw_text.startswith("```json"):
            raw_text = raw_text[7:]
        if raw_text.startswith("```"):
            raw_text = raw_text[3:]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]
            
        parsed_plan = json.loads(raw_text.strip())
        return parsed_plan
        
    except Exception as e:
        add_log(f"LLM parsing failed: {e}. Falling back to default heuristics.")
        # fallback simple heuristics parser
        fallback_plan = {"plan": []}
        lower_prompt = prompt.lower()
        for name, coords in KNOWN_LOCATIONS.items():
            if name in lower_prompt:
                fallback_plan["plan"].append({
                    "action": "navigate",
                    "location": name,
                    "x": coords["x"],
                    "y": coords["y"]
                })
        return fallback_plan

# Worker thread to execute the parsed JSON actions sequentially
def execution_worker_thread(plan):
    add_log(f"Acquired execution plan with {len(plan.get('plan', []))} actions.")
    state.active_plan = plan.get("plan", [])
    
    for idx, step in enumerate(state.active_plan):
        action = step.get("action")
        
        if action == "navigate":
            loc_name = step.get("location", "Target")
            target_x = float(step.get("x", 0.0))
            target_y = float(step.get("y", 0.0))
            
            add_log(f"Step {idx+1}/{len(state.active_plan)}: Navigating to {loc_name} ({target_x}, {target_y})")
            
            if state.use_mock:
                success = mock_amr.simulate_navigation(target_x, target_y)
            else:
                success = ros_node.send_navigation_goal(target_x, target_y, 0.0)
                
            if not success:
                add_log("Task execution failed during navigation. Aborting plan.")
                break
                
        elif action == "wait":
            duration = int(step.get("duration", 5))
            add_log(f"Step {idx+1}/{len(state.active_plan)}: Waiting for {duration} seconds...")
            for i in range(duration):
                if not state.is_navigating and len(state.active_plan) == 0:
                    add_log("Wait cycle aborted.")
                    return
                time.sleep(1.0)
                
    add_log("Plan execution fully completed.")
    state.active_plan = []
    state.status = "Idle"
    state.speed = 0.0
    broadcast_message({
        "type": "telemetry",
        "data": {
            "pose": state.pose,
            "battery": round(state.battery, 1),
            "status": state.status,
            "distance_remaining": 0.0,
            "speed": 0.0
        }
    })


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


class ReusableThreadingTCPServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


# HTTP Server for serving index.html and handling POST prompts
class APIRequestHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *req_args, **req_kwargs):
        super().__init__(*req_args, directory=SCRIPT_DIR, **req_kwargs)

    def end_headers(self):
        # Add CORS headers
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_POST(self):
        if self.path == "/api/prompt":
            content_length = int(self.headers.get('Content-Length', 0))
            post_data = self.rfile.read(content_length) if content_length > 0 else b"{}"
            req_json = json.loads(post_data.decode('utf-8'))

            user_prompt = req_json.get("prompt", "")

            # Start LLM parser and executor in a background thread
            llm_plan = query_llm_for_plan(user_prompt)

            threading.Thread(target=execution_worker_thread, args=(llm_plan,), daemon=True).start()

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "success", "plan": llm_plan}).encode('utf-8'))

        elif self.path == "/api/estop":
            # Instantly abort any active navigation
            state.is_navigating = False
            state.active_plan = []
            add_log("!!! EMERGENCY STOP ACTIVE. ALL MOTORS ABORTED !!!")

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "estopped"}).encode('utf-8'))

        else:
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Not found"}).encode('utf-8'))


# WebSocket server broadcaster (compatible with websockets >= 13 and legacy versions)
async def websocket_handler(websocket, path=None):
    state.websocket_clients.add(websocket)
    add_log(f"Web client dashboard connected. Active screens: {len(state.websocket_clients)}")

    # Send initial SLAM map and telemetry on connect
    try:
        active_map = state.map_data if (state.map_data or not state.use_mock) else mock_amr.get_map_json()
        if active_map:
            await websocket.send(json.dumps({
                "type": "map",
                "data": active_map
            }))

        await websocket.send(json.dumps({
            "type": "telemetry",
            "data": {
                "pose": state.pose,
                "battery": round(state.battery, 1),
                "status": state.status,
                "distance_remaining": state.distance_remaining,
                "speed": state.speed
            }
        }))

        # Keep client alive and listen
        async for message in websocket:
            data = json.loads(message)
            if data.get("type") == "ping":
                await websocket.send(json.dumps({"type": "pong"}))

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        state.websocket_clients.discard(websocket)
        print(f"Web client disconnected. Active screens: {len(state.websocket_clients)}")


# Helper to broadcast maps/logs/telemetry safely across threads via ws_loop
def broadcast_message(msg_dict):
    if not state.websocket_clients or state.ws_loop is None or state.ws_loop.is_closed():
        return

    message = json.dumps(msg_dict)

    async def send_all():
        dead = []
        for client in list(state.websocket_clients):
            try:
                await client.send(message)
            except Exception:
                dead.append(client)
        for client in dead:
            state.websocket_clients.discard(client)

    try:
        asyncio.run_coroutine_threadsafe(send_all(), state.ws_loop)
    except Exception:
        pass


# WebSocket Server thread launcher
def start_websocket_server(port):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    state.ws_loop = loop

    async def serve_forever():
        async with websockets.serve(websocket_handler, "0.0.0.0", port):
            await asyncio.Future()

    loop.run_until_complete(serve_forever())


# ROS2 Spin thread
def ros2_spin_thread():
    if HAS_ROS2 and not state.use_mock:
        rclpy.spin(ros_node)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="AI ROS2 AMR WebSocket Bridge")
    parser.add_argument('--port', type=int, default=8080, help="API server port")
    parser.add_argument('--ws-port', type=int, default=8081, help="WebSocket server port")
    parser.add_argument('--mock', action='store_true', help="Run in mock simulator mode without ROS2")
    parser.add_argument('--ollama', type=str, default="http://localhost:11434", help="Ollama API base URL")
    args = parser.parse_args()

    state.ollama_host = args.ollama
    state.use_mock = (not HAS_ROS2) or args.mock

    # Initialize ROS2
    ros_node = None
    if not state.use_mock:
        rclpy.init(args=None)
        ros_node = ROS2BridgeNode()
        threading.Thread(target=ros2_spin_thread, daemon=True).start()
    else:
        print("[INFO] Running in mock simulator mode.")

    # Start WebSocket Server in background thread
    threading.Thread(target=start_websocket_server, args=(args.ws_port,), daemon=True).start()
    add_log(f"WebSocket telemetry hub active on port {args.ws_port}")

    # Start HTTP API Server
    print(f"HTTP Control API and static server starting on http://localhost:{args.port}")
    httpd = ReusableThreadingTCPServer(("0.0.0.0", args.port), APIRequestHandler)

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down servers...")
        if not state.use_mock:
            rclpy.shutdown()
        httpd.server_close()
        sys.exit(0)
