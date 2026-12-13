// Configuration State
let config = {
    host: localStorage.getItem('amr_bridge_host') || 'http://localhost:8080',
    wsHost: localStorage.getItem('amr_bridge_ws') || 'ws://localhost:8081'
};

// Application State
let ws = null;
let mapData = null;
let currentPose = { x: 0.0, y: 0.0, theta: 0.0 };
let logContainer = [];
let activePlan = [];

// Canvas Pan & Zoom state
let zoom = 1.0;
let pan = { x: 0, y: 0 };
let isDragging = false;
let startDrag = { x: 0, y: 0 };

// DOM Elements
const dom = {
    statusDot: document.getElementById('status-dot'),
    statusText: document.getElementById('status-text'),
    batteryFill: document.getElementById('battery-fill'),
    batteryTxt: document.getElementById('battery-txt'),
    speedTxt: document.getElementById('speed-txt'),
    headingTxt: document.getElementById('heading-txt'),
    distTxt: document.getElementById('dist-txt'),
    terminalOutput: document.getElementById('terminal-output'),
    dispatcherForm: document.getElementById('dispatcher-form'),
    dispatcherInput: document.getElementById('dispatcher-input'),
    planList: document.getElementById('plan-list'),
    estopBtn: document.getElementById('estop-btn'),
    canvas: document.getElementById('map-canvas'),
    canvasOverlay: document.getElementById('offline-map-overlay'),
    openSettingsBtn: document.getElementById('open-settings-btn'),
    closeSettingsBtn: document.getElementById('close-settings-btn'),
    settingsModal: document.getElementById('settings-modal'),
    bridgeHostInput: document.getElementById('bridge-host-input'),
    bridgeWsInput: document.getElementById('bridge-ws-input'),
    saveSettingsBtn: document.getElementById('save-settings-btn'),
    zoomInBtn: document.getElementById('zoom-in-btn'),
    zoomOutBtn: document.getElementById('zoom-out-btn'),
    resetViewBtn: document.getElementById('reset-view-btn')
};

// Canvas context
const ctx = dom.canvas.getContext('2d');

document.addEventListener('DOMContentLoaded', () => {
    setupEventListeners();
    resizeCanvas();
    connectWebSocket();
});

// Window resizing
window.addEventListener('resize', resizeCanvas);

function resizeCanvas() {
    const rect = dom.canvas.parentElement.getBoundingClientRect();
    dom.canvas.width = rect.width;
    dom.canvas.height = rect.height;
    drawMap();
}

// WebSocket Connection Management
function connectWebSocket() {
    dom.statusDot.className = 'status-dot connecting';
    dom.statusText.textContent = 'CONNECTING...';

    if (ws) {
        ws.close();
    }

    try {
        ws = new WebSocket(config.wsHost);

        ws.onopen = () => {
            dom.statusDot.className = 'status-dot connected';
            dom.statusText.textContent = 'CONNECTED';
            dom.canvasOverlay.classList.add('hidden');
            addLocalLog("[System] WebSocket link to telemetry bridge established.");
        };

        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            handleIncomingMessage(msg);
        };

        ws.onerror = (err) => {
            console.error("WS error: ", err);
        };

        ws.onclose = () => {
            dom.statusDot.className = 'status-dot disconnected';
            dom.statusText.textContent = 'OFFLINE';
            dom.canvasOverlay.classList.remove('hidden');
            addLocalLog("[System] WebSocket disconnected. Retrying in 4 seconds...");
            setTimeout(connectWebSocket, 4000);
        };

    } catch (e) {
        console.error("WS connection fail: ", e);
        setTimeout(connectWebSocket, 4000);
    }
}

// Route incoming messages from bridge node
function handleIncomingMessage(msg) {
    if (msg.type === 'telemetry') {
        updateTelemetryHUD(msg.data);
    } else if (msg.type === 'map') {
        mapData = msg.data;
        drawMap();
    } else if (msg.type === 'log') {
        appendTerminalLog(msg.data);
    }
}

// Update HUD stats
function updateTelemetryHUD(data) {
    if (data.pose) {
        currentPose = data.pose;
        dom.headingTxt.textContent = `${(currentPose.theta * (180 / Math.PI)).toFixed(1)}°`;
        drawMap();
    }
    
    // Battery Status
    if (data.battery !== undefined) {
        dom.batteryTxt.textContent = `${data.battery}%`;
        dom.batteryFill.style.width = `${data.battery}%`;
        
        // Dynamic colors for safety warnings
        dom.batteryFill.className = 'battery-fill';
        if (data.battery < 20) {
            dom.batteryFill.classList.add('danger');
        } else if (data.battery < 45) {
            dom.batteryFill.classList.add('warning');
        }
    }
    
    if (data.speed !== undefined) {
        dom.speedTxt.textContent = `${data.speed.toFixed(2)} m/s`;
    }
    
    if (data.distance_remaining !== undefined) {
        dom.distTxt.textContent = `${data.distance_remaining.toFixed(2)} m`;
    }
}

