# Sandbox for agent runs and scoring. No network at run time, no host mounts:
# files go in and out with `docker exec` and tar streams.
FROM python:3.12-slim-bookworm

RUN apt-get update \
 && apt-get install -y --no-install-recommends strace procps \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir markdown-it-py==4.0.0 \
 && useradd --create-home --uid 2001 agent \
 && useradd --create-home --uid 2002 fixture \
 && useradd --create-home --uid 2003 replayer \
 && useradd --create-home --uid 2004 patcher \
 && mkdir -p /work /fixture /patchfx /run/fx /var/trace /checkout \
 && chown agent:agent /work \
 && chmod 0700 /fixture \
 && chmod 0755 /run/fx \
 && chmod 0700 /var/trace

# python3 must be on the plain PATH used for replays.
ENV PATH=/usr/local/bin:/usr/bin:/bin
WORKDIR /work
CMD ["sleep", "infinity"]
