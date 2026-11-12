FROM ubuntu:22.04@sha256:74b12b11ffa550fba1929ad4d8d16533c34f6612728469671afba1b03b66881c

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    build-essential ca-certificates cmake fuse3 git hfsprogs kmod libbz2-dev \
    libfuse3-dev python3 rsync util-linux zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

RUN git init /opt/apfs-fuse \
    && git -C /opt/apfs-fuse remote add origin https://github.com/sgan81/apfs-fuse.git \
    && git -C /opt/apfs-fuse fetch --depth 1 origin 66b86bd525e8cb90f9012543be89b1f092b75cf3 \
    && git -C /opt/apfs-fuse checkout --detach FETCH_HEAD \
    && git -C /opt/apfs-fuse submodule update --init --recursive \
    && cmake -S /opt/apfs-fuse -B /opt/apfs-fuse/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /opt/apfs-fuse/build -j4 \
    && install -m755 /opt/apfs-fuse/build/apfs-fuse /usr/local/bin/apfs-fuse

# Docker Desktop's WSL kernel has no HFS+; virtme supplies an isolated guest kernel.
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    busybox-static cpio linux-image-generic python3-pip qemu-system-x86 sudo \
    && rm -rf /var/lib/apt/lists/*

RUN python3 -m pip install --no-cache-dir virtme-ng==1.42 \
    && apt-get update && apt-get install -y --no-install-recommends file iproute2 udev \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /bin/busybox /sbin/poweroff

WORKDIR /workspace

RUN apt-get update && apt-get install -y --no-install-recommends android-sdk-libsparse-utils \
    && rm -rf /var/lib/apt/lists/*