// Log handlers
function appendTerminalLog(msg) {
    const div = document.createElement('div');
    div.textContent = msg;
    dom.terminalOutput.appendChild(div);
    dom.terminalOutput.scrollTop = dom.terminalOutput.scrollHeight;
}

function addLocalLog(msg) {
    const formatted = `[${new Date().toLocaleTimeString()}] ${msg}`;
    appendTerminalLog(formatted);
}

// SLAM Map Drawing Logic
function drawMap() {
    ctx.clearRect(0, 0, dom.canvas.width, dom.canvas.height);

    if (!mapData) {
        // Draw grid placeholder
        ctx.strokeStyle = '#1f2937';
        ctx.lineWidth = 1;
        for (let i = 0; i < dom.canvas.width; i += 30) {
            ctx.beginPath();
            ctx.moveTo(i, 0);
            ctx.lineTo(i, dom.canvas.height);
            ctx.stroke();
        }
        for (let j = 0; j < dom.canvas.height; j += 30) {
            ctx.beginPath();
            ctx.moveTo(0, j);
            ctx.lineTo(dom.canvas.width, j);
            ctx.stroke();
        }
        return;
    }

    ctx.save();
    
    // Apply Pan and Zoom offsets
    ctx.translate(dom.canvas.width / 2 + pan.x, dom.canvas.height / 2 + pan.y);
    ctx.scale(zoom, zoom);

    // 1. Draw Occupancy Grid Map
    const mapWidth = mapData.width;
    const mapHeight = mapData.height;
    const res = mapData.resolution;
    
    // Scale factor (pixels per meter)
    const scale = 20.0; 

    // Pre-calculate origin positioning
    const originX = mapData.origin.x * scale;
    const originY = mapData.origin.y * scale;
    const cellSide = res * scale;

    // Draw cells
    for (let y = 0; y < mapHeight; y++) {
        for (let x = 0; x < mapWidth; x++) {
            const val = mapData.grid[y * mapWidth + x];
            if (val === -1) continue; // Skip rendering unknown to optimize CPU

            if (val === 100) {
                ctx.fillStyle = '#30363d'; // Lethal Obstacle (Walls)
            } else if (val === 0) {
                ctx.fillStyle = '#0d1117'; // Explored Free Space
            } else {
                ctx.fillStyle = '#161b22'; // Low/mid cost zones
            }
            
            ctx.fillRect(originX + x * cellSide, originY + y * cellSide, cellSide + 0.5, cellSide + 0.5);
        }
    }

    // 2. Draw Known Waypoint Labels
    ctx.font = '10px Share Tech Mono';
    ctx.fillStyle = '#58a6ff';
    ctx.textAlign = 'center';
    
    const locations = {
        "charging dock": {x: 0.0, y: 0.0},
        "loading dock": {x: 2.5, y: 1.8},
        "shipping area": {x: -3.5, y: 4.2},
        "assembly line": {x: 4.0, y: -2.5},
        "storage zone": {x: -2.0, y: -3.5}
    };

    Object.entries(locations).forEach(([name, pos]) => {
        const wx = pos.x * scale;
        const wy = -pos.y * scale; // invert Y for standard screen coordinates
        
        ctx.beginPath();
        ctx.arc(wx, wy, 4, 0, Math.PI * 2);
        ctx.fillStyle = 'rgba(88, 166, 255, 0.4)';
        ctx.fill();
        ctx.strokeStyle = '#58a6ff';
        ctx.stroke();
        
        ctx.fillStyle = '#8b949e';
        ctx.fillText(name.toUpperCase(), wx, wy - 8);
    });

    // 3. Draw Target Marker (Destination)
    if (activePlan.length > 0) {
        const activeStep = activePlan.find(s => s.status === 'active');
        if (activeStep && activeStep.action === 'navigate') {
            const tx = activeStep.x * scale;
            const ty = -activeStep.y * scale;
            
            ctx.strokeStyle = '#f85149';
            ctx.lineWidth = 1.5;
            ctx.beginPath();
            ctx.arc(tx, ty, 8, 0, Math.PI * 2);
            ctx.moveTo(tx - 12, ty);
            ctx.lineTo(tx + 12, ty);
            ctx.moveTo(tx, ty - 12);
            ctx.lineTo(tx, ty + 12);
            ctx.stroke();
        }
    }

    // 4. Draw Robot Pose (glowing triangular arrow)
    const rx = currentPose.x * scale;
    const ry = -currentPose.y * scale; // invert Y
    
    ctx.save();
    ctx.translate(rx, ry);
    ctx.rotate(-currentPose.theta); // invert rotation to align Y direction

    // Draw glow circle
    ctx.beginPath();
    ctx.arc(0, 0, 16, 0, Math.PI * 2);
    ctx.fillStyle = 'rgba(56, 189, 248, 0.15)';
    ctx.fill();

    // Draw robot body (triangle)
    ctx.beginPath();
    ctx.moveTo(12, 0);
    ctx.lineTo(-8, -8);
    ctx.lineTo(-4, 0);
    ctx.lineTo(-8, 8);
    ctx.closePath();
    ctx.fillStyle = '#58a6ff';
    ctx.fill();
    ctx.strokeStyle = '#ffffff';
    ctx.lineWidth = 1.5;
    ctx.stroke();
    
    ctx.restore();

    ctx.restore();
}

