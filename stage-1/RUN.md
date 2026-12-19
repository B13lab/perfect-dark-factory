# Stage 1 — Exposure service

Build and run (from this `stage-1/` directory):

```sh
docker build -t exposure-stage1 .
docker run --rm -e PORT=8080 -p 8080:8080 exposure-stage1
```

Then check readiness:

```sh
curl http://127.0.0.1:8080/health
```

The service listens on `0.0.0.0:${PORT}` (default 8080) and keeps its state in
a SQLite database inside the container, so it survives a container restart,
including one that kills the process without a shutdown chance. No build-time
or run-time network access beyond the base image is needed: the service uses
only the Python standard library.
