FROM apache/airflow:3.4.1-python3.12
RUN pip install --no-cache-dir "apache-airflow==3.4.1" simpy==4.1.2 clickhouse-connect==1.14.0 numpy
COPY backend/ /app/backend/
COPY sites/ /app/sites/
COPY dags/ /opt/airflow/dags/