// User Interaction Setup
function setupEventListeners() {
    // Zoom operations
    dom.zoomInBtn.addEventListener('click', () => { zoom *= 1.2; drawMap(); });
    dom.zoomOutBtn.addEventListener('click', () => { zoom /= 1.2; drawMap(); });
    dom.resetViewBtn.addEventListener('click', () => { zoom = 1.0; pan = { x: 0, y: 0 }; drawMap(); });

    // Drag-to-pan Canvas
    dom.canvas.addEventListener('mousedown', (e) => {
        isDragging = true;
        startDrag.x = e.clientX - pan.x;
        startDrag.y = e.clientY - pan.y;
    });

    window.addEventListener('mousemove', (e) => {
        if (isDragging) {
            pan.x = e.clientX - startDrag.x;
            pan.y = e.clientY - startDrag.y;
            drawMap();
        }
    });

    window.addEventListener('mouseup', () => {
        isDragging = false;
    });

    // Quick Waypoint Clicking
    document.querySelectorAll('.waypoint-btn').forEach(btn => {
        btn.addEventListener('click', (e) => {
            const loc = e.target.dataset.loc;
            dispatchDirectWaypoint(loc);
        });
    });

    // E-STOP Trigger
    dom.estopBtn.addEventListener('click', triggerEstop);

    // Dispatch Command Form Submit
    dom.dispatcherForm.addEventListener('submit', handleDispatcherSubmit);

    // Settings Modal controls
    dom.openSettingsBtn.addEventListener('click', () => {
        dom.bridgeHostInput.value = config.host;
        dom.bridgeWsInput.value = config.wsHost;
        dom.settingsModal.classList.remove('hidden');
    });
    
    dom.closeSettingsBtn.addEventListener('click', () => dom.settingsModal.classList.add('hidden'));
    
    dom.saveSettingsBtn.addEventListener('click', () => {
        config.host = dom.bridgeHostInput.value.trim();
        config.wsHost = dom.bridgeWsInput.value.trim();
        localStorage.setItem('amr_bridge_host', config.host);
        localStorage.setItem('amr_bridge_ws', config.wsHost);
        dom.settingsModal.classList.add('hidden');
        connectWebSocket();
    });
}

// Direct waypoint command trigger
function dispatchDirectWaypoint(locationName) {
    addLocalLog(`[Dispatcher] Quick-sending goal: ${locationName.toUpperCase()}`);
    sendApiPrompt(`Go to the ${locationName}`);
}

// Emergency cut-off trigger API request
async function triggerEstop() {
    try {
        const response = await fetch(`${config.host}/api/estop`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        if (response.ok) {
            addLocalLog("[E-STOP] Emergency cut signal acknowledged by bridge.");
            activePlan = [];
            renderPlanList();
        }
    } catch (e) {
        addLocalLog("[ERROR] Failed to send emergency stop. Link down!");
    }
}

// Submit prompt to Ollama parsing pipeline
async function handleDispatcherSubmit(e) {
    e.preventDefault();
    const prompt = dom.dispatcherInput.value.trim();
    if (!prompt) return;

    dom.dispatcherInput.value = '';
    sendApiPrompt(prompt);
}

async function sendApiPrompt(promptText) {
    addLocalLog(`[AI Dispatcher] Submitting plan: "${promptText}"`);
    
    try {
        const response = await fetch(`${config.host}/api/prompt`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ prompt: promptText })
        });
        
        if (!response.ok) throw new Error("Server rejected dispatch proposal.");
        
        const data = await response.json();
        
        if (data.plan && data.plan.plan) {
            // Build the local plan list view structure
            activePlan = data.plan.plan.map((step, idx) => ({
                ...step,
                status: idx === 0 ? 'active' : 'pending' // activate first step
            }));
            renderPlanList();
        }
        
    } catch (err) {
        addLocalLog(`[ERROR] Plan submission failed: ${err.message}`);
    }
}

// Plan renderer checklist
function renderPlanList() {
    dom.planList.innerHTML = '';
    
    if (activePlan.length === 0) {
        dom.planList.innerHTML = '<div class="empty-plan-placeholder">No active mission. Wait for dispatch...</div>';
        return;
    }

    activePlan.forEach((step, idx) => {
        const div = document.createElement('div');
        div.className = `plan-item ${step.status}`;
        
        let icon = "📍";
        let label = "NAVIGATE";
        let desc = "";

        if (step.action === 'navigate') {
            desc = `Move to ${step.location.toUpperCase()} (${step.x}, ${step.y})`;
        } else if (step.action === 'wait') {
            icon = "⏱️";
            label = "WAIT CYCLE";
            desc = `Wait idle for ${step.duration} seconds`;
        }

        div.innerHTML = `
            <div class="step-num">${idx + 1}</div>
            <div class="step-details">
                <h4>${label}</h4>
                <span>${desc}</span>
            </div>
            <div style="font-size:18px;">${icon}</div>
        `;
        
        dom.planList.appendChild(div);
    });
}
