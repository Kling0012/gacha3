# AX のワーカー・検証の入れ物（依存を焼き込む）。AX の runner agent-cli-codex-gacha3 と verify-gacha3 が使う。
#   docker build -f ax/worker.Dockerfile --build-arg BASE=ax/agent-cli-codex:<AX_TAG> -t ax/agent-cli-codex-gacha3:<AX_TAG> .
#   docker build -f ax/worker.Dockerfile --build-arg BASE=ax/verify-node:<AX_TAG>      -t ax/verify-gacha3:<AX_TAG> .
# backend は Python 3.11（3.13 では asyncpg 0.29 を作れない）。frontend の node_modules は /opt/gacha3-node に置く。
ARG BASE
FROM ${BASE}
USER root
ENV UV_PYTHON_INSTALL_DIR=/opt/uv-python
COPY backend/requirements.txt /tmp/gacha3-requirements.txt
RUN uv venv -q --python 3.11 /opt/gacha3-venv \
 && uv pip install -q --python /opt/gacha3-venv/bin/python -r /tmp/gacha3-requirements.txt \
 && rm /tmp/gacha3-requirements.txt
COPY frontend/package.json frontend/package-lock.json /opt/gacha3-node/
RUN cd /opt/gacha3-node && npm ci --no-audit --no-fund --loglevel=error && chmod -R a+rX /opt
ENV PATH=/opt/gacha3-venv/bin:$PATH NODE_PATH=/opt/gacha3-node/node_modules
# Codex はコマンドを bash -lc（ログインシェル）で動かし、/etc/profile が PATH を作り直すので、ENV だけでは見えない
RUN printf 'export PATH=/opt/gacha3-venv/bin:$PATH\nexport NODE_PATH=/opt/gacha3-node/node_modules\n' > /etc/profile.d/gacha3.sh \
 && ln -sf /opt/gacha3-venv/bin/python /usr/local/bin/python \
 && ln -sf /opt/gacha3-venv/bin/pytest /usr/local/bin/pytest
WORKDIR /work
