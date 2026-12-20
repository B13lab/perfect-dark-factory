# Stage 2 — Exposure service

Build and run (from this `stage-2/` directory):

```sh
docker build -t exposure-stage2 .
docker run --rm -e PORT=8080 -p 8080:8080 exposure-stage2
```

Then check readiness:

```sh
curl http://127.0.0.1:8080/health
```

The dashboard for the operations team is served by the service itself at
`http://127.0.0.1:8080/dashboard` (no token needed to load the page; enter the
ops token on the page to read the fleet).

The service listens on `0.0.0.0:${PORT}` (default 8080) and keeps its state in
a SQLite database inside the container, so it survives a container restart,
including one that kills the process without a shutdown chance. No build-time
or run-time network access beyond the base image is needed: the service uses
only the Python standard library, and the dashboard loads nothing from any
other host.
