# Static glibc avoids allocator contention observed under concurrent QR workloads.
FROM docker.io/library/rust:1.100-slim-trixie AS build
WORKDIR /src
COPY Cargo.toml Cargo.lock ./
COPY .nanofaas/ .nanofaas/
COPY src/ src/
RUN RUST_TARGET="$(uname -m)-unknown-linux-gnu" && \
    RUSTFLAGS='-C target-feature=+crt-static' cargo --config .nanofaas/config.toml build --locked --offline --release --target "$RUST_TARGET" && \
    cp "target/${RUST_TARGET}/release/qr-code" /out && \
    readelf -d /out > /dynamic.txt && ! grep -q NEEDED /dynamic.txt

FROM scratch
# scratch has no CA bundle: HTTPS calls from the handler need one to verify certificates.
COPY --from=build /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/
COPY --from=build /out /app/qr-code
EXPOSE 8080
USER 65534:65534
ENTRYPOINT ["/app/qr-code"]
