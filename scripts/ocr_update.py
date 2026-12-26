"""
[INPUT]: PATH 中的 OCR、官方 npm 平台包、委托兼容性检查。
[OUTPUT]: 返回可用的审查清单和本次选用的版本。每天至多查询一次。
[POS]: 核对缓存属主、权限和摘要。保留原安装作为回退。
[PROTOCOL]: Update this header on change, then check AGENTS.md
"""
import base64
from datetime import date
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zlib

REGISTRY = "registry.npmjs.org"
PACKAGE = "@alibaba-group/open-code-review"
VERSION = r"(?:0|[1-9]\d{0,7})\.(?:0|[1-9]\d{0,7})\.(?:0|[1-9]\d{0,7})"
EXE = "opencodereview.exe" if os.name == "nt" else "opencodereview"
DIGEST = EXE + ".sha512"
REVIEW_ERRORS = (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError)
UPDATE_ERRORS = REVIEW_ERRORS + (http.client.HTTPException, tarfile.TarError, EOFError, zlib.error, RuntimeError)


def version_key(value):
    if not isinstance(value, str) or not re.fullmatch(VERSION, value, re.ASCII):
        raise ValueError("expected a stable release")
    return tuple(map(int, value.split(".")))


def version_of(binary):
    result = subprocess.run([binary, "--version"], capture_output=True, timeout=4, check=True,
                            env=dict(os.environ, OCR_NO_UPDATE="1"), stdin=subprocess.DEVNULL)
    match = re.match(rb"open-code-review v([^\s]+)", result.stdout)
    if not match:
        raise ValueError("unrecognized OCR")
    value = match[1].decode("ascii")
    version_key(value)
    return value


def platform_id():
    arch = {"x86_64": "x64", "amd64": "x64", "arm64": "arm64", "aarch64": "arm64"}
    if sys.platform not in ("linux", "darwin", "win32"):
        raise ValueError("unsupported platform")
    return f"{sys.platform}-{arch[platform.machine().lower()]}"


def fetch(path, limit=1024 * 1024, timeout=4):
    # 仅请求固定的公开地址。不读取项目 npm 配置，不携带凭据或跟随重定向。
    conn = http.client.HTTPSConnection(REGISTRY, timeout=timeout)
    deadline = time.monotonic() + timeout
    try:
        conn.request("GET", "/" + path)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("registry unavailable")
        data = bytearray()
        while chunk := response.read1(128 * 1024):
            data.extend(chunk)
            if len(data) > limit or time.monotonic() > deadline:
                raise ValueError("download exceeded limit")
        return bytes(data)
    finally:
        conn.close()


def metadata(package, version):
    obj = json.loads(fetch(package.replace("/", "%2f") + "/" + version))
    if obj["name"] != package or (version != "latest" and obj["version"] != version):
        raise ValueError("unexpected package")
    version_key(obj["version"])
    return obj


def download(release, system, dest):
    version = release["version"]
    package = "@alibaba-group/ocr-" + system
    if release["optionalDependencies"][package] != version:
        raise ValueError("platform mismatch")
    dist = metadata(package, version)["dist"]
    path = f"{package}/-/ocr-{system}-{version}.tgz"
    if dist["tarball"] != f"https://{REGISTRY}/{path}":
        raise ValueError("unexpected source")
    data = fetch(path, limit=80 * 1024 * 1024, timeout=90)
    digest = base64.b64encode(hashlib.sha512(data).digest()).decode("ascii")
    if dist["integrity"] != "sha512-" + digest:
        raise ValueError("integrity mismatch")
    # 只读取指定的常规文件，不执行 npm 安装脚本或解压任意路径。
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for member in archive:
            if member.name != "package/bin/" + EXE:
                continue
            if not member.isfile() or not 0 < member.size <= 180 * 1024 * 1024:
                raise ValueError("invalid executable")
            with archive.extractfile(member) as source:
                dest.write_bytes(source.read())
            dest.chmod(0o700)
            return
    raise ValueError("missing executable")


