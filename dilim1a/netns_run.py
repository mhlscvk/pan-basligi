#!/usr/bin/env python3
"""Ağsız çalıştırıcı: yeni bir ağ ad alanında (unshare -n) yalnızca loopback'i açıp komutu çalıştırır.
Dış ağ erişimi olmaz; yerel süreçler arası iletişim (ör. Renode izleme bağlantısı) çalışır.
Üretimdeki kapsayıcının `--network none` karşılığıdır (kapsayıcı çalışma zamanı bu ortamda yok)."""
import fcntl
import os
import socket
import struct
import sys

IFF_UP, SIOCSIFFLAGS, SIOCGIFFLAGS = 0x1, 0x8914, 0x8913
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
req = struct.pack("16sh", b"lo", 0)
flags = struct.unpack("16sh", fcntl.ioctl(s, SIOCGIFFLAGS, req))[1]
fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sh", b"lo", flags | IFF_UP))
os.execvp(sys.argv[1], sys.argv[1:])
