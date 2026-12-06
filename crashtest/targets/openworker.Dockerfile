# Linux image for the OpenWorker crash-test targets. From the harnesskit root:
#   docker build -t crashtest-openworker:beta6 -f crashtest/targets/openworker.Dockerfile crashtest/targets
#   docker run --rm -v "$PWD":/hk:ro -v "$PWD/crashtest/results":/out crashtest-openworker:beta6 \
#     python3 crashtest/run.py --target openworker-sdk-never --out /out
FROM node:22-bookworm
RUN mkdir -p /opt/openworker && cd /opt/openworker && npm init -y >/dev/null && npm install @openworkerai/harness-sdk@0.1.0-beta.6 && chown -R node:node /opt/openworker
USER node
ENV OPENWORKER_DIR=/opt/openworker
WORKDIR /hk
