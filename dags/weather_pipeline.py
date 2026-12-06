"""Weather ETL DAG: WeatherAPI -> Spark -> PostgreSQL || Kafka."""
import os
from datetime import datetime, timedelta

from airflow import DAG
from airflow.operators.python import PythonOperator

# dags/ is on sys.path for Airflow, so the package imports directly (no sys.path hack).
from weather_etl.extract import extract_weather_data
from weather_etl.kafka_publish import publish_to_kafka
from weather_etl.load import load_to_db
from weather_etl.transform import spark_transform

# WeatherAPI refreshes "current" data about every 15 minutes; running more often only
# produces duplicates (which are ignored downstream).
SCHEDULE = os.getenv("WEATHER_SCHEDULE") or "*/15 * * * *"

default_args = {
    "owner": "weather-etl",
    "retries": 2,
    "retry_delay": timedelta(minutes=1),
    "retry_exponential_backoff": True,
    "max_retry_delay": timedelta(minutes=5),
    "execution_timeout": timedelta(minutes=5),
}

with DAG(
    dag_id="weather_etl_pipeline",
    description="WeatherAPI -> Spark clean -> PostgreSQL + Kafka",
    default_args=default_args,
    schedule=SCHEDULE,
    start_date=datetime(2024, 1, 1),
    catchup=False,
    max_active_runs=1,  # runs share the publish ledger; never overlap them
    dagrun_timeout=timedelta(minutes=30),
    tags=["etl", "weather", "spark", "kafka"],
) as dag:

    extract_task = PythonOperator(
        task_id="extract_weather",
        python_callable=extract_weather_data,
        execution_timeout=timedelta(minutes=3),
    )

    transform_task = PythonOperator(
        task_id="transform_weather",
        python_callable=spark_transform,
        # Path handed over via the upstream task's XCom return value.
        op_kwargs={"raw_path": "{{ ti.xcom_pull(task_ids='extract_weather') }}"},
        execution_timeout=timedelta(minutes=10),  # JVM start-up + Spark job
    )

    cleaned_path = "{{ ti.xcom_pull(task_ids='transform_weather') }}"

    load_task = PythonOperator(
        task_id="load_to_postgres",
        python_callable=load_to_db,
        op_kwargs={"cleaned_path": cleaned_path},
    )

    publish_task = PythonOperator(
        task_id="publish_to_kafka",
        python_callable=publish_to_kafka,
        op_kwargs={
            "cleaned_path": cleaned_path,
            "run_id": "{{ run_id }}",
            "run_started_at": "{{ dag_run.start_date.isoformat() }}",
        },
    )

    extract_task >> transform_task >> [load_task, publish_task]
