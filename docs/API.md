# OCULA API Reference

Served by `app/server.py`, by default at `http://localhost:8501`. The live site is `https://ocula-eye-detection.vercel.app`. FastAPI also generates interactive docs at [`/docs`](http://localhost:8501/docs), which leave out the admin endpoints.

> The admin statistics, history and delete endpoints require an [admin token](#admin-endpoints). All other endpoints are public. See [Security notes](#security-notes).

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | Public website |
| `GET` | `/admin` | Private admin page. `404` until a password is set |
| `GET` | `/api/health` | Server and model status |
| `GET` | `/api/samples` | List the 5 built-in sample images |
| `GET` | `/api/sample/{filename}` | Fetch a sample image |
| `GET`, `POST` | `/api/detect` | Screen an image and record the scan |
| `POST` | `/api/download_pdf` | Generate a PDF report |
| `GET` | `/api/diseases` | Condition descriptions, symptoms and management |
| `POST` | `/api/admin/login` | Sign in and get an admin token |
| `POST` | `/api/admin/logout` | End the current admin session |
| `GET` | `/api/admin/stats` | Dashboard statistics |
| `GET` | `/api/admin/scans` | Scan history |
| `DELETE` | `/api/admin/scans/{scan_id}` | Permanently delete a scan record |

## `GET /api/health`

The model loads in the background after startup. Until then, `status` is `"initializing"` and `model_loaded` is `false`.

```json
{
  "status": "ready",
  "model_loaded": true,
  "classes": ["Cataract", "Conjunctivitis", "Eyelid", "Normal", "Uveitis"]
}
```

## `/api/detect`

Provide the image in one of three ways:

| Input | How |
|---|---|
| File upload | `POST` `multipart/form-data` with a `file` field |
| Base64 | `POST` JSON with `image` (data URL prefix optional) and optional `filename` |
| Built-in sample | `sample_name` query parameter, or `sample_name` in a JSON body |

```bash
curl -F "file=@eye.jpg" http://localhost:8501/api/detect
curl "http://localhost:8501/api/detect?sample_name=cataract_sample.jpg"
```

Every completed request is saved to the scan history, including samples and rejected images.

### Response fields

| Field | Meaning |
|---|---|
| `diagnosis_status` | `detected`, `inconclusive` or `non_ocular` |
| `scan_id` | ID of the saved record, or `null` if it could not be saved |
| `detected_class` | A class from `/api/health`, `Inconclusive` or `Non-Ocular` |
| `confidence` | Percentage from 0 to 100. See [Confidence values](#confidence-values) |
| `detections`, `top_detection` | Boxes as `[x1, y1, x2, y2]` pixels. `confidence` is 0 to 1 here |
| `total_detections`, `counts` | Number of detections, in total and per class. `counts` is omitted for rejected images |
| `annotated_image` | JPEG data URL |
| `latency_ms` | Processing time, reported as at least 12 |
| `clinical_summary`, `recommendations` | Text for the result |
| `workflow_case`, `enhancement_actions` | Quality case (`A`, `B` or `C`) and steps applied. Omitted for `non_ocular` |

### Confidence values

For samples and uploads alike, the class, `confidence` and box come directly from the model's highest-scoring detection. The model runs on the enhanced image when `workflow_case` is `B`. Detections below 25% are ignored, and if none remain the result is `Inconclusive` with a confidence of 0.

The score is not a calibrated probability of disease.

### Errors

| Status | Cause |
|---|---|
| `400` | No image supplied, or the image or JSON could not be read |
| `404` | Unknown sample name |
| `413` | Upload is too large |
| `429` | Too many requests |
| `503` | Model is not available |

## `POST /api/download_pdf`

Returns `application/pdf`. All JSON fields are optional: `scan_id`, `disease`, `confidence` (0 to 100), `summary`, `recommendations` (array), `timestamp` and `image_b64`. Without `image_b64`, the report shows a blank placeholder image.

The report prints the values sent in the request. They are not checked against the saved scan.

## Admin endpoints

Set a password first with `python scripts/set_admin_password.py` or the `OCULA_ADMIN_PASSWORD` environment variable. Then sign in and send the token with each request:

```http
POST /api/admin/login
Content-Type: application/json

{"username": "admin", "password": "<your password>"}
```

```http
GET /api/admin/stats
Authorization: Bearer <token>
```

Tokens last 8 hours. They also end on logout or password change, and on restart unless `OCULA_SECRET_KEY` or `OCULA_ADMIN_PASSWORD` is set. A missing or invalid token returns `401`.

- `POST /api/admin/login` returns `401` for wrong credentials, `429` after 5 failed attempts within a minute from one address, and `404` if no password is set.
- `GET /api/admin/stats` returns totals, today's scans, average confidence, high-risk count (Cataract and Uveitis), counts per class and the 10 latest scans.
- `GET /api/admin/scans` accepts `q` (matches filename or condition) and `limit` (default 100, up to 1000).
- `DELETE /api/admin/scans/{scan_id}` returns `404` if the record does not exist.

## Security notes

- Passwords are stored as salted scrypt hashes. Old `admin123` accounts are removed on startup.
- Requests over the size limit get `413`, and clients that send too many get `429`. These counters are kept in memory for each server instance, so they are a basic safeguard and not full abuse protection.
- The hosted database accepts requests only from this project's production site, verified with a token that Vercel signs. No database password exists. See [DEPLOYMENT.md](DEPLOYMENT.md#how-it-fits-together).
- The admin page is unlinked and kept out of search engines, but its address is in this public repository. A strong password is what protects it.
- Logging out ends a session on the instance that handles the request. Changing the password or `OCULA_SECRET_KEY` ends every session.
- Other websites cannot call the API unless listed in `OCULA_ALLOWED_ORIGINS`.
- Vercel serves the app over HTTPS. When running it yourself, put it behind an HTTPS proxy before exposing it.
- The local launchers listen on `0.0.0.0`, so other devices on the network may be able to connect. Use `--host 127.0.0.1` with Uvicorn to keep it local.
- Local scan records contain filenames and thumbnails in an unencrypted database. Do not use real patient data.
