# Start here

Plain steps to run Cosmos. No background knowledge needed.

---

## Run it with Docker

**1. Open Docker Desktop and wait for it to say "running".**

Nothing below works until it does.

**2. Open Terminal and go to the project folder.**

```bash
cd /Volumes/External/Projects/Cosmos/cosmos
```

**3. Start it.**

```bash
docker compose up -d
```

The first time, add `--build` to the end. That takes about 7 minutes. After
that, leave `--build` off and it starts in under a minute.

**4. Open the app.**

http://localhost:7011

**5. Log in.**

Username: `admin`

The password is the one you already set. If you have never set one, see
"I don't know the password" below.

---

## Everyday commands

Run all of these from the project folder.

| What you want | Command |
|---|---|
| Start it | `docker compose up -d` |
| Stop it | `docker compose stop` |
| Restart it | `docker compose restart cosmos` |
| See if it's running | `docker compose ps` |
| Watch the logs | `docker compose logs -f cosmos` |
| Start after changing code | `docker compose up -d --build` |

Only run one of these at a time. Two at once fight each other and you get
"container name is already in use" errors.

---

## I don't know the password

Set a new one:

```bash
docker compose exec --user 1000:1000 cosmos ./scripts/cosmos auth set-password admin
```

It asks twice. Nothing appears as you type — that is normal.

Then restart, or the app keeps using the old password:

```bash
docker compose restart cosmos
```

---

## Things that will confuse you

**The app is on port 7011, not 7000.** Some of the older documentation in
this project says 7000. That is wrong. 7000 is the number used *inside* the
container; 7011 is the one your browser needs.

**No password appears in the logs.** The app only invents a password when it
has no accounts yet. You already have an account, so it skips that and prints
"auth.json already exists" instead. This is normal and not an error.

**There is no model to chat with yet.** After logging in, go to Settings →
Services and add one — either an API key, or a local Ollama running on your
Mac at `http://host.docker.internal:11434/v1`. Until you do, chat will not
reply.

**Don't run the Docker version and `./start-macos.sh` at the same time.**
They share the same files and will corrupt each other. Pick one.

**A warning about `COSMOS_TTS_CACHE_MAX_BYTES` appears every time.** Harmless.
It is a missing default in the config file, not a problem with your setup.

---

## If something breaks

**"Cannot connect to the Docker daemon"** — Docker Desktop is not running.
Open it and wait.

**"port is already allocated"** — something else on your Mac is using that
port. Find out what:

```bash
lsof -nP -iTCP:8080 -sTCP:LISTEN
```

**"container name is already in use"** — a previous run left containers
behind. Clear them and start fresh. This keeps your data:

```bash
docker compose down
docker compose up -d
```

Never add `-v` to that `down` command. `-v` deletes your saved searches and
document index. Your login and your documents survive either way, but there
is no reason to risk it.

**Nothing loads at all** — check the containers are actually up:

```bash
docker compose ps
```

All four should say `running`.
