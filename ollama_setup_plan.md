# Setup Local AI Chatbot (Ollama + Web UI)

This plan outlines the steps to set up Ollama on your Raspberry Pi 5 (16GB RAM) and create a beautiful, high-fidelity Web UI client locally to chat with your local AI models.

Since the Raspberry Pi 5 has 16GB of RAM, we can run high-quality models (like Llama 3 8B, Qwen 2.5 7B, or Phi-3 3.8B) at very good speeds.

---

## Configuration Needed for Remote Access

Ollama needs to be configured on your Pi to allow connections from your Windows PC.

1. Install Ollama on the Pi:
   ```bash
   curl -fsSL https://ollama.com/install.sh | sh
   ```
2. Configure the systemd service to listen on all network interfaces:
   ```bash
   sudo systemctl edit ollama.service
   ```
3. Paste the following configuration under the `[Service]` section:
   ```ini
   [Service]
   Environment="OLLAMA_HOST=0.0.0.0"
   Environment="OLLAMA_ORIGINS=*"
   ```
4. Save and close the editor (if using Nano, press `Ctrl+O`, `Enter`, then `Ctrl+X`).
5. Reload systemd and restart Ollama:
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl restart ollama
   ```
6. Pull a model:
   ```bash
   ollama pull qwen2.5:7b
   # or
   ollama pull llama3
   ```
