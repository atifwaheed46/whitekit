FROM python:3.12-slim-bookworm
WORKDIR /app
COPY pyproject.toml README.md ./
COPY whitekit ./whitekit
RUN pip install --no-cache-dir . && install -d -o 10001 -g 10001 -m 0700 /state
USER 10001:10001
ENV WHITEKIT_HOME=/state
ENTRYPOINT ["whitekit"]
CMD ["--help"]
