# Hosting OCULA from end to end

This guide covers how the live site is put together, how to run it day to day, and how to rebuild it from nothing.

- [How it fits together](#how-it-fits-together)
- [What is hosted where](#what-is-hosted-where)
- [Settings](#settings)
- [Turn on the private admin page](#turn-on-the-private-admin-page)
- [Publish a new version](#publish-a-new-version)
- [Look after the database](#look-after-the-database)
- [Set everything up from scratch](#set-everything-up-from-scratch)
- [Replace the model](#replace-the-model)
- [Troubleshooting](#troubleshooting)
- [Hosting elsewhere](#hosting-elsewhere)

## How it fits together

```mermaid
flowchart LR
    V[Visitor's browser] -->|photo over HTTPS| A
    O[Owner's browser] -->|/admin + password| A
    subgraph Vercel
        A[FastAPI app<br/>app/server.py] --> M[ONNX model<br/>models/ocula.onnx]
    end
    subgraph Cloudflare
        G[Gateway Worker<br/>database/worker.js] --> D[(D1 database<br/>scans table)]
    end
    A -->|SQL + signed Vercel token| G
    R[GitHub + Git LFS] -->|code and model, at build time| A
```

What happens when someone screens a photo:

1. The browser shrinks files over 2.5 MB, because Vercel accepts at most 4.5 MB per request, and sends the photo to `/api/detect`.
2. The app checks its size, type and quality, then runs the model.
3. The app saves one row to the database: time, condition, confidence, processing time and status. **The photo and its file name are not saved.**
4. The visitor gets the result. If the database is unreachable the visitor still gets a result, but that scan is not recorded.

The app has no database password. Vercel adds a short-lived signed token to every request, and the gateway accepts only tokens issued to this project's production site. Preview deployments, other projects and anonymous callers get `401`.

## What is hosted where

| Part | Platform | Name | Free plan notes |
|---|---|---|---|
| Website and model | [Vercel](https://vercel.com) Hobby | project `ocula-eye-screening`, region `bom1` (Mumbai) | Personal, non-commercial use. Functions are limited to 500 MB; this one is about 470 MB |
| Database gateway | [Cloudflare Workers](https://workers.cloudflare.com) | Worker `ocula-history` | Daily request allowance |
| Scan history | [Cloudflare D1](https://developers.cloudflare.com/d1/) | database `ocula-history` | Daily read and write allowance, limited storage |
| Code and model files | [GitHub](https://github.com/ridhivaishnav/OCULA-Eye-Disease-Detection) | branch `master` | Model files use Git LFS, which has storage and bandwidth quotas |

Plan limits change, so check the [Vercel](https://vercel.com/pricing), [Workers](https://developers.cloudflare.com/workers/platform/pricing/) and [D1](https://developers.cloudflare.com/d1/platform/pricing/) pricing pages.

Live site: <https://ocula-eye-screening.vercel.app>

## Settings

Set these in Vercel under **Project > Settings > Environment Variables**, for **Production**. Changes apply from the next deployment.

| Variable | On the live site | Purpose |
|---|---|---|
| `OCULA_HISTORY_URL` | set | Address of the gateway, without a trailing slash. Not a secret. Without it, history falls back to a temporary file |
| `OCULA_ADMIN_PASSWORD` | **set this yourself** | Password for `/admin`, at least 10 characters. The page does not exist until it is set |
| `OCULA_SECRET_KEY` | optional | Signs admin sessions. If unset, a key is derived from the admin password |

These work everywhere and have sensible defaults:

| Variable | Default | Purpose |
|---|---|---|
| `OCULA_STORE_UPLOAD_DETAILS` | `1`, or `0` on Vercel | `1` keeps file names and thumbnails in the history |
| `OCULA_MAX_BODY_MB` | `15` | Largest request. Vercel itself stops at 4.5 MB |
| `OCULA_REQUESTS_PER_MINUTE` | `30` | Screening and PDF requests per visitor |
| `OCULA_ALLOWED_ORIGINS` | none | Comma-separated list of other sites allowed to call the API |
| `OCULA_DB_PATH` | `data/ocula_scans.db`, or `/tmp` on Vercel | Local SQLite file, used without `OCULA_HISTORY_URL` |
| `OCULA_DEMO_DATA` | `0` | `1` fills an empty local database with made-up scans |
| `OCULA_THREADS` | `0` (automatic) | Processor threads used by the model |
| `PORT` | `8501` | Port used by the local launchers |

## Turn on the private admin page

The public site has no link to or mention of the admin page. It lives at `/admin`, is hidden from search engines, and returns "not found" until a password is set.

1. Open the project in Vercel, then **Settings > Environment Variables**.
2. Add `OCULA_ADMIN_PASSWORD` for **Production**. Use a long, unique password from a password manager and mark it **Sensitive**.
3. Redeploy: **Deployments**, then the menu on the latest one, then **Redeploy**.
4. Open `https://<your-site>/admin` and sign in as `admin`.

This repository is public, so assume people can learn that `/admin` exists. **The password is what keeps them out**, so choose a strong one and do not share it. After 5 wrong attempts in a minute an address has to wait. Sessions last 8 hours.

To change the password, edit the variable and redeploy. Every open session ends. To switch admin off, delete the variable and redeploy.

## Publish a new version

### 1. Test and push

```bash
python -m pytest
node --test database/worker.test.mjs
git add -A
git commit -m "Describe the change"
git push origin master
```

### 2. Deploy

**Pushing alone does not update the live site.** The Vercel account does not have write access to the GitHub repository, so the two are not linked. Ask Vercel to build the latest `master`:

```bash
npx vercel login
npx vercel api /v13/deployments -X POST --scope <vercel-team-slug> --input scripts/vercel_deploy.json
```

The **Redeploy** button in the dashboard rebuilds the *same* commit. Use it after changing settings, not to publish new code.

**To deploy automatically on every push**, the repository owner can add the Vercel account's GitHub user as a collaborator with write access and install the [Vercel GitHub app](https://github.com/apps/vercel). Then connect the repository under **Settings > Git**.

### 3. Check it

```bash
curl https://ocula-eye-screening.vercel.app/api/health
curl -X POST "https://ocula-eye-screening.vercel.app/api/detect?sample_name=cataract_sample.jpg"
```

The first request after a quiet period is slower while the model loads. If a release is bad, use **Deployments > Instant Rollback** in Vercel.

## Look after the database

Sign in once with `npx wrangler login`, using the Cloudflare account that owns the database. You can also browse the data in the Cloudflare dashboard under **Storage & databases > D1**.

```bash
# Latest scans
npx wrangler d1 execute ocula-history --remote --command "SELECT id, timestamp, disease, confidence FROM scans ORDER BY id DESC LIMIT 20"

# Scans per condition
npx wrangler d1 execute ocula-history --remote --command "SELECT disease, COUNT(*) AS scans FROM scans GROUP BY disease"

# Back up to a file (do not commit it)
npx wrangler d1 export ocula-history --remote --output backup.sql

# See how far back the database can be restored
npx wrangler d1 time-travel info ocula-history

# Live gateway logs
npx wrangler tail ocula-history
```

This permanently removes scans recorded before a date, so back up first:

```bash
npx wrangler d1 execute ocula-history --remote --command "DELETE FROM scans WHERE timestamp < '2027-01-01'"
```

Times are stored in UTC. The admin page shows them in your browser's time zone.

## Set everything up from scratch

You need Python 3.12 or newer, Node.js 22 or newer, Git with Git LFS, and free Vercel, Cloudflare and GitHub accounts.

### 1. Get the code

```bash
git lfs install
git clone https://github.com/ridhivaishnav/OCULA-Eye-Disease-Detection.git
cd OCULA-Eye-Disease-Detection
```

If you use your own copy of the repository, change `REPOSITORY` in `scripts/fetch_model.py` and `org`/`repo` in `scripts/vercel_deploy.json`.

### 2. Create the database

```bash
cd database
npx wrangler login
npx wrangler d1 create ocula-history --location apac
```

In `database/wrangler.jsonc`, fill in:

- `database_id`: printed by the last command
- `VERCEL_TEAM`: your team slug, the first part of your dashboard address (`vercel.com/<team-slug>`)
- `VERCEL_PROJECT`: the name you will give the Vercel project

Create the table and publish the gateway:

```bash
npx wrangler d1 execute ocula-history --remote --file schema.sql
npx wrangler deploy
cd ..
```

Note the address it prints, such as `https://ocula-history.<your-subdomain>.workers.dev`. Opening it shows `{"error":"Not found"}`, which is expected.

### 3. Create the website

1. In Vercel, choose **Add New > Project** and import the GitHub repository. The name must match `VERCEL_PROJECT`. Keep the detected FastAPI settings; `vercel.json` supplies the rest.
2. Under **Environment Variables**, add `OCULA_HISTORY_URL` (the gateway address) and `OCULA_ADMIN_PASSWORD`.
3. Choose **Deploy**.
4. Under **Settings > Functions**, pick the region nearest your visitors, then redeploy.

If you cannot import the repository because it belongs to someone else, create an empty project and deploy it with the command in [Publish a new version](#2-deploy).

### 4. Check it

Screen a sample image, then sign in at `/admin`. The scan should be at the top of the history.

### What the build does

`vercel.json` runs `scripts/fetch_model.py`, because Vercel's copy of the code contains only a small Git LFS pointer instead of the model. The script downloads the real file from GitHub and checks its SHA-256. Python packages come from `requirements.txt`, and the Python version from `.python-version`.

## Replace the model

```bash
pip install -r requirements-dev.txt
python scripts/evaluate_model.py     # needs the test dataset
python scripts/export_onnx.py        # models/best.pt -> models/ocula.onnx
python -m pytest
```

Commit both files in `models/`, push and deploy. The export keeps the same weights as `best.pt`. In a comparison on 41 sample images and altered copies, both picked the same condition every time, with confidence within 0.2 percentage points.

## Troubleshooting

| Problem | Likely cause and fix |
|---|---|
| `/admin` says "Not Found" | `OCULA_ADMIN_PASSWORD` is missing or shorter than 10 characters, or the site was not redeployed after adding it |
| Admin shows "Error retrieving admin statistics" | The gateway refused or failed. Check `OCULA_HISTORY_URL`, then run `npx wrangler tail ocula-history` |
| Scans work but are not in the history | Same as above. The Vercel logs show `Could not save the scan` |
| Gateway always answers `401` | `VERCEL_TEAM` or `VERCEL_PROJECT` in the Worker does not match, the project was renamed, or it is a preview deployment. Check that OIDC uses the **Team** issuer in the Vercel project's settings |
| Build fails with a checksum or download error | `ocula.onnx` was not pushed through Git LFS (`git lfs ls-files` should list it), or the repository is private or over its LFS bandwidth |
| Build says the function is too large | A dependency grew. Keep PyTorch and Ultralytics out of `requirements.txt` |
| "Model unavailable" on the page | See the Vercel runtime logs. Locally, run `git lfs pull` |
| "Too many requests" | The per-visitor limit. Wait a minute or raise `OCULA_REQUESTS_PER_MINUTE` |

## Hosting elsewhere

The app is a normal Python web server. On any machine with about 1 GB of free memory:

```bash
pip install -r requirements.txt
uvicorn app.server:app --host 127.0.0.1 --port 8501
```

Put it behind an HTTPS proxy and run a single process. History is then saved in `data/ocula_scans.db`, so keep that folder on a permanent disk and leave `OCULA_HISTORY_URL` unset: the Cloudflare gateway only accepts Vercel.
