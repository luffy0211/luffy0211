"""上传 jvlang-agent.exe 到 OSS CDN。

ECS 上走内网 endpoint (1 秒)；本地走公网 endpoint (3-5 秒)。
"""

import os, sys, time, socket, oss2

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))


def load_env():
    env = {}
    env_file = os.path.join(SCRIPT_DIR, ".env")
    for line in open(env_file, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def do_upload(exe_path: str):
    env = load_env()
    exe_path = os.path.abspath(exe_path)
    size_mb = os.path.getsize(exe_path) / 1024 / 1024

    hostname = socket.gethostname()
    is_ecs = hostname.startswith("iZ") or os.path.exists("/etc/cloud")

    auth = oss2.Auth(env["OSS_ACCESS_KEY_ID"], env["OSS_ACCESS_KEY_SECRET"])

    if is_ecs:
        endpoint = "https://oss-cn-hangzhou-internal.aliyuncs.com"
        mode = "ECS internal"
    else:
        endpoint = "https://oss-cn-hangzhou.aliyuncs.com"
        mode = "public"

    bucket = oss2.Bucket(auth, endpoint, "jvlangai-downloads", enable_crc=False)
    print(f"Uploading jvlang-agent.exe ({size_mb:.0f}MB)  endpoint={mode}...")

    start = time.time()
    bucket.put_object_from_file("jvlang-agent.exe", exe_path)
    elapsed = time.time() - start
    print(f"Done in {elapsed:.1f}s  ({size_mb / elapsed:.1f}MB/s)")
    print("Upload complete!")


if __name__ == "__main__":
    exe_path = os.path.join(SCRIPT_DIR, "backend", "jvlang", "dist", "jvlang-agent.exe")
    if not os.path.exists(exe_path):
        print(f"EXE not found: {exe_path}")
        sys.exit(1)
    do_upload(exe_path)
