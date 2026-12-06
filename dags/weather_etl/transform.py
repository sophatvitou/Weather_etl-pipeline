"""Transform: clean and validate the raw weather records with Spark (local mode)."""
import logging
import os

from weather_etl.storage import CLEANED_FILENAME, write_json

log = logging.getLogger(__name__)

# Output columns, in the same order as the weather_data table.
OUTPUT_COLUMNS = [
    "city", "country", "temperature", "feels_like", "humidity", "pressure",
    "weather_condition", "wind_speed", "wind_direction", "uv_index",
    "fetched_at", "fetched_at_utc",
]


def _raw_schema():
    # Explicit schema: no inference pass over the data, and stable types even if
    # WeatherAPI returns e.g. "30" instead of "30.0" for a temperature.
    from pyspark.sql.types import (
        DoubleType, IntegerType, LongType, StringType, StructField, StructType,
    )

    return StructType([
        StructField("city", StringType(), True),
        StructField("country", StringType(), True),
        StructField("temperature", DoubleType(), True),
        StructField("feels_like", DoubleType(), True),
        StructField("humidity", IntegerType(), True),
        StructField("pressure", DoubleType(), True),
        StructField("weather_condition", StringType(), True),
        StructField("wind_speed", DoubleType(), True),
        StructField("wind_direction", StringType(), True),
        StructField("uv_index", DoubleType(), True),
        StructField("fetched_at", StringType(), True),
        StructField("fetched_at_epoch", LongType(), True),
    ])


def spark_transform(raw_path: str) -> str:
    """Read raw JSON from `raw_path`, write cleaned JSON next to it and return its path (XCom)."""
    # pyspark is imported here, not at module level: the scheduler re-parses DAG files
    # constantly and importing pyspark there would slow every parse.
    from pyspark.sql import SparkSession
    from pyspark.sql import functions as F

    if not raw_path or not os.path.exists(raw_path):
        raise FileNotFoundError(f"Raw weather file not found: {raw_path!r}")
    out_path = os.path.join(os.path.dirname(raw_path), CLEANED_FILENAME)

    spark = (
        SparkSession.builder
        .appName("WeatherTransform")
        .master("local[*]")
        .config("spark.driver.memory", os.getenv("SPARK_DRIVER_MEMORY", "1g"))
        .config("spark.executor.memory", os.getenv("SPARK_EXECUTOR_MEMORY", "1g"))
        # UTC session time zone so epoch -> timestamp conversions don't depend on the container TZ.
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")

    try:
        raw = spark.read.schema(_raw_schema()).option("multiline", "true").json(raw_path)
        raw_count = raw.count()

        df = (
            raw.dropna(subset=["city", "temperature", "humidity", "wind_speed", "fetched_at", "fetched_at_epoch"])
            .withColumn("weather_condition",
                        F.trim(F.lower(F.regexp_replace("weather_condition", "[^a-zA-Z ]", ""))))
            .withColumn("wind_direction", F.lower("wind_direction"))
            .withColumn("temperature", F.round("temperature", 2))
            .withColumn("feels_like", F.round("feels_like", 2))
            .withColumn("wind_speed", F.round("wind_speed", 2))
            .withColumn("uv_index", F.round("uv_index", 1))
            # "2024-01-01 12:45" (city local time) -> ISO string Postgres reads as TIMESTAMP.
            .withColumn("fetched_at",
                        F.date_format(F.to_timestamp("fetched_at", "yyyy-MM-dd HH:mm"), "yyyy-MM-dd'T'HH:mm:ss"))
            # Unambiguous UTC instant from the epoch, used for the uniqueness key.
            .withColumn("fetched_at_utc", F.from_unixtime("fetched_at_epoch", "yyyy-MM-dd'T'HH:mm:ss'Z'"))
            .filter(F.col("fetched_at").isNotNull())
            .filter(F.col("temperature").between(-50, 60))
            .filter(F.col("humidity").between(0, 100))
            .filter(F.col("wind_speed") >= 0)
            .dropDuplicates(["city", "fetched_at_utc"])
            .select(*OUTPUT_COLUMNS)
        )

        # The dataset is a handful of rows, so collecting to the driver is fine and gives
        # us a single plain JSON file instead of Spark's part-file directory layout.
        rows = [row.asDict() for row in df.collect()]
        log.info("Cleaned %d of %d raw row(s); dropped %d", len(rows), raw_count, raw_count - len(rows))
        df.show(truncate=False)

        write_json(out_path, rows)
        log.info("Saved cleaned data to %s", out_path)
        return out_path
    finally:
        spark.stop()
