# Deployment guide

This guide lets another engineer redeploy AgriVibe (with Case 1 and Case 2) from scratch on one AWS EC2 instance, using the fork's `compose.yaml`. It ends with how to redeploy, how to run the failure tests, and the teardown plan.

## What gets deployed

Four containers from `compose.yaml`:

| Service | Purpose | Port | Public? |
|---|---|---|---|
| `frontend` | The web app the farmer uses | 7860 | **Yes, the only public port** |
| `backend` | FastAPI app: orchestrator, specialists, memory, cache, tracing | 8000 | No (Compose network only) |
| `fieldsat` | FieldSat MCP server on live Copernicus and Open-Meteo data | 8001 | No |
| `market` | Market MCP server (Case 1, made-up data) | 8002 | No |

Services reach each other by name inside the Compose network (`http://fieldsat:8001/mcp`, `http://market:8002/mcp`). No reverse proxy is used, the frontend waits up to 180 s for the backend (`AGRIVIBE_TIMEOUT: "180"`), which is above the 180 s minimum proxy timeout the project asks for.

## 1. Keys you need

Put these in the server `.env` (step 5). **Never commit them, never put them in an image.**

| Variable | Needed for |
|---|---|
| `OPENAI_API_KEY` | Chat model, judge model and moderation |
| `PINECONE_API_KEY` | Knowledge base search |
| `COPERNICUS_CLIENT_ID`, `COPERNICUS_CLIENT_SECRET` | FieldSat live satellite data (it refuses to start without them) |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Tracing (the app runs without them) |

## 2. Cost control (do this first)

- **AWS budget alert.** In the console go to Billing, Budgets, Create budget. This deployment uses a monthly cost budget ("My Zero-Spend Budget", US$1) with an email alert. A budget only alerts and it does not stop spending.
- **OpenAI spending limit.** Set a monthly limit in the OpenAI dashboard before deploying.
- **Free tier.** Use an instance type that your account's free plan covers.

## 3. Create the instance

1. In the EC2 console choose a region near you and launch an **Ubuntu** instance with at least 4 GB of memory (the deployment ran on about 3.7 GiB with 2 GB of swap added) and at least 20 GB of disk.
2. Create (or choose) a key pair and keep the `.pem` file safe.
3. Create a **security group** with exactly two inbound rules:
   - **SSH (22) from My IP only.** Never `0.0.0.0/0`.
   - **Custom TCP 7860 from anywhere** (the frontend).
   Do not open 8000, 8001 or 8002.
4. Auto-assign a public IPv4 address. The address stays the same across a reboot but **changes on Stop and Start**.

If SSH stops working later (for example you changed networks), edit the SSH rule and choose "My IP" again.

## 4. Install the tools on the server

```bash
ssh -i "path/to/your-key.pem" ubuntu@<EC2_PUBLIC_IP>

# Docker Engine with the Compose v2 plugin, and git
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git
sudo usermod -aG docker ubuntu
# log out and back in so the group change applies, then check:
docker compose version
```

Add swap so the image builds do not run out of memory:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

## 5. Get the code and the secrets

```bash
git clone https://github.com/asnaassalam/agrivibes.git
cd agrivibes
nano .env          # create the file at the repository root
chmod 600 .env
```

The `.env` at the repository root is the only env file used. Both `backend` and `fieldsat` read it through `env_file: .env`. It must contain the keys from step 1 and:

```
LANGFUSE_ENVIRONMENT=production
MODERATION=true
FRONTEND_PORT=7860
```

Do **not** copy `.env.example` over an existing `.env` (this one replaces a filled-in file with the blank template). Optional Case 2 settings can be added to the same file:

```
SPECIALIST_TIMEOUT_S=30
TOOL_CACHE_TTL_S=300
```

Why the secrets never reach an image: `backend`, `fieldsat` and `market-mcp` each have their own `.dockerignore` and their own build context, and the root `.env` is outside all of them. Git also ignores `.env`. Check with `git status` (it must not list `.env`) and `ls -l .env` (it must show `-rw-------`).

## 6. Build and start

```bash
docker compose up -d --build
docker compose ps
```

Wait until all four services say `healthy` (the first build takes a few minutes). If a build fails with a download timeout (for example while fetching a Python package), run the same command again.

Check the production settings:

```bash
docker compose logs backend | grep -i "market tools"     # both market tools are loaded
docker compose exec backend env | grep LANGFUSE_ENVIRONMENT   # production
grep -rn "reload" compose.yaml backend/Dockerfile        # prints nothing: no auto-reload
```

