"""Weather ETL: WeatherAPI -> Spark transform -> PostgreSQL + Kafka.

Modules are imported by the DAG file; heavy dependencies (pyspark, confluent_kafka)
are imported lazily inside the task functions to keep DAG parsing fast.
"""
