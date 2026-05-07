"""上传 jvlang-agent.exe 到 OSS CDN。

策略:
  - ECS 上运行: 内网 endpoint → oss-cn-hangzhou-internal (1秒传完)
  - 本地运行: 自动 SCP 到 ECS 后从内网上传

依赖: pip install crcmod-plus (纯 Python crcmod 导致上传极慢)
"""
import os, sys, time, subprocess, socket, oss2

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

    # ECS detection
    hostname = socket.gethostname()
    is_ecs = hostname.startswith("iZ") or os.path.exists("/etc/cloud")

    if is_ecs:
        endpoint = "https://oss-cn-hangzhou-internal.aliyuncs.com"
        mode = "ECS internal"
    else:
        # Not on ECS — SCP to ECS first, then upload via internal network
        print(f"Local detected. SCP to ECS for fast internal upload...")
        ssh_key = os.path.join(os.path.expanduser("~"), ".ssh", "ZS.pem")
        remote = "/tmp/jvlang-agent.exe"
        subprocess.run(
            ["scp", "-i", ssh_key, exe_path, f"root@47.118.16.115:{remote}"],
            check=True, timeout=120,
        )
        # Run the upload on ECS via SSH
        oss_id = env["OSS_ACCESS_KEY_ID"]
        oss_sec = env["OSS_ACCESS_KEY_SECRET"]
        cmd = (
            f"OSS_ACCESS_KEY_ID='{oss_id}' OSS_ACCESS_KEY_SECRET='{oss_sec}' "
            f"/opt/ecom-image-optimizer/backend/.venv/bin/python -c \""
            f"import oss2, os, time; "
            f"auth = oss2.Auth(os.environ['OSS_ACCESS_KEY_ID'], os.environ['OSS_ACCESS_KEY_SECRET']); "
            f"bucket = oss2.Bucket(auth, 'https://oss-cn-hangzhou-internal.aliyuncs.com', 'jvlangai-downloads', enable_crc=False); "
            f"size_mb = os.path.getsize('{remote}') / 1024 / 1024; "
            f"print(f'ECS->OSS uploading {{size_mb:.0f}}MB...'); "
            f"start = time.time(); "
            f"bucket.put_object_from_file('jvlang-agent.exe', '{remote}'); "
            f"elapsed = time.time() - start; "
            f"print(f'Done in {{elapsed:.1f}}s ({{size_mb/elapsed:.1f}}MB/s)'); "
            f"\""
        )
        subprocess.run(
            ["ssh", "-i", ssh_key, "root@47.118.16.115", cmd],
            check=True, timeout=120,
        )
        print("Upload complete!")
        return

    # ECS direct upload
    auth = oss2.Auth(env["OSS_ACCESS_KEY_ID"], env["OSS_ACCESS_KEY_SECRET"])
    bucket = oss2.Bucket(auth, endpoint, "jvlangai-downloads", enable_crc=False)

    print(f"Uploading jvlang-agent.exe ({size_mb:.0f}MB)  endpoint={mode}...")

    start = time.time()
    bucket.put_object_from_file("jvlang-agent.exe", exe_path)
    elapsed = time.time() - start
    print(f"Done in {elapsed:.1f}s  ({size_mb/elapsed:.1f}MB/s)")
    print("Upload complete!")


if __name__ == "__main__":
    exe_path = os.path.join(SCRIPT_DIR, "backend", "jvlang", "dist", "jvlang-agent.exe")
    if not os.path.exists(exe_path):
        print(f"EXE not found: {exe_path}")
        sys.exit(1)
    do_upload(exe_path)