The backend runs `uvicorn ... --workers 1` with no reload. One worker is deliberate: conversation memory and the tool cache live in the memory of that process.

## 7. Verify

1. Open `http://<EC2_PUBLIC_IP>:7860` and ask "What was the price of Nadu rice last week?" and "How is my field SL-PADDY-MINNERIYA doing?".
2. From **your own computer** (not the server), check that only the frontend port is open. In PowerShell:
   ```powershell
   Test-NetConnection <EC2_PUBLIC_IP> -Port 7860   # TcpTestSucceeded : True
   Test-NetConnection <EC2_PUBLIC_IP> -Port 8000   # TcpTestSucceeded : False
   Test-NetConnection <EC2_PUBLIC_IP> -Port 8001   # TcpTestSucceeded : False
   Test-NetConnection <EC2_PUBLIC_IP> -Port 8002   # TcpTestSucceeded : False
   ```
3. In Langfuse open Tracing and filter by Environment = `production`. A trace per question should appear.

## 8. Redeploy after a code change

```bash
cd ~/agrivibes
git pull
docker compose up -d --build
docker compose ps
```

Merging to `main` does **not** redeploy by itself. Changing `.env` needs `docker compose up -d --force-recreate backend fieldsat`.

## 9. Failure tests on the deployed system

Always run these from `~/agrivibes` and restore the system afterwards.

**Market server off and back on (Case 1):**
```bash
docker compose stop market
# ask a price question: "Price information is not available right now."
docker compose start market
sleep 20
docker compose restart backend      # the backend loads the market tools only at startup
```

**FieldSat off and back on (Case 2):**
```bash
docker compose stop fieldsat
# ask "How is my field ... doing?": the site shows "No data from Farm context, Weather"
docker compose start fieldsat
sleep 20
docker compose restart backend
```

**Slow and broken fields (demo mode, Case 2).** The fields `SL-PADDY-SLOW`, `SL-PADDY-SAT-FAIL`, `SL-PADDY-WEATHER-FAIL` and `SL-PADDY-POOR` exist only in FieldSat's demo mode. The Compose file starts the live server, so create a temporary override file on the server (do not commit it):
```bash
cat > compose.demo.yaml <<'EOF'
services:
  fieldsat:
    command: ["python", "-c", "from fieldsat.cli import main; main(['--transport','http','--host','0.0.0.0','--port','8001','--demo'])"]
EOF
echo 'SPECIALIST_TIMEOUT_S=8' >> .env
docker compose -f compose.yaml -f compose.demo.yaml up -d --force-recreate fieldsat backend
```
Ask the demo-field questions, then **go back to live data**:
```bash
nano .env          # delete the SPECIALIST_TIMEOUT_S=8 line
rm compose.demo.yaml
docker compose up -d --force-recreate fieldsat backend
```
Do not leave the server in demo mode.

**Seeing the `missing` list.** The website prints it as "No data from ...". To print it from the API (port 8000 is private), run it inside the backend container:
```bash
docker compose exec backend python -c "import json,urllib.request as u;r=u.Request('http://localhost:8000/chat',json.dumps({'message':'How is my field SL-PADDY-SLOW doing?','user_id':'farmer-001'}).encode(),{'Content-Type':'application/json'});d=json.load(u.urlopen(r,timeout=200));print(d['missing'],d['guardrails']);print(d['answer'])"
```

## 10. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| `fieldsat` stays unhealthy | Missing or blank Copernicus keys in the root `.env`. Check `.env`, then `docker compose up -d --force-recreate fieldsat` |
| `no configuration file provided` | You are not in `~/agrivibes` |
| A price question says "not available" after the market came back | The backend loads tools only at startup: `docker compose restart backend` |
| SSH times out | Your IP changed: edit the SSH rule to "My IP" |
| No traces in Langfuse | Check the three Langfuse variables in `.env` and recreate the backend |
| Slow first build or a download timeout | Run `docker compose up -d --build` again |

## 11. Teardown plan

1. In the EC2 console, **terminate** the instance (its volume is deleted with it by default; check Volumes afterwards).
2. Delete the **security group** (`agrivibes-sg`) and the **key pair** (and delete the `.pem` file from your computer).
3. If you created an Elastic IP, release it. (This deployment used the instance's normal public IP.)
4. Keep the AWS **budget alert** for a few more days, then check Billing the next day to confirm the cost is zero.
5. Rotate or delete the personal keys that were on the server (Pinecone, Copernicus, Langfuse). 