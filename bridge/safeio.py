import asyncio
import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse
import aiohttp


class _PinnedResolver(aiohttp.abc.AbstractResolver):
    def __init__(self, host, addresses):
        self.host = host
        self.addresses = addresses

    async def resolve(self, host, port=0, family=socket.AF_UNSPEC):
        if host.lower().rstrip('.') != self.host:
            raise OSError('Unexpected DNS lookup while downloading media')
        return [dict(hostname=host, host=ip, port=port, family=af, proto=0, flags=0)
                for ip, af in self.addresses if family in (socket.AF_UNSPEC, af)]

    async def close(self):
        return None


async def safe_download(session: aiohttp.ClientSession, url: str, target: Path,
                        max_bytes: int, allowed_suffixes: tuple[str, ...] = ()):
    """HTTPS-only bounded download with DNS pinning, host allowlisting and no redirects."""
    p = urlparse(url)
    if p.scheme != 'https' or not p.hostname or p.username or p.password:
        raise ValueError('Only clean HTTPS media URLs are allowed')
    host = p.hostname.lower().rstrip('.')
    if (host in ('localhost', 'localhost.localdomain', 'ip6-localhost', 'ip6-loopback') or
        host.endswith(('.localhost', '.local', '.internal', '.intranet', '.lan', '.home'))):
        raise ValueError('Local or special-use media host blocked')
    if allowed_suffixes and not any(host == s or host.endswith('.' + s) for s in allowed_suffixes):
        raise ValueError('Media host is not in the platform allowlist')
    infos = await asyncio.get_running_loop().getaddrinfo(host, p.port or 443, type=socket.SOCK_STREAM)
    addresses = []
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise ValueError('Private/reserved media destination blocked')
        item = (str(ip), info[0])
        if item not in addresses:
            addresses.append(item)
    if not addresses:
        raise ValueError('Could not resolve media host')
    resolver = _PinnedResolver(host, addresses)
    connector = aiohttp.TCPConnector(resolver=resolver, use_dns_cache=False)
    timeout = aiohttp.ClientTimeout(total=300, sock_connect=20)
    target.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    try:
        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as pinned:
            async with pinned.get(url, allow_redirects=False) as response:
                if response.status != 200:
                    raise RuntimeError(f'Media download HTTP {response.status}')
                length = response.headers.get('Content-Length')
                if length and int(length) > max_bytes:
                    raise ValueError('Media exceeds configured size limit')
                with target.open('wb') as f:
                    async for chunk in response.content.iter_chunked(256 * 1024):
                        total += len(chunk)
                        if total > max_bytes:
                            raise ValueError('Media exceeds configured size limit')
                        f.write(chunk)
        if total <= 0:
            raise ValueError('Empty media response')
        return target
    except Exception:
        target.unlink(missing_ok=True)
        raise


def safe_filename(name: str, fallback: str = 'media.bin') -> str:
    name = str(name or '').replace('\\', '/').split('/')[-1]
    name = re.sub(r'[\\x00-\\x1f<>:"|?*]', '_', name).strip('. ')
    name = re.sub(r'_+', '_', name).strip('._')
    return name[:140] or fallback
