FROM gcr.io/distroless/java25-debian13:nonroot
WORKDIR /app
COPY build/install/json-transform-lite/lib/ lib/
EXPOSE 8080
ENTRYPOINT ["java", "-cp", "lib/*", "it.unimib.datai.nanofaas.examples.jsontransformlite.JsonTransformLite"]
