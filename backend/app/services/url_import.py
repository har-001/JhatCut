"""SSRF-protected adapter-based URL video import service."""

from dataclasses import dataclass
import ipaddress
from pathlib import Path
import re
import shutil
import socket
import subprocess
from typing import Optional
from urllib.parse import urlparse

import httpx

from app.core.config import get_settings


class UnsafeUrlError(ValueError):
    """Raised when a URL violates scheme, SSRF IP, or redirect checks."""


class UnsupportedSourceError(ValueError):
    """Raised when a domain is outside authorized/supported source adapters."""


YOUTUBE_ID_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)
DIRECT_VIDEO_EXTS = (".mp4", ".mov", ".webm", ".m4v")


@dataclass
class UrlAdapterPlan:
    adapter: str  # "youtube" | "direct_media"
    normalized_url: str
    youtube_video_id: Optional[str] = None


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_url_ssrf(url: str) -> str:
    """Validate URL scheme, hostname, resolved IPs (anti-SSRF/DNS rebinding), and credentials."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https":
        raise UnsafeUrlError("Only https:// URLs are permitted")
    if parsed.username or parsed.password:
        raise UnsafeUrlError("Embedded credentials in URLs are not permitted")

    host = parsed.hostname
    if not host:
        raise UnsafeUrlError("URL must include a valid hostname")
    if host.lower() in ("localhost", "metadata.google.internal", "169.254.169.254"):
        raise UnsafeUrlError("Internal or metadata hostnames are blocked")

    # Direct IP literal check
    try:
        ip_lit = ipaddress.ip_address(host)
        if _is_forbidden_ip(ip_lit):
            raise UnsafeUrlError("Private, loopback, or link-local IP addresses are blocked")
        return url.strip()
    except ValueError:
        pass

    # DNS resolution check against all returned addresses
    try:
        addr_info = socket.getaddrinfo(host, parsed.port or 443)
    except socket.gaierror as exc:
        raise UnsafeUrlError(f"Unable to resolve hostname: {host}") from exc

    for _family, _type, _proto, _canonname, sockaddr in addr_info:
        ip_str = sockaddr[0]
        try:
            ip_obj = ipaddress.ip_address(ip_str)
            if _is_forbidden_ip(ip_obj):
                raise UnsafeUrlError(f"Resolved IP {ip_str} is in a forbidden private/link-local range")
        except ValueError as exc:
            raise UnsafeUrlError("Invalid resolved IP address") from exc

    return url.strip()


def resolve_url_adapter(url: str) -> UrlAdapterPlan:
    """Resolve URL strictly to a supported adapter; reject arbitrary sites honestly."""
    clean_url = validate_url_ssrf(url)
    parsed = urlparse(clean_url)
    host = (parsed.hostname or "").lower()

    if host in ("youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"):
        match = YOUTUBE_ID_RE.search(clean_url)
        if not match:
            raise UnsupportedSourceError(
                "YouTube URL must point to a specific watch, Shorts, or youtu.be video ID."
            )
        return UrlAdapterPlan(
            adapter="youtube",
            normalized_url=f"https://www.youtube.com/watch?v={match.group(1)}",
            youtube_video_id=match.group(1),
        )

    if parsed.path.lower().endswith(DIRECT_VIDEO_EXTS):
        return UrlAdapterPlan(adapter="direct_media", normalized_url=clean_url)

    raise UnsupportedSourceError(
        "Unsupported URL source. ClipForge AI supports direct MP4/MOV/WEBM media URLs and permitted YouTube video URLs. "
        "We do not bypass DRM, login walls, or platform restrictions on unsupported websites."
    )


def download_direct_media_with_redirect_checks(
    url: str,
    dest_path: Path,
    max_bytes: int,
    max_redirects: int = 3,
) -> tuple[str, int]:
    """Download direct media stream while validating every redirect hop against SSRF rules."""
    current = validate_url_ssrf(url)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    with httpx.Client(timeout=30.0, follow_redirects=False) as client:
        for _ in range(max_redirects + 1):
            validate_url_ssrf(current)
            with client.stream("GET", current) as resp:
                if resp.status_code in (301, 302, 303, 307, 308):
                    location = resp.headers.get("location")
                    if not location:
                        raise UnsafeUrlError("Redirect missing location header")
                    current = httpx.URL(current).join(location).__str__()
                    continue

                if resp.status_code >= 400:
                    raise ValueError(f"Remote media server returned HTTP {resp.status_code}")

                content_type = (resp.headers.get("content-type") or "video/mp4").split(";")[0].strip().lower()
                if not (content_type.startswith("video/") or content_type == "application/octet-stream"):
                    raise UnsupportedSourceError(
                        f"URL did not return a video stream (Content-Type: {content_type})"
                    )

                content_length = resp.headers.get("content-length")
                if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                    raise ValueError("Remote video file exceeds maximum allowed import size")

                written = 0
                with dest_path.open("wb") as out:
                    for chunk in resp.iter_bytes(chunk_size=1024 * 256):
                        written += len(chunk)
                        if written > max_bytes:
                            out.close()
                            dest_path.unlink(missing_ok=True)
                            raise ValueError("Remote video stream exceeded maximum allowed import size")
                        out.write(chunk)
                return content_type, written

    raise UnsafeUrlError("Too many HTTP redirects during media import")


def download_youtube_permitted(url: str, dest_dir: Path, max_bytes: int) -> Path:
    """Download a permitted public YouTube video via yt-dlp without bypassing DRM/login walls."""
    ytdlp = shutil.which("yt-dlp")
    if not ytdlp:
        raise RuntimeError("yt-dlp is not installed on server")

    dest_dir.mkdir(parents=True, exist_ok=True)
    output_tmpl = str(dest_dir / "%(id)s.%(ext)s")
    cmd = [
        ytdlp,
        "--no-playlist",
        "--max-filesize",
        str(max_bytes),
        "-f",
        "bestvideo[ext=mp4][height<=1080]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "--merge-output-format",
        "mp4",
        "-o",
        output_tmpl,
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "yt-dlp failed").strip()
        if "Sign in" in err or "Private video" in err or "DRM" in err or "members-only" in err:
            raise UnsupportedSourceError(
                "This YouTube video requires sign-in, is private, or is DRM-protected. ClipForge AI cannot bypass access controls."
            )
        raise ValueError(f"YouTube import failed: {err[:300]}")

    files = list(dest_dir.glob("*.mp4")) + list(dest_dir.glob("*.webm")) + list(dest_dir.glob("*.mkv"))
    if not files:
        raise ValueError("YouTube import finished without a playable media file")
    return files[0]
