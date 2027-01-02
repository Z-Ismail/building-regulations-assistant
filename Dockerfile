# One release: the app with its search models, and a read-only database with the index inside.
# They are built together, so the page can never search an index made by different code.
#
#   docker build --target app      -t regs-app .
#   docker build --target database -t regs-database .

ARG PYTHON=python:3.13-slim-trixie
ARG POSTGRES=pgvector/pgvector:pg17-trixie

FROM ${PYTHON} AS python
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.lock ./
RUN pip install --require-hashes --only-binary :all: -r requirements.lock
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-deps .

# The guides, the passages cut from them, a small picture of every page, and the two search models.
FROM python AS data
RUN regs fetch && regs passages && regs wall && regs models

# Load the passages into Postgres, then keep the files it wrote.
FROM ${POSTGRES} AS index
COPY --from=python /usr/local /usr/local
COPY --from=data --chown=postgres /app/data /app/data
WORKDIR /app
RUN ldconfig && install -d -o postgres -g postgres -m 700 /index
USER postgres
ENV PATH=/usr/lib/postgresql/17/bin:$PATH DATABASE_URL=postgresql://postgres@localhost/regs
RUN initdb --pgdata /index --auth trust --encoding UTF8 --locale C.UTF-8 \
 && pg_ctl start --pgdata /index --wait \
 && createdb regs \
 && regs load \
 && psql regs --command "CREATE ROLE reader LOGIN; GRANT SELECT ON passages, words TO reader" \
 && psql regs --command "VACUUM (FREEZE, ANALYZE)" \
 && pg_ctl stop --pgdata /index --mode fast --wait

FROM ${POSTGRES} AS database
# gosu isn't used here, and carries an old library with a known hole.
RUN rm /usr/local/bin/gosu && install -d -o postgres -g postgres -m 700 /index
COPY --from=index --chown=postgres /index /index
USER postgres
EXPOSE 5432
# Only the app beside it can connect, as a reader. Nothing it holds is secret: the guides are public.
ENTRYPOINT ["postgres", "-D", "/index", "-c", "listen_addresses=localhost", \
  "-c", "default_transaction_read_only=on", "-c", "shared_buffers=64MB", "-c", "max_connections=20"]

FROM python AS app
COPY --from=data /app/data/pdf ./data/pdf
COPY --from=data /app/data/wall.webp ./data/wall.webp
COPY --from=data /app/data/models ./data/models
RUN useradd --system --no-create-home regs
USER regs
ENV DATABASE_URL=postgresql://reader@localhost/regs REGS_OFFLINE=1 REGS_THREADS=1
EXPOSE 8000
ENTRYPOINT ["regs", "serve", "--public"]
CMD ["localhost"]
