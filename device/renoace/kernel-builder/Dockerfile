FROM ubuntu:24.04@sha256:2198e4c65076e9cb0b3d695219df667c0e3b0072da64ca3c2648aca17dcecaf5

ENV DEBIAN_FRONTEND=noninteractive GIT_TERMINAL_PROMPT=0
RUN apt-get update && apt-get install -y --no-install-recommends python3 ca-certificates

# Build context contains only the pinned UniXNU scripts/linux tree and its provenance.
COPY linux/ /opt/unixnu-source/scripts/linux/
COPY source-pin.json /opt/unixnu-source/source-pin.json
RUN python3 /opt/unixnu-source/scripts/linux/setup-toolchain.py /opt/unixnu-linux --jobs 2

RUN apt-get update && apt-get install -y --no-install-recommends ruby

ENV UNIXNU_TOOLCHAIN=/opt/unixnu-linux
ENV XNU_TOOLCHAIN_BIN="/opt/unixnu-linux/CommandLineTools/usr/bin /opt/unixnu-linux/XcodeDefault.xctoolchain/usr/bin"
ENV CROSS_CLANG=/opt/unixnu-linux/llvm/bin/clang
ENV DARWIN_TRIPLE=arm64-apple-macos13.5
ENV CROSS_EXTRA_FLAGS=-D__ARM_ARCH_8_2__=1
ENV PATH="/opt/unixnu-linux/CommandLineTools/usr/bin:/opt/unixnu-linux/XcodeDefault.xctoolchain/usr/bin:/opt/unixnu-linux/bin:${PATH}"
WORKDIR /workspace