def probe(binary, scratch, plan):
    repo = scratch / "fixture"
    repo.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    (repo / "sample.py").write_text("x = 1\n", encoding="utf-8")
    for args in (["init", "-q", "--template="], ["add", "sample.py"],
                 ["-c", "user.name=DevProof", "-c", "user.email=test@example.invalid",
                  "commit", "-qm", "fixture"]):
        subprocess.run(["git", *args], cwd=repo, env=env, capture_output=True, check=True, timeout=5)
    (repo / "sample.py").write_text("x = 2\n", encoding="utf-8")
    result = plan(binary, repo, None, None, None, timeout=6)
    if [item["path"] for item in result["preview"]["reviewable_files"]] != ["sample.py"]:
        raise ValueError("delegate probe failed")


def require_trusted(path, *, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    if not expected(info.st_mode) or (os.name == "posix" and
            (info.st_uid != os.getuid() or info.st_mode & 0o022)):
        raise ValueError("untrusted cache")
    return info


def executable_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha512").hexdigest()


def cached_versions(cache, installed):
    candidates = []
    for item in cache.iterdir():
        if not re.fullmatch(VERSION, item.name, re.ASCII) or version_key(item.name) <= version_key(installed):
            continue
        exe, digest = item / EXE, item / DIGEST
        try:
            # 查询版本也会执行文件。先核对权限和上次下载时保存的摘要。
            require_trusted(item, directory=True)
            require_trusted(exe)
            if require_trusted(digest).st_size != 128 or digest.read_text(encoding="ascii") != executable_digest(exe):
                continue
            if version_of(exe) == item.name:
                candidates.append(item.name)
        except REVIEW_ERRORS:
            continue
    return sorted(candidates, key=version_key, reverse=True)


def reserve_day(cache):
    today = date.today().isoformat()
    try:
        (cache / (today + ".checked")).touch(exist_ok=False)
    except FileExistsError:
        return False
    for marker in cache.glob("????-??-??.checked"):
        if marker.stem < today:
            marker.unlink(missing_ok=True)
    return True


def run(binary, review, plan, disabled=False):
    """只在初次安装已存在时维护私有副本。失败时原比较范围不变。"""
    def report(result, status, version, source):
        return dict(result, ocr={"update": status, "version": version, "source": source})

    if disabled or os.environ.get("OCR_NO_UPDATE"):
        return report(review(binary), "disabled", None, "path")

    installed = None
    try:
        installed = version_of(binary)
        system = platform_id()
        cache = Path.home() / ".cache" / "devproof" / "ocr" / system
        for directory in (cache.parents[2], cache.parents[1], cache.parent, cache):
            directory.mkdir(mode=0o700, exist_ok=True)
            require_trusted(directory, directory=True)
        versions = cached_versions(cache, installed)
    except UPDATE_ERRORS:
        return report(review(binary), "unavailable", installed, "path")

    status = "already_checked"
    try:
        if reserve_day(cache):
            release = metadata(PACKAGE, "latest")
            newest = release["version"]
            status = "current"
            if version_key(newest) > version_key(versions[0] if versions else installed):
                with tempfile.TemporaryDirectory(dir=cache) as tmp:
                    scratch = Path(tmp)
                    candidate = scratch / EXE
                    download(release, system, candidate)
                    digest = scratch / DIGEST
                    digest.write_text(executable_digest(candidate), encoding="ascii")
                    digest.chmod(0o600)
                    if version_of(candidate) != newest:
                        raise ValueError("version mismatch")
                    probe(candidate, scratch, plan)
                    result = review(candidate)
                    target = cache / newest
                    target.mkdir(mode=0o700, exist_ok=True)
                    require_trusted(target, directory=True)
                    candidate.replace(target / EXE)
                    digest.replace(target / DIGEST)
                # 保留上一份可用副本。只清理已核验的二进制及其摘要。
                for previous in versions[1:]:
                    try:
                        (cache / previous / EXE).unlink()
                        (cache / previous / DIGEST).unlink()
                        (cache / previous).rmdir()
                    except OSError:
                        pass
                return report(result, "updated", newest, "cache")
    except UPDATE_ERRORS:
        status = "update_failed"

    for version in versions:
        try:
            return report(review(cache / version / EXE), status, version, "cache")
        except REVIEW_ERRORS:
            status = "cache_fallback"
    return report(review(binary), status, installed, "path")
