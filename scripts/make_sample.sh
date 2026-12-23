#!/usr/bin/env bash
# Generate a sample vertical video + known SRT to test Unmarked end to end.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p samples
ffmpeg -y -f lavfi -i "gradients=s=720x1280:c0=0x0b1020:c1=0x1d4e89:c2=0x0b1020:c3=0x7a1020:speed=0.02:d=6" \
  -f lavfi -i "sine=frequency=220:duration=6" \
  -shortest -c:v libx264 -pix_fmt yuv420p -c:a aac samples/sample.mp4
cat > samples/sample.srt <<'SRT'
1
00:00:00,200 --> 00:00:02,200
No more watermark tax ever again

2
00:00:02,400 --> 00:00:04,200
Captions should be free for creators

3
00:00:04,400 --> 00:00:05,900
This runs on your machine
SRT
echo "Wrote samples/sample.mp4 and samples/sample.srt"
