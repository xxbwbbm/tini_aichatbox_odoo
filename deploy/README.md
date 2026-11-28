# Deploy on a VPS (24/7)

Target: Ubuntu 22.04/24.04, >= 2 vCPU, >= 4 GB RAM (Oracle Cloud Always Free Ampere A1: 2 OCPU / 12 GB is enough).

## 1. Create the server
- Create the VM, add your SSH public key, note its public IP.
- Keep only SSH (port 22) open in the cloud firewall / security list.

## 2. Install Docker
```bash
ssh ubuntu@<SERVER_IP>
git clone https://github.com/xxbwbbm/tini_aichatbox_odoo.git
cd tini_aichatbox_odoo
./deploy/setup_ubuntu.sh
exit            # log in again so the docker group applies
```

## 3. Copy secrets and the Odoo backup (from your PC, never via git)
```powershell
scp .env ubuntu@<SERVER_IP>:~/tini_aichatbox_odoo/.env
scp <backup>.zip ubuntu@<SERVER_IP>:~/
```
On the server add a database password to `.env`:
```bash
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)" >> ~/tini_aichatbox_odoo/.env
```
Compose reads `${VARS}` from the folder of the compose file, so link the root `.env` there once:
```bash
ln -s ../.env ~/tini_aichatbox_odoo/deploy/.env
```

## 4. Start the stack
```bash
cd ~/tini_aichatbox_odoo
docker compose -f deploy/docker-compose.yml up -d --build
docker compose -f deploy/docker-compose.yml ps
```

## 5. Restore the database through an SSH tunnel
```powershell
ssh -L 8069:localhost:8069 ubuntu@<SERVER_IP>
```
Open http://localhost:8069/web/database/manager on your PC → note the generated master password →
Restore → upload the zip → name `Odoo-Bakery-Master-Data` → "This database is a copy".
Then set a strong master password (Set Master Password).

## 6. Check the bot
```bash
docker compose -f deploy/docker-compose.yml logs -f bot
```
Send `/thuchi` on Telegram. Stop the bot on your laptop first (one token = one running bot).

## Update after a git push
```bash
git pull && docker compose -f deploy/docker-compose.yml up -d --build bot
```
