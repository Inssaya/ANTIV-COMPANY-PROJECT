<!-- Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier -->
<!-- Development period: 1 July 2026 - 21 August 2026 -->

# yassineRV — How to run, modify, and deploy this platform

*Your survival guide. Everything step by step, no assumptions.*

---

## 1. The big picture — how Docker does everything

The project is 3 pieces, and Docker runs all of them for you:

| Piece | What it is                          | Where ilives |
|---    |---                                  |---             |
| **db**| PostgreSQL database (all your data) | container, data stored in a Docker volume `pgdata` |
| **app** | Python FastAPI backend **+** the built React frontend, served together on one port | container, built from the `Dockerfile` |
| **backup** | Small container that dumps the database into `./backups/` every 24h | container |

When you run `docker compose up -d --build`, Docker:
1. Reads the **Dockerfile** → builds the frontend (`npm run build`), installs Python packages, and packs everything into one image.
2. Reads **docker-compose.yml** → starts the 3 containers, wires them together (the app finds the DB at hostname `db`), and publishes the app on port **80** of your PC (`APP_PORT` in `.env`).
3. On startup the app container automatically runs the database migrations (`alembic upgrade head`) and creates the admin user if it doesn't exist.

You never install Python, Node, or PostgreSQL on your PC — Docker contains all of it.

---

## 2. I modified some code — how do I see my change?

**This is the only command you need 95% of the time:**

```powershell
cd c:\Users\yassi\projectAntiv ,         note:: u should open ur own path , hda rh dyali ana  
docker compose up -d --build
```

Then open **http://127.0.0.1** and press **Ctrl+F5** (hard refresh, to skip the browser cache).

- Changed frontend (`frontend/src/...`)? → that command rebuilds it.
- Changed backend (`backend/app/...`)? → same command.
- If the build prints a red **error TS...** → you have a TypeScript mistake; read the file/line it names.

**Only if you changed the database structure** (backend/alembic/versions/...): you must reset the DB
(⚠️ deletes ALL data — export your Excel first):

```powershell
docker compose down -v          # stop + delete the database volume
docker compose up -d --build    # start fresh (migrations run automatically)
```

---

## 3. Running WITHOUT Docker (developer mode — optional)

Useful when you want instant reload while coding. You need **Python 3.11+**, **Node 20+**, and a PostgreSQL you can reach (easiest: keep only the db container running: `docker compose up -d db`).

**Terminal 1 — backend:**
```powershell
cd c:\Users\yassi\projectAntiv\backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
# point it at the dockerised db (published only inside compose, so use compose db) —
# simplest: set DATABASE_URL in your shell to your Postgres, then:
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

**Terminal 2 — frontend (hot reload):**
```powershell
cd c:\Users\yassi\projectAntiv\frontend
npm install
npm run dev
```

Open the URL Vite prints (usually **http://localhost:5173**). The dev server already proxies `/api` to the backend on port 8000 (see `frontend/vite.config.ts`). Every file save reloads the page instantly — no rebuild.

> In practice: use dev mode while coding, and `docker compose up -d --build` to "publish" the result.

---

## 4. Saving your work to GitHub

```powershell
cd c:\Users\yassi\projectAntiv
git status                        # see what changed
git add -A                        # stage everything
git commit -m "describe what you changed"
git push origin HEAD              # send to GitHub
```

Your repo: `github.com:Inssaya/ANTIV-COMPANY-PROJECT.git`, branch `main`.

*(Yes — "ANTIV" not "APTIV". Typo from day one, never caught, now baked into
the folder name and both remotes. The company is Aptiv. See the note at the
top of `guidENgineeryassine.md` before you rename anything.)*

---

## 5. Installing the system on ANOTHER computer (from GitHub)

Step by step, on a fresh Windows/Linux machine:

```powershell
# 1. Install Docker Desktop (docker.com) and Git, then restart the PC.

# 2. Get the code
git clone git@github.com:Inssaya/ANTIV-COMPANY-PROJECT.git projectAntiv
cd projectAntiv

# 3. Create your configuration
copy .env.example .env
notepad .env
#    → set strong values for POSTGRES_PASSWORD (twice: also inside DATABASE_URL!),
#      JWT_SECRET, ADMIN_PASSWORD. Keep APP_PORT=80.

# 4. Build and start everything
docker compose up -d --build

# 5. Check the 3 containers are running
docker compose ps

# 6. Open it
#    On that PC:      http://127.0.0.1
#    From phones on the same WiFi:  http://<that-PC's-IP>   (find it with: ipconfig)

# 7. Log in with ADMIN_EMAIL / ADMIN_PASSWORD from your .env,
#    go to Management → Import, upload the Excel workbook. Done.
```

---

## 6. Everyday commands cheat-sheet

| I want to… | Command |
|---|---|
| Start everything | `docker compose up -d` |
| Rebuild after code change | `docker compose up -d --build` |
| See if containers are healthy | `docker compose ps` |
| Read the app's logs (errors!) | `docker compose logs app --tail 50` |
| Stop everything (data kept) | `docker compose down` |
| Full reset (⚠️ deletes the database) | `docker compose down -v` |
| Restore a backup | `gunzip -c backups/<file>.sql.gz \| docker compose exec -T db psql -U maintenance maintenance` |
| Run backend tests | `docker compose exec app pytest` |

**Login trouble?** admin email/password come from `.env` (`ADMIN_EMAIL` / `ADMIN_PASSWORD`) — but only on the FIRST start with an empty database. After that, change passwords from the Users page.

**`http://localhost` hangs but `http://127.0.0.1` works?** Restart Docker Desktop (a known Docker-on-Windows quirk).

**I see an old version of the site?** Ctrl+F5 (hard refresh).
