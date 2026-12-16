# Builds a static musl binary on the target platform, as runtimes/watchdog does.
FROM docker.io/library/rust:1.100-alpine AS build
RUN apk add --no-cache musl-dev ca-certificates
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY .nanofaas/ .nanofaas/
COPY src/ src/
RUN RUST_TARGET="$(uname -m)-unknown-linux-musl" && \
    RUSTFLAGS='-C target-feature=+crt-static' cargo --config .nanofaas/config.toml build --locked --offline --release --target "$RUST_TARGET" && \
    cp "target/${RUST_TARGET}/release/one-shot-workload" /out

FROM scratch
# scratch has no CA bundle: HTTPS calls from the handler need one to verify certificates.
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=build /out /app/one-shot-workload
ARG FUNCTION_HANDLER=one-shot-workload
ENV FUNCTION_HANDLER=${FUNCTION_HANDLER}
EXPOSE 8080
USER 65534:65534
ENTRYPOINT ["/app/one-shot-workload"]
