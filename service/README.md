# Docker deployment on a NUC

The service fetches existing YouTube captions. It accepts a video ID such as the `yt:videoId` from a channel feed and returns timestamped segments. Videos need a caption track in one of the requested languages.

## Deploy beside Docker-based Windmill workers

Run these commands on the NUC with Docker Engine and Compose v2. First, identify the container that executes your Windmill scripts and inspect its networks. Replace `WORKER_CONTAINER` with its name.

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}'
docker inspect --format '{{range $name, $_ := .NetworkSettings.Networks}}{{println $name}}{{end}}' WORKER_CONTAINER
```

Clone the fork and use a user-defined bridge network shared by the workers that will run this job. The following example assumes the network is named `windmill_default`. Set the actual name in the new checkout's `.env` file before starting the service.

```bash
git clone https://github.com/innopreneur/youtube-transcript-api.git
cd youtube-transcript-api
printf '%s\n' 'WINDMILL_NETWORK=windmill_default' > .env
docker compose up -d --build --wait
docker compose ps
```

Compose attaches the API to the existing network and publishes no host port. Containers on that network can call it without credentials. The API container needs outbound HTTPS access to YouTube.

Check service discovery and HTTP from a separate container on the same network.

```bash
docker compose run --rm --no-deps youtube-transcript-api python -c \
  "from urllib.request import urlopen; print(urlopen('http://youtube-transcript-api:8080/health', timeout=5).read().decode())"
```

Expected response is `{"status":"ok"}`. The health check runs locally and makes no requests to YouTube.

## Call it from a Windmill script

Run this TypeScript (Bun) script on a worker attached to that network. Pass a video's 11-character ID from your RSS step. The default language is English. To try several languages in order, repeat the query parameter, for example `?language=en&language=de`.

```typescript
export async function main(video_id: string) {
  const base = "http://youtube-transcript-api:8080";
  const response = await fetch(
    `${base}/transcripts/${encodeURIComponent(video_id)}?language=en`,
    { signal: AbortSignal.timeout(90_000) },
  );
  if (!response.ok) {
    throw new Error(`Transcript HTTP ${response.status}: ${await response.text()}`);
  }
  return await response.json();
}
```

A successful response contains `video_id`, `language`, `language_code`, `is_generated`, and `segments`. Each segment has `text`, `start`, and `duration` in seconds.

| HTTP status | Meaning for the flow |
| --- | --- |
| 400 | Supply a valid video ID and nonempty language code. |
| 403 | YouTube restricts playback or requires an additional token for this video. |
| 404 | The video or requested captions are unavailable. The JSON `error` field identifies the cause. |
| 502 / 503 / 504 | Upstream failure, blocked request, or timeout respectively. Handle these separately from missing captions. |

If Windmill reports a DNS or connection error, run `fetch("http://youtube-transcript-api:8080/health")` from the same worker group. Check its Docker network and any job-level network isolation.

For a Windmill worker running directly on the NUC host or using host networking, build and run the service with a loopback port binding in place of the Compose deployment.

```bash
docker build -t youtube-transcript-api:local .
docker run -d --name youtube-transcript-api --restart unless-stopped \
  -p 127.0.0.1:8080:8080 youtube-transcript-api:local
```

Use `http://127.0.0.1:8080` as the base URL in that worker.
