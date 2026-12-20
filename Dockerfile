FROM --platform=$BUILDPLATFORM golang:1.27.5-bookworm@sha256:d545147393d9f53226bb60624f0f53a6173493c9d3eb456ec800e15b9152036e AS build
ARG TARGETOS TARGETARCH
ARG RELEASE=v1
ENV GOTOOLCHAIN=local CGO_ENABLED=0
WORKDIR /src
COPY go.mod ./
COPY cmd ./cmd
RUN --network=none case "$RELEASE" in v1|v2|broken) ;; *) exit 1;; esac && \
    go test ./... && GOOS="$TARGETOS" GOARCH="$TARGETARCH" go build -trimpath -buildvcs=false -ldflags="-s -w -X main.release=$RELEASE" -o /out/platform ./cmd/platform
FROM scratch
COPY --from=build /out/platform /platform
USER 10001:10001
EXPOSE 8080
ENTRYPOINT ["/platform"]
CMD ["gateway"]
