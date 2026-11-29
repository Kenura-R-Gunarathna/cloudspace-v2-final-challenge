# syntax=docker/dockerfile:1
# Maven's ~/.m2 is a shared build cache (BuildKit / Podman): all 8 services reuse
# one dependency download, and an interrupted build loses nothing. sharing=locked
# serialises Maven steps so parallel builds never corrupt the shared repository.

# ---- 1. Build the fat jar ----------------------------------------------------
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
RUN --mount=type=cache,id=erp-maven-repo,target=/root/.m2,sharing=locked mvn -q -B dependency:go-offline
COPY src ./src
RUN --mount=type=cache,id=erp-maven-repo,target=/root/.m2,sharing=locked mvn -q -B package -DskipTests

# ---- 2. Unpack it into layers -------------------------------------------------
# An unpacked jar starts faster than nested jars, and the ~60 MB of
# dependencies become their own image layer, so a code change only re-ships
# the small "application" layer to the registry.
FROM eclipse-temurin:21-jre-alpine AS extract
WORKDIR /x
COPY --from=build /build/target/procurement-service.jar application.jar
RUN java -Djarmode=tools -jar application.jar extract --layers --destination extracted

# ---- 3. Runtime image -----------------------------------------------------------
FROM eclipse-temurin:21-jre-alpine
RUN addgroup -S app && adduser -S app -G app
WORKDIR /app
COPY --from=extract /x/extracted/dependencies/ ./
COPY --from=extract /x/extracted/spring-boot-loader/ ./
COPY --from=extract /x/extracted/snapshot-dependencies/ ./
COPY --from=extract /x/extracted/application/ ./

# Class Data Sharing (CDS) training run: start the app once at build time,
# stop right after the Spring context is created, and save every loaded class
# into application.jsa. Each real start then maps that archive instead of
# re-loading and verifying thousands of classes - a large cut in startup CPU.
# Placeholder JWT_SECRET/DB_PASSWORD only satisfy ${...} resolution for this
# build-time run (no connection is opened); real values come from Key Vault /
# .env at runtime and override nothing here. The run must not need Postgres/Kafka, so it disables Flyway, schema
# validation, JDBC metadata lookups and Kafka topic creation. If it ever
# fails the image still works, just without the speed-up.
RUN java -XX:+UseSerialGC -XX:ArchiveClassesAtExit=application.jsa -DJWT_SECRET=cds-build-placeholder-not-a-runtime-secret-000000 -DDB_PASSWORD=cds-build-placeholder         -Dspring.context.exit=onRefresh         -Dspring.flyway.enabled=false         -Dspring.jpa.hibernate.ddl-auto=none         -Dspring.jpa.properties.hibernate.boot.allow_jdbc_metadata_access=false         -Dspring.jpa.database-platform=org.hibernate.dialect.PostgreSQLDialect         -Dspring.kafka.admin.auto-create=false         -jar application.jar     || echo "WARNING: CDS training run failed - image works, but starts slower"

# OpenTelemetry Java agent (zero-code traces/metrics/logs over OTLP). Attached only
# when OTEL_ENABLED=true: locally it exports to the otel-lgtm container, in Azure
# to the Container Apps managed OpenTelemetry agent -> Application Insights.
ADD --chmod=644 https://github.com/open-telemetry/opentelemetry-java-instrumentation/releases/download/v2.10.0/opentelemetry-javaagent.jar /otel/opentelemetry-javaagent.jar

USER app
EXPOSE 8086
# UseSerialGC: on 0.5 vCPU / 1 GiB replicas it has the smallest footprint and
# pauses stay short on small heaps (also used in the CDS training run so the
# archive matches). MaxRAMPercentage=75: heap = 75% of the container memory limit.
# ExitOnOutOfMemoryError: crash fast and let the platform (Container Apps) restart
# the replica instead of limping along in a half-broken state.
# exec keeps java as PID 1 so SIGTERM triggers Spring's graceful shutdown.
ENTRYPOINT ["/bin/sh", "-c", "AGENT=; [ \"$OTEL_ENABLED\" = true ] && AGENT=-javaagent:/otel/opentelemetry-javaagent.jar; exec java $AGENT -XX:SharedArchiveFile=application.jsa -Xlog:cds=off -Xlog:cds+dynamic=off -XX:+UseSerialGC -XX:MaxRAMPercentage=75 -XX:+ExitOnOutOfMemoryError -jar application.jar"]
