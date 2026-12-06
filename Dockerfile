FROM apache/airflow:2.9.2-python3.11

ARG AIRFLOW_VERSION=2.9.2
ARG PYTHON_VERSION=3.11

USER root

# Java is required by PySpark. default-jre-headless (OpenJDK 17 on Debian bookworm) also
# provides the arch-independent /usr/lib/jvm/default-java symlink used for JAVA_HOME.
RUN apt-get update \
    && apt-get install -y --no-install-recommends default-jre-headless \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

ENV JAVA_HOME=/usr/lib/jvm/default-java
RUN test -x "${JAVA_HOME}/bin/java"

# Per-run handoff files live on a named volume mounted here. Creating the directory in the
# image (owned by the airflow user) makes Docker initialise the volume with the right owner.
RUN mkdir -p /opt/airflow/data && chown airflow:root /opt/airflow/data

COPY --chown=airflow:root scripts/airflow-init.sh /opt/airflow/scripts/airflow-init.sh

USER airflow

COPY --chown=airflow:root requirements.txt /tmp/requirements.txt

# Install with the official constraints file so we don't break Airflow's dependency set.
# The 2.9.2 constraints pin pyspark==3.5.1, but this project must stay on pyspark==3.5.0,
# so that single line is dropped from the constraints before installing.
# apache-airflow is pinned on the command line so pip can never up/downgrade it.
RUN curl -fsSL -o /tmp/constraints.txt \
        "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-${PYTHON_VERSION}.txt" \
    && sed -i '/^pyspark==/d' /tmp/constraints.txt \
    && pip install --no-cache-dir \
        "apache-airflow==${AIRFLOW_VERSION}" \
        -r /tmp/requirements.txt \
        --constraint /tmp/constraints.txt \
    && rm /tmp/constraints.txt /tmp/requirements.txt
